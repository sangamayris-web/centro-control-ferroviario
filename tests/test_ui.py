"""Tests de la interfaz. Usan datos falsos: no necesitan PostgreSQL ni Ollama."""

import pandas as pd
from streamlit.testing.v1 import AppTest

from src.ui import datos

AHORA = pd.Timestamp("2026-12-10 21:00", tz="UTC")


def test_nivel_alerta_sigue_el_protocolo_v2():
    assert datos.nivel_alerta(None) == "verde"
    assert datos.nivel_alerta(14) == "verde"
    assert datos.nivel_alerta(15) == "amarilla"
    assert datos.nivel_alerta(59) == "amarilla"
    assert datos.nivel_alerta(60) == "roja"


def posiciones_falsas():
    return pd.DataFrame(
        {
            "id_tren": ["1", "2"],
            "codigo_tren": ["01192", "00622"],
            "producto": ["Euromed", "Alvia"],
            "origen": ["Barcelona", "Madrid"],
            "destino": ["Valencia", "Gijón"],
            "proxima_estacion": ["Tarragona", "León"],
            "latitud": [41.1, 42.6],
            "longitud": [1.2, -5.6],
            "velocidad_kmh": [120.0, 80.0],
            "retraso_min": [66.0, 10.0],
            "origen_posicion": ["gps", "synthetic"],
            "cargado_en": [AHORA, AHORA],
            "alerta": ["roja", "verde"],
        }
    )


def retrasos_falsos():
    return pd.DataFrame(
        {
            "id_tren": ["01192"],
            "producto": ["Euromed"],
            "operador": ["Renfe"],
            "retraso_min": [66.0],
            "cargado_en": [AHORA],
            "alerta": ["roja"],
        }
    )


def incidencias_falsas():
    return pd.DataFrame(
        {
            "nivel": ["afecta", "info"],
            "titulo": ["Obras en Montcada", "Cambio de horario"],
            "linea": ["R2", None],
            "regiones": ["Cataluña", None],
            "causa": ["obras", None],
            "efecto": ["corte", None],
            "inicio": [AHORA, AHORA],
            "url": ["https://www.adif.es", None],
        }
    )


def test_indicadores_cuentan_alertas_e_incidencias():
    ind = datos.indicadores(posiciones_falsas(), retrasos_falsos(), incidencias_falsas())
    assert ind["trenes"] == 2
    assert ind["retraso_medio"] == 38.0
    assert ind["alertas_rojas"] == 1
    assert ind["incidencias_afecta"] == 1


def preparar_app(monkeypatch):
    monkeypatch.setattr(datos, "posiciones_actuales", posiciones_falsas)
    monkeypatch.setattr(datos, "retrasos_actuales", retrasos_falsos)
    monkeypatch.setattr(datos, "incidencias_actuales", incidencias_falsas)
    monkeypatch.setattr(
        datos,
        "anomalias_actuales",
        lambda: [
            {
                "tipo": "retraso_que_crece",
                "gravedad": "media",
                "titulo": "Tren 00622 (Alvia): de 20 a 45 min",
                "detalle": "El retraso se propaga.",
            }
        ],
    )
    monkeypatch.setattr(
        datos,
        "historico",
        lambda: pd.DataFrame({"cargado_en": [AHORA], "trenes": [2], "retraso_medio": [38.0]}),
    )
    return AppTest.from_file("../src/ui/app.py", default_timeout=30).run()


def test_la_app_arranca_y_muestra_indicadores_y_alertas(monkeypatch):
    app = preparar_app(monkeypatch)

    assert not app.exception
    assert [m.value for m in app.metric][:1] == ["2"]
    assert any("01192" in e.value for e in app.error)  # alerta roja
    assert any("Montcada" in w.value for w in app.warning)  # incidencia que afecta


def test_el_chat_bloquea_preguntas_fuera_de_tema(monkeypatch):
    app = preparar_app(monkeypatch)
    app.chat_input[0].set_value("¿Qué tiempo hace en Madrid?").run()

    textos = " ".join(m.value for m in app.markdown)
    assert "guardrail" in textos
    assert "Solo puedo ayudarte con la red ferroviaria" in textos


def test_la_pestana_situacion_muestra_las_anomalias(monkeypatch):
    app = preparar_app(monkeypatch)

    assert any("de 20 a 45 min" in w.value for w in app.warning)
    assert any(b.label.startswith("🧭 Generar informe") for b in app.button)
