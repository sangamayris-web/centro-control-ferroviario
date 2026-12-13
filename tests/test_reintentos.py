"""Tests de los reintentos al llamar a las APIs y de los logs en JSON (sin internet)."""

import json
import logging

import httpx
import pytest

from src import logs
from src.ingest import clientes

PETICION = httpx.Request("GET", "https://ejemplo.test/api")


def respuestas(*lista):
    """Devuelve un httpx.get falso que contesta, por orden, lo que le pasemos."""
    cola = list(lista)

    def get_falso(*args, **kwargs):
        siguiente = cola.pop(0)
        if isinstance(siguiente, Exception):
            raise siguiente
        return siguiente

    return get_falso


def test_reintenta_si_la_api_esta_saturada(monkeypatch):
    esperas = []
    monkeypatch.setattr(
        httpx,
        "get",
        respuestas(
            httpx.Response(429, headers={"Retry-After": "7"}, request=PETICION),
            httpx.Response(200, json={"trains": [1]}, request=PETICION),
        ),
    )
    assert clientes._get_json("https://ejemplo.test/api", dormir=esperas.append) == {"trains": [1]}
    assert esperas == [7.0]  # respeta lo que pide la API


def test_reintenta_tiempo_agotado_con_espera_creciente(monkeypatch):
    esperas = []
    monkeypatch.setattr(
        httpx,
        "get",
        respuestas(
            httpx.ReadTimeout("lento"),
            httpx.Response(503, request=PETICION),
            httpx.Response(200, json=[1, 2], request=PETICION),
        ),
    )
    assert clientes._get_json("https://ejemplo.test/api", dormir=esperas.append) == [1, 2]
    assert esperas == [2, 4]


def test_no_reintenta_errores_del_cliente(monkeypatch):
    esperas = []
    monkeypatch.setattr(httpx, "get", respuestas(httpx.Response(404, request=PETICION)))
    with pytest.raises(httpx.HTTPStatusError):
        clientes._get_json("https://ejemplo.test/api", dormir=esperas.append)
    assert esperas == []


def test_se_rinde_tras_tres_intentos(monkeypatch):
    esperas = []
    monkeypatch.setattr(
        httpx, "get", respuestas(*[httpx.Response(500, request=PETICION) for _ in range(3)])
    )
    with pytest.raises(httpx.HTTPStatusError):
        clientes._get_json("https://ejemplo.test/api", dormir=esperas.append)
    assert len(esperas) == 2


def test_logs_en_json():
    registro = logging.LogRecord("etl", logging.INFO, __file__, 1, "Cargadas %d filas", (5,), None)
    evento = json.loads(logs.FormatoJSON().format(registro))
    assert evento["nivel"] == "INFO"
    assert evento["componente"] == "etl"
    assert evento["mensaje"] == "Cargadas 5 filas"
