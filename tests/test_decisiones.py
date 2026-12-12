"""Tests de la aprobación humana. Usan SQLite en memoria: no necesitan PostgreSQL."""

import pytest
from sqlalchemy import create_engine
from sqlalchemy.pool import StaticPool

from src.agents import decisiones
from src.monitoring import metricas

ANOMALIA = {
    "tipo": "retraso_anomalo",
    "gravedad": "alta",
    "titulo": "Tren 00621 (Alvia): 85 min",
    "detalle": "Retraso anómalo: alerta roja (85 min, umbral 60).",
}


@pytest.fixture
def engine():
    # Una sola conexión compartida para que la base de datos en memoria no se pierda
    return create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )


def test_cada_tipo_de_anomalia_tiene_su_accion_en_el_protocolo():
    acciones = decisiones.acciones_del_protocolo()
    assert set(acciones) == set(decisiones.SECCIONES)
    assert "reembolso" in acciones["retraso_anomalo"]
    assert "transbordo por carretera" in acciones["incidencia_multiservicio"]
    assert not any(a.startswith("Acciones:") for a in acciones.values())


def test_una_anomalia_desconocida_pide_valorar_con_el_responsable():
    texto = decisiones.accion_propuesta({"tipo": "otra_cosa", "titulo": "x"})
    assert "responsable" in texto


def test_guardar_y_leer_una_decision(engine):
    decisiones.guardar_decision(ANOMALIA, "aprobada", "Operadora 1", "Aviso enviado", engine)

    registro = decisiones.ultimas_decisiones(engine=engine)
    assert len(registro) == 1
    fila = registro.iloc[0]
    assert (fila["decision"], fila["operador"], fila["comentario"]) == (
        "aprobada",
        "Operadora 1",
        "Aviso enviado",
    )
    assert "reembolso" in fila["accion"]  # se guarda la acción que se aprobó

    previa = decisiones.decision_de(ANOMALIA, registro)
    assert previa["decision"] == "aprobada"
    assert decisiones.decision_de({**ANOMALIA, "titulo": "Otro tren"}, registro) is None


def test_no_se_guardan_decisiones_invalidas(engine):
    with pytest.raises(ValueError):
        decisiones.guardar_decision(ANOMALIA, "borrar_todo", "Operadora 1", engine=engine)
    with pytest.raises(ValueError):
        decisiones.guardar_decision(ANOMALIA, "rechazada", "   ", engine=engine)
    assert decisiones.ultimas_decisiones(engine=engine).empty


def test_el_comentario_se_recorta(engine):
    decisiones.guardar_decision(ANOMALIA, "rechazada", "Operadora 1", "x" * 1000, engine)
    comentario = decisiones.ultimas_decisiones(engine=engine).iloc[0]["comentario"]
    assert len(comentario) == decisiones.MAX_COMENTARIO


def test_metrica_de_decisiones():
    antes = metricas.DECISIONES.labels(decision="aprobada")._value.get()
    metricas.registrar_decision("aprobada")
    assert metricas.DECISIONES.labels(decision="aprobada")._value.get() == antes + 1
