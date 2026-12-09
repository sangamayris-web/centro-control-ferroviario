"""Tests del agente. No necesitan Ollama ni PostgreSQL: usamos datos y modelos falsos."""

import json

import pandas as pd
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from src.agents import herramientas
from src.agents.agente import crear_agente, preguntar


def test_limitar_mantiene_el_numero_entre_1_y_20():
    assert herramientas.limitar(0) == 1
    assert herramientas.limitar(5) == 5
    assert herramientas.limitar(500) == 20


def test_trenes_mas_retrasados_pasa_el_limite_como_parametro(monkeypatch):
    llamadas = {}

    def consultar_falso(sql, params=None):
        llamadas["params"] = params
        return pd.DataFrame([{"id_tren": "01192", "producto": "Euromed", "retraso_min": 66.0}])

    monkeypatch.setattr(herramientas, "consultar", consultar_falso)
    salida = herramientas.trenes_mas_retrasados.invoke({"limite": 999})

    assert llamadas["params"] == {"limite": 20}  # nunca más de 20
    assert json.loads(salida)[0]["id_tren"] == "01192"


def test_buscar_tren_inexistente_devuelve_error(monkeypatch):
    monkeypatch.setattr(herramientas, "consultar", lambda sql, params=None: pd.DataFrame())
    salida = json.loads(herramientas.buscar_tren.invoke({"id_tren": "99999"}))
    assert "error" in salida


def test_incidencias_filtra_por_nivel_con_parametro(monkeypatch):
    llamadas = {}

    def consultar_falso(sql, params=None):
        llamadas["sql"], llamadas["params"] = sql, params
        return pd.DataFrame([{"nivel": "afecta", "titulo": "Obras"}])

    monkeypatch.setattr(herramientas, "consultar", consultar_falso)
    herramientas.incidencias_actuales.invoke({"nivel": "AFECTA"})

    assert llamadas["params"]["nivel"] == "afecta"
    assert ":nivel" in llamadas["sql"]  # el valor NO va pegado en el SQL


def test_el_agente_usa_una_herramienta_y_responde(monkeypatch):
    monkeypatch.setattr(
        herramientas,
        "consultar",
        lambda sql, params=None: pd.DataFrame([{"trenes_circulando": 379}]),
    )

    class ModeloFalso(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    modelo = ModeloFalso(
        messages=iter(
            [
                AIMessage(content="", tool_calls=[{"name": "resumen_red", "args": {}, "id": "1"}]),
                AIMessage(content="Ahora circulan 379 trenes."),
            ]
        )
    )
    resultado = preguntar(crear_agente(modelo), "¿Cuántos trenes circulan?")

    assert resultado["herramientas"] == ["resumen_red"]
    assert "379" in resultado["respuesta"]
