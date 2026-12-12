"""Consultas que alimentan la interfaz (siempre la última carga del ETL)."""

import pandas as pd

from src.agents import anomalias as detector
from src.agents.herramientas import consultar

# Niveles de alerta por retraso, según el protocolo v2 del centro de control
# (docs/fuentes/protocolo-centro-control.md).
UMBRAL_AMARILLA = 15
UMBRAL_ROJA = 60
COLORES_ALERTA = {"verde": "#2e9e4f", "amarilla": "#f2b705", "roja": "#d62728"}


def hora_espana(momento) -> str:
    """Convierte una fecha (en UTC o con zona horaria) a texto en hora de España."""
    fecha = pd.Timestamp(momento)
    if fecha.tzinfo is None:  # sin zona: la base de datos la guarda en UTC
        fecha = fecha.tz_localize("UTC")
    return fecha.tz_convert("Europe/Madrid").strftime("%d/%m/%Y %H:%M")


def nivel_alerta(retraso_min) -> str:
    """Devuelve 'verde', 'amarilla' o 'roja' según los minutos de retraso."""
    if retraso_min is None or pd.isna(retraso_min) or retraso_min < UMBRAL_AMARILLA:
        return "verde"
    if retraso_min < UMBRAL_ROJA:
        return "amarilla"
    return "roja"


def posiciones_actuales() -> pd.DataFrame:
    """Trenes de la última carga con posición, retraso y nivel de alerta."""
    tabla = consultar(
        """
        SELECT id_tren, codigo_tren, producto, origen, destino, proxima_estacion,
               latitud, longitud, velocidad_kmh, retraso_min, origen_posicion, cargado_en
        FROM posiciones
        WHERE cargado_en = (SELECT MAX(cargado_en) FROM posiciones)
          AND latitud IS NOT NULL AND longitud IS NOT NULL
        """
    )
    tabla["alerta"] = tabla["retraso_min"].apply(nivel_alerta)
    return tabla


def retrasos_actuales() -> pd.DataFrame:
    """Trenes con 5 minutos o más de retraso en la última carga, de mayor a menor."""
    tabla = consultar(
        """
        SELECT id_tren, producto, operador, retraso_min, cargado_en
        FROM retrasos
        WHERE cargado_en = (SELECT MAX(cargado_en) FROM retrasos)
        ORDER BY retraso_min DESC
        """
    )
    tabla["alerta"] = tabla["retraso_min"].apply(nivel_alerta)
    return tabla


def incidencias_actuales() -> pd.DataFrame:
    """Incidencias de la última carga, primero las que afectan a la circulación."""
    return consultar(
        """
        SELECT nivel, titulo, linea, regiones, causa, efecto, inicio, url
        FROM incidencias
        WHERE cargado_en = (SELECT MAX(cargado_en) FROM incidencias)
        ORDER BY CASE nivel WHEN 'afecta' THEN 1 WHEN 'aviso' THEN 2 ELSE 3 END, inicio DESC
        """
    )


def anomalias_actuales() -> list[dict]:
    """Anomalías de la red ahora mismo (ver src/agents/anomalias.py)."""
    return detector.anomalias_actuales()


def historico() -> pd.DataFrame:
    """Evolución por carga: trenes circulando y retraso medio."""
    return consultar(
        """
        SELECT cargado_en, COUNT(*) AS trenes, ROUND(AVG(retraso_min)::numeric, 1) AS retraso_medio
        FROM posiciones
        GROUP BY cargado_en
        ORDER BY cargado_en
        """
    )


def indicadores(
    posiciones: pd.DataFrame, retrasos: pd.DataFrame, incidencias: pd.DataFrame
) -> dict:
    """Números clave para la cabecera del panel."""
    return {
        "trenes": len(posiciones),
        "retraso_medio": round(float(posiciones["retraso_min"].mean()), 1)
        if len(posiciones)
        else 0.0,
        "con_retraso": len(retrasos),
        "alertas_rojas": int((retrasos["alerta"] == "roja").sum()) if len(retrasos) else 0,
        "incidencias_afecta": int((incidencias["nivel"] == "afecta").sum())
        if len(incidencias)
        else 0,
        "ultima_carga": posiciones["cargado_en"].max() if len(posiciones) else None,
    }
