"""Tests de la limpieza de datos. No llaman a internet: usan datos inventados."""

import pandas as pd

from src.ingest.clientes import extraer_lista, limpiar_flota


def test_extraer_lista_de_diccionario():
    assert extraer_lista({"trains": [{"id": 1}], "count": 1}) == [{"id": 1}]


def test_extraer_lista_vacia_si_no_hay_lista():
    assert extraer_lista({"count": 0}) == []


def test_limpiar_flota_quita_sin_coordenadas_y_duplicados():
    df = pd.DataFrame(
        [
            {"id": "A", "latitude": "40.4", "longitude": "-3.7", "delayMinutes": "5"},
            {"id": "A", "latitude": "40.4", "longitude": "-3.7", "delayMinutes": "5"},
            {"id": "B", "latitude": None, "longitude": "-3.7", "delayMinutes": "2"},
            {"id": "C", "latitude": "41.3", "longitude": "2.1", "delayMinutes": "-3"},
        ]
    )
    limpio = limpiar_flota(df)
    assert list(limpio["id"]) == ["A", "C"]
    assert limpio["delayMinutes"].min() >= 0


def test_extraer_lista_clave_desconocida():
    datos = {"generatedAt": "x", "otra": [{"id": 1}], "attribution": "Renfe"}
    assert extraer_lista(datos) == [{"id": 1}]


def test_extraer_lista_ignora_listas_de_texto():
    assert extraer_lista({"arrivals": ["00622", "04140"]}) == []
