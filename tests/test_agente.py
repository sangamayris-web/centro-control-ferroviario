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


def test_pregunta_fuera_de_tema_no_llama_a_la_ia():
    class ModeloQueNoDebeUsarse(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

        def _generate(self, *args, **kwargs):
            raise AssertionError("No se debía llamar a la IA")

    agente = crear_agente(ModeloQueNoDebeUsarse(messages=iter([])))
    resultado = preguntar(agente, "¿Qué tiempo hace en Madrid?")

    assert resultado["bloqueada"] == "fuera_de_tema"
    assert resultado["herramientas"] == []


def test_respuesta_con_normativa_incluye_las_fuentes(monkeypatch):
    import src.rag.almacen as almacen

    fragmento = {
        "texto": "50 % con 60 minutos o más",
        "titulo": "Compromiso de puntualidad de Renfe",
        "apartado": "AVE",
        "fuente": "https://www.renfe.com/es/es/ayuda/compromiso-puntualidad.html",
        "consultado": "2026-12-09",
    }
    monkeypatch.setattr(almacen, "buscar", lambda pregunta, k=4: [fragmento])

    class ModeloFalso(GenericFakeChatModel):
        def bind_tools(self, tools, **kwargs):
            return self

    modelo = ModeloFalso(
        messages=iter(
            [
                AIMessage(
                    content="",
                    tool_calls=[
                        {"name": "buscar_normativa", "args": {"pregunta": "AVE"}, "id": "1"}
                    ],
                ),
                AIMessage(content="Te devuelven el 50 % del billete."),
            ]
        )
    )
    resultado = preguntar(crear_agente(modelo), "¿Cuánto me devuelven si mi AVE llega tarde?")

    assert "renfe.com" in resultado["respuesta"]
    assert resultado["fuentes"][0].startswith("Compromiso de puntualidad de Renfe")


def test_router_envia_las_preguntas_de_normativa_al_rag(monkeypatch):
    import src.rag.almacen as almacen
    from src.agents.agente import es_pregunta_de_documentos

    assert es_pregunta_de_documentos("¿Cuánto me devuelven si mi AVE llega tarde?")
    assert es_pregunta_de_documentos("¿Qué niveles de alerta usa el centro de control?")
    assert not es_pregunta_de_documentos("¿Qué trenes van con más retraso?")

    fragmento = {
        "texto": "Roja: retraso de 60 minutos o más.",
        "titulo": "Protocolo de alertas del centro de control (v2)",
        "apartado": "Niveles de alerta por retraso",
        "fuente": "Documento interno del proyecto",
        "consultado": "2026-12-09",
    }
    monkeypatch.setattr(almacen, "buscar", lambda pregunta, k=4: [fragmento])
    modelo = GenericFakeChatModel(messages=iter([AIMessage(content="Verde, amarilla y roja.")]))

    resultado = preguntar(None, "¿Qué niveles de alerta usa el centro de control?", modelo)

    assert resultado["herramientas"] == ["buscar_normativa"]
    assert "Verde, amarilla y roja." in resultado["respuesta"]
    assert "Fuentes:" in resultado["respuesta"]
