"""Tests del detector de anomalías y del informe de situación.

Usan datos y modelos falsos: no necesitan PostgreSQL ni Ollama.
"""

import json

import pandas as pd
from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage

from src.agents import anomalias, herramientas
from src.agents.informe import SIN_ANOMALIAS, generar_informe
from src.monitoring import metricas

T1 = pd.Timestamp("2026-12-12 17:00", tz="UTC")
T2 = pd.Timestamp("2026-12-12 17:15", tz="UTC")


def retrasos(filas, cargado_en=T2):
    return pd.DataFrame(
        [
            {"id_tren": i, "producto": p, "retraso_min": float(r), "cargado_en": cargado_en}
            for i, p, r in filas
        ]
    )


def test_separar_lista_entiende_json_y_comas():
    assert anomalias.separar_lista('["R2", "R3"]') == ["R2", "R3"]
    assert anomalias.separar_lista("C1, C2 / C3") == ["C1", "C2", "C3"]
    assert anomalias.separar_lista(None) == []


def test_alerta_roja_y_mas_del_doble_de_lo_tipico():
    tabla = retrasos(
        [("A", "Regional", 8), ("B", "Regional", 9), ("C", "Regional", 25), ("D", "AVE", 70)]
    )
    encontradas = anomalias.retrasos_anomalos(tabla)
    titulos = " ".join(a["titulo"] for a in encontradas)

    assert "Tren D" in titulos  # 70 min: alerta roja
    assert "Tren C" in titulos  # 25 min, más del doble de la mediana (9) de los Regional
    assert "Tren A" not in titulos
    assert encontradas[0]["gravedad"] == "alta"


def test_detecta_retraso_que_crece_entre_cargas():
    historial = pd.concat(
        [
            retrasos([("X", "Alvia", 20), ("Y", "AVE", 30)], T1),
            retrasos([("X", "Alvia", 45), ("Y", "AVE", 31)], T2),
        ]
    )
    encontradas = anomalias.retrasos_que_crecen(historial)

    assert len(encontradas) == 1
    assert "de 20 a 45" in encontradas[0]["titulo"]  # Y apenas cambia: es puntual


def test_retraso_generalizado_necesita_3_trenes_del_mismo_tipo():
    tabla = retrasos([("1", "Avant", 20), ("2", "Avant", 25), ("3", "Avant", 18), ("4", "AVE", 30)])
    encontradas = anomalias.retraso_generalizado(tabla)

    assert [a["titulo"] for a in encontradas] == ["3 trenes Avant con retraso"]


def test_incidencia_que_afecta_a_varias_lineas():
    incidencias = pd.DataFrame(
        {
            "nivel": ["afecta", "info"],
            "titulo": ["Corte entre Atocha y Chamartín", "Obras"],
            "linea": ['["C3", "C4"]', "C3, C4"],
            "regiones": ["Madrid", None],
        }
    )
    encontradas = anomalias.incidencias_multiservicio(incidencias)

    assert encontradas[0]["gravedad"] == "alta"
    assert "C3, C4" in encontradas[0]["detalle"]
    assert len(encontradas) == 1  # la de nivel "info" no cuenta


def test_la_herramienta_devuelve_las_anomalias(monkeypatch):
    def consultar_falso(sql, params=None):
        if "FROM retrasos" in sql:
            return retrasos([("D", "AVE", 70)])
        return pd.DataFrame(columns=["nivel", "titulo", "linea", "regiones"])

    monkeypatch.setattr(anomalias, "consultar", consultar_falso)
    salida = json.loads(herramientas.detectar_anomalias.invoke({}))

    assert salida[0]["tipo"] == "retraso_anomalo"


def test_informe_sin_anomalias_no_llama_a_la_ia():
    resultado = generar_informe(modelo=None, anomalias=[])
    assert resultado["respuesta"] == SIN_ANOMALIAS


def test_informe_consulta_el_protocolo_y_cita_la_fuente():
    consultas = []

    def buscar_falso(pregunta, k=2):
        consultas.append(pregunta)
        return [
            {
                "texto": "Acciones: contactar con el operador.",
                "titulo": "Protocolo de alertas del centro de control (v2)",
                "apartado": "Situación anómala: retraso anómalo de un tren",
                "fuente": "Documento interno",
                "consultado": "2026-12-12",
            }
        ]

    modelo = GenericFakeChatModel(
        messages=iter([AIMessage(content="Resumen: tren D en rojo. Acción: contactar [1].")])
    )
    anomalia = {
        "tipo": "retraso_anomalo",
        "gravedad": "alta",
        "titulo": "Tren D (AVE): 70 min",
        "detalle": "Retraso anómalo.",
    }
    resultado = generar_informe(modelo, [anomalia], buscar=buscar_falso)

    assert len(consultas) == 1
    assert "Fuentes:" in resultado["respuesta"]
    assert "Protocolo de alertas" in resultado["respuesta"]


def test_metricas_de_anomalias_y_errores():
    antes = metricas.ERRORES.labels(componente="etl")._value.get()
    metricas.registrar_error("etl")
    metricas.actualizar_anomalias([{"tipo": "retraso_anomalo"}, {"tipo": "retraso_anomalo"}])

    assert metricas.ERRORES.labels(componente="etl")._value.get() == antes + 1
    assert metricas.ANOMALIAS.labels(tipo="retraso_anomalo")._value.get() == 2
    assert metricas.ANOMALIAS.labels(tipo="retraso_que_crece")._value.get() == 0
