"""ETL: Extraer datos de las APIs, Transformarlos (limpiar) y Cargarlos en PostgreSQL.

Ejecutar desde la carpeta del proyecto:
    python -m src.ingest.etl

Cada ejecución AÑADE una "foto" de la red con la hora de carga (columna cargado_en).
Así, con el tiempo, se acumula un histórico para estadísticas.
"""

import json
import logging
from datetime import datetime, timezone

import pandas as pd
from sqlalchemy import text
from sqlalchemy.engine import Engine

from src.db import obtener_engine
from src.ingest.clientes import obtener_flota, obtener_incidencias, obtener_retrasos

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("etl")

# Columnas que guardamos de cada fuente: nombre en la API -> nombre en la base de datos.
# Fijarlas mantiene la tabla estable aunque la API añada columnas nuevas.
COLUMNAS_FLOTA = {
    "id": "id_tren",
    "trainCode": "codigo_tren",
    "type": "tipo",
    "productName": "producto",
    "latitude": "latitud",
    "longitude": "longitud",
    "speedKmh": "velocidad_kmh",
    "delayMinutes": "retraso_min",
    "fixSource": "origen_posicion",
    "originName": "origen",
    "destinationName": "destino",
    "nextStationName": "proxima_estacion",
    "timestamp": "hora_posicion",
}
COLUMNAS_RETRASOS = {
    "id": "id_tren",
    "product": "producto",
    "group": "grupo",
    "company": "operador",
    "lat": "latitud",
    "lon": "longitud",
    "delay": "retraso_min",
}
COLUMNAS_INCIDENCIAS = {
    "id": "id_incidencia",
    "source": "fuente",
    "regions": "regiones",
    "title": "titulo",
    "line": "linea",
    "text": "texto",
    "level": "nivel",
    "cause": "causa",
    "effect": "efecto",
    "start": "inicio",
    "end": "fin",
    "url": "url",
}


# Tipo SQL de cada columna. Crear las tablas con tipos fijos evita que PostgreSQL
# "adivine" mal el tipo cuando una columna llega vacía.
TIPOS = {
    "posiciones": {
        "id_tren": "TEXT",
        "codigo_tren": "TEXT",
        "tipo": "TEXT",
        "producto": "TEXT",
        "latitud": "DOUBLE PRECISION",
        "longitud": "DOUBLE PRECISION",
        "velocidad_kmh": "DOUBLE PRECISION",
        "retraso_min": "DOUBLE PRECISION",
        "origen_posicion": "TEXT",
        "origen": "TEXT",
        "destino": "TEXT",
        "proxima_estacion": "TEXT",
        "hora_posicion": "TIMESTAMPTZ",
        "cargado_en": "TIMESTAMPTZ",
    },
    "retrasos": {
        "id_tren": "TEXT",
        "producto": "TEXT",
        "grupo": "TEXT",
        "operador": "TEXT",
        "latitud": "DOUBLE PRECISION",
        "longitud": "DOUBLE PRECISION",
        "retraso_min": "DOUBLE PRECISION",
        "cargado_en": "TIMESTAMPTZ",
    },
    "incidencias": {
        "id_incidencia": "TEXT",
        "fuente": "TEXT",
        "regiones": "TEXT",
        "titulo": "TEXT",
        "linea": "TEXT",
        "texto": "TEXT",
        "nivel": "TEXT",
        "causa": "TEXT",
        "efecto": "TEXT",
        "inicio": "TIMESTAMPTZ",
        "fin": "TIMESTAMPTZ",
        "url": "TEXT",
        "cargado_en": "TIMESTAMPTZ",
    },
}


def crear_tablas(engine: Engine) -> None:
    """Crea las tablas si todavía no existen (CREATE TABLE IF NOT EXISTS)."""
    with engine.begin() as conexion:
        for tabla, columnas in TIPOS.items():
            definicion = ", ".join(f"{col} {tipo}" for col, tipo in columnas.items())
            conexion.execute(text(f"CREATE TABLE IF NOT EXISTS {tabla} ({definicion})"))


