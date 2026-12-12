"""Herramientas (tools) del agente: consultas a PostgreSQL y búsqueda en documentos (RAG).

El modelo de IA NO escribe SQL. Solo puede llamar a estas funciones, que tienen
consultas fijas y parametrizadas. Así el agente no puede borrar ni modificar datos
(es una de las capas de seguridad del proyecto).

Cada herramienta devuelve texto corto en formato JSON, fácil de leer para el modelo.
"""

import json
from functools import lru_cache

import pandas as pd
from langchain.tools import tool
from sqlalchemy import text

from src.db import obtener_engine

MAX_FILAS = 20  # nunca devolvemos más filas al modelo (respuestas cortas y rápidas)


@lru_cache(maxsize=1)
def _engine():
    """Crea el motor de la base de datos una sola vez y lo reutiliza."""
    return obtener_engine()


def consultar(sql: str, params: dict | None = None) -> pd.DataFrame:
    """Ejecuta una consulta de solo lectura y devuelve una tabla de pandas."""
    return pd.read_sql(text(sql), _engine(), params=params or {})


def a_json(tabla: pd.DataFrame) -> str:
    """Convierte una tabla en texto JSON (lista de filas)."""
    if tabla.empty:
        return "[]"
    return tabla.head(MAX_FILAS).to_json(orient="records", force_ascii=False, date_format="iso")


def limitar(numero: int, minimo: int = 1, maximo: int = MAX_FILAS) -> int:
    """Obliga a que un número esté entre un mínimo y un máximo."""
    return max(minimo, min(int(numero), maximo))


@tool
def resumen_red() -> str:
    """Resumen general de la red ferroviaria en la última carga de datos:
    número de trenes circulando, retraso medio, trenes con retraso e incidencias."""
    tabla = consultar(
        """
        SELECT
          (SELECT MAX(cargado_en) FROM posiciones) AS ultima_carga,
          (SELECT COUNT(*) FROM posiciones
             WHERE cargado_en = (SELECT MAX(cargado_en) FROM posiciones)) AS trenes_circulando,
          (SELECT ROUND(AVG(retraso_min)::numeric, 1) FROM posiciones
             WHERE cargado_en = (SELECT MAX(cargado_en) FROM posiciones)) AS retraso_medio_min,
          (SELECT COUNT(*) FROM retrasos
             WHERE cargado_en = (SELECT MAX(cargado_en) FROM retrasos)) AS trenes_con_retraso_5min,
          (SELECT COUNT(*) FROM incidencias
             WHERE cargado_en = (SELECT MAX(cargado_en) FROM incidencias)) AS incidencias
        """
    )
    return a_json(tabla)


@tool
def trenes_mas_retrasados(limite: int = 10) -> str:
    """Lista de los trenes con más minutos de retraso ahora mismo, de mayor a menor.
    'limite' es cuántos trenes devolver (entre 1 y 20)."""
    tabla = consultar(
        """
        SELECT id_tren, producto, operador, retraso_min
        FROM retrasos
        WHERE cargado_en = (SELECT MAX(cargado_en) FROM retrasos)
        ORDER BY retraso_min DESC
        LIMIT :limite
        """,
        {"limite": limitar(limite)},
    )
    return a_json(tabla)


@tool
def retraso_por_producto() -> str:
    """Retraso medio en minutos por tipo de tren (AVE, Alvia, Regional, Cercanías...)
    entre los trenes que llevan 5 minutos o más de retraso."""
    tabla = consultar(
        """
        SELECT producto, COUNT(*) AS trenes, ROUND(AVG(retraso_min)::numeric, 1) AS retraso_medio
        FROM retrasos
        WHERE cargado_en = (SELECT MAX(cargado_en) FROM retrasos)
        GROUP BY producto
        ORDER BY retraso_medio DESC
        """
    )
    return a_json(tabla)


@tool
def buscar_tren(id_tren: str) -> str:
    """Busca un tren por su número (por ejemplo '01192' o '18014') y devuelve
    su posición, origen, destino, próxima estación y retraso en la última carga."""
    tabla = consultar(
        """
        SELECT id_tren, producto, origen, destino, proxima_estacion,
               retraso_min, velocidad_kmh, latitud, longitud
        FROM posiciones
        WHERE cargado_en = (SELECT MAX(cargado_en) FROM posiciones)
          AND (id_tren = :id OR codigo_tren = :id)
        """,
        {"id": str(id_tren).strip()},
    )
    if tabla.empty:
        return json.dumps({"error": f"No encuentro el tren {id_tren} en la última carga."})
    return a_json(tabla)


@tool
def incidencias_actuales(nivel: str = "todas") -> str:
    """Incidencias y avisos de la red en la última carga. 'nivel' puede ser
    'afecta' (afectan a la circulación), 'aviso', 'info' o 'todas'."""
    nivel = (nivel or "todas").strip().lower()
    sql = """
        SELECT nivel, titulo, linea, regiones, causa, efecto, inicio
        FROM incidencias
        WHERE cargado_en = (SELECT MAX(cargado_en) FROM incidencias)
    """
    params = {}
    if nivel != "todas":
        sql += " AND nivel = :nivel"
        params["nivel"] = nivel
    sql += """
        ORDER BY CASE nivel WHEN 'afecta' THEN 1 WHEN 'aviso' THEN 2 ELSE 3 END, inicio DESC
        LIMIT :maximo
    """
    params["maximo"] = MAX_FILAS
    return a_json(consultar(sql, params))


@tool
def buscar_normativa(pregunta: str) -> str:
    """Busca en los documentos de normativa y protocolos: derechos de los viajeros,
    indemnizaciones por retraso (Renfe y Unión Europea), protocolo de alertas del
    centro de control y glosario de tipos de tren. Devuelve fragmentos con su fuente."""
    from src.rag.almacen import buscar  # se importa aquí para no cargar ChromaDB si no se usa

    fragmentos = buscar(pregunta, k=4)
    if not fragmentos:
        return json.dumps({"error": "No hay documentos sobre eso."}, ensure_ascii=False)
    return json.dumps(fragmentos, ensure_ascii=False)


@tool
def detectar_anomalias() -> str:
    """Detecta situaciones anómalas en la red AHORA: trenes con retraso anómalo,
    retrasos que crecen entre cargas (se propagan), retraso generalizado en un tipo de
    tren e incidencias que afectan a varios servicios. Úsala si preguntan qué pasa de
    raro, qué es lo más grave o si hay problemas en la red."""
    from src.agents.anomalias import anomalias_actuales  # evita importaciones circulares

    anomalias = anomalias_actuales()
    if not anomalias:
        return json.dumps({"anomalias": [], "mensaje": "No se detectan anomalías."})
    return json.dumps(anomalias[:MAX_FILAS], ensure_ascii=False)


HERRAMIENTAS = [
    resumen_red,
    trenes_mas_retrasados,
    retraso_por_producto,
    buscar_tren,
    incidencias_actuales,
    detectar_anomalias,
    buscar_normativa,
]
