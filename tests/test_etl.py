"""Tests del paso de transformación del ETL (sin internet ni base de datos)."""

from datetime import datetime, timezone

import pandas as pd

from src.ingest.etl import COLUMNAS_FLOTA, a_texto_si_lista, seleccionar, transformar

AHORA = datetime(2026, 12, 9, 10, 0, tzinfo=timezone.utc)


def test_a_texto_si_lista_convierte_listas():
    assert a_texto_si_lista(["Madrid", "Toledo"]) == '["Madrid", "Toledo"]'
    assert a_texto_si_lista("hola") == "hola"


def test_seleccionar_renombra_y_crea_columnas_que_faltan():
    df = pd.DataFrame([{"id": "A", "trainCode": "123", "columna_extra": 1}])
    salida = seleccionar(df, COLUMNAS_FLOTA, AHORA)
    assert "columna_extra" not in salida.columns
    assert salida.loc[0, "id_tren"] == "A"
    assert salida.loc[0, "codigo_tren"] == "123"
    assert pd.isna(salida.loc[0, "velocidad_kmh"])  # faltaba en la API: se crea vacía
    assert salida.loc[0, "cargado_en"] == AHORA


def test_transformar_convierte_fechas_y_regiones():
    flota = pd.DataFrame([{"id": "A", "latitude": 40.4, "longitude": -3.7}])
    retrasos = pd.DataFrame([{"id": "A", "delay": "12"}])
    incidencias = pd.DataFrame(
        [{"id": "I1", "regions": ["Madrid"], "start": 1796752000, "end": None}]
    )
    _, t_ret, t_inc = transformar(flota, retrasos, incidencias, AHORA)
    assert t_ret.loc[0, "retraso_min"] == 12
    assert t_inc.loc[0, "regiones"] == '["Madrid"]'
    assert t_inc.loc[0, "inicio"].year == 2026


def test_epoch_a_fecha_acepta_segundos_milisegundos_y_valores_raros():
    from src.ingest.etl import epoch_a_fecha

    serie = pd.Series([1796752000, 1796752000000, 9e18, None, "2026-12-09T10:00:00Z"])
    fechas = epoch_a_fecha(serie)
    assert fechas[0] == fechas[1]  # segundos y milisegundos dan la misma fecha
    assert pd.isna(fechas[2])  # valor imposible: vacío, sin romper
    assert pd.isna(fechas[3])
    assert fechas[4].hour == 10