def ajustar_tipos(df: pd.DataFrame, tipos: dict[str, str]) -> pd.DataFrame:
    """Pone cada columna en el tipo que espera la tabla (texto, número o fecha)."""
    df = df.copy()
    for col, tipo in tipos.items():
        if tipo == "TEXT":
            df[col] = df[col].map(lambda v: None if pd.isna(v) else str(v)).astype(object)
        elif tipo == "DOUBLE PRECISION":
            df[col] = pd.to_numeric(df[col], errors="coerce")
        elif tipo == "TIMESTAMPTZ" and col != "cargado_en":
            df[col] = pd.to_datetime(df[col], errors="coerce", utc=True)
    return df


def a_texto_si_lista(valor):
    """Las listas y diccionarios no caben en una columna SQL normal: los pasamos a texto JSON."""
    if isinstance(valor, (list, dict)):
        return json.dumps(valor, ensure_ascii=False)
    return valor


def seleccionar(df: pd.DataFrame, columnas: dict, cargado_en: datetime) -> pd.DataFrame:
    """Se queda con las columnas elegidas, las renombra y añade la hora de carga.

    Si a la API le falta alguna columna, se crea vacía para que la tabla no cambie.
    """
    salida = df.reindex(columns=list(columnas)).rename(columns=columnas)
    for col in salida.columns:
        salida[col] = salida[col].map(a_texto_si_lista)
    salida["cargado_en"] = cargado_en
    return salida


def epoch_a_fecha(serie: pd.Series) -> pd.Series:
    """Convierte las fechas de Trenalia a fecha y hora.

    Pueden venir en segundos o en milisegundos desde 1970, o como texto.
    Los valores imposibles se dejan vacíos en lugar de romper el ETL.
    """
    originales = pd.to_numeric(serie, errors="coerce")
    numeros = originales.where(
        originales.abs() < 1e11, originales / 1000
    )  # milisegundos -> segundos
    numeros = numeros.where((numeros > 0) & (numeros < 4e9))  # entre 1970 y 2096
    fechas = pd.to_datetime(numeros, unit="s", utc=True, errors="coerce")
    textos = serie.where(originales.isna() & serie.notna())  # solo lo que no era número
    if textos.notna().any():
        desde_texto = pd.to_datetime(textos, utc=True, errors="coerce", format="mixed")
        fechas = fechas.fillna(desde_texto)
    return fechas


def transformar(flota, retrasos, incidencias, cargado_en):
    """Paso T: deja las tres tablas listas para guardar."""
    t_flota = seleccionar(flota, COLUMNAS_FLOTA, cargado_en)
    t_retrasos = seleccionar(retrasos, COLUMNAS_RETRASOS, cargado_en)
    t_incidencias = seleccionar(incidencias, COLUMNAS_INCIDENCIAS, cargado_en)
    for col in ("inicio", "fin"):
        t_incidencias[col] = epoch_a_fecha(t_incidencias[col])
    return (
        ajustar_tipos(t_flota, TIPOS["posiciones"]),
        ajustar_tipos(t_retrasos, TIPOS["retrasos"]),
        ajustar_tipos(t_incidencias, TIPOS["incidencias"]),
    )


def cargar(engine: Engine, tablas: dict[str, pd.DataFrame]) -> None:
    """Paso L: añade cada tabla a PostgreSQL (las crea antes si no existen)."""
    crear_tablas(engine)
    for nombre, df in tablas.items():
        df.to_sql(nombre, engine, if_exists="append", index=False)
        log.info("Tabla %s: %d filas guardadas", nombre, len(df))


def ejecutar(engine: Engine | None = None) -> dict[str, int]:
    """Ejecuta el ETL completo y devuelve cuántas filas se guardaron en cada tabla."""
    engine = engine or obtener_engine()
    cargado_en = datetime.now(timezone.utc)

    log.info("Extrayendo datos de las APIs...")
    flota = obtener_flota("all")
    retrasos = obtener_retrasos()
    incidencias = obtener_incidencias()

    log.info("Transformando...")
    t_flota, t_retrasos, t_incidencias = transformar(flota, retrasos, incidencias, cargado_en)

    log.info("Cargando en PostgreSQL...")
    tablas = {"posiciones": t_flota, "retrasos": t_retrasos, "incidencias": t_incidencias}
    cargar(engine, tablas)
    return {nombre: len(df) for nombre, df in tablas.items()}


if __name__ == "__main__":
    from src import logs

    logs.configurar()
    resumen = ejecutar()
    log.info("ETL terminado: %s", resumen)
