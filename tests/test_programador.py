"""Tests de la descarga automática (sin internet ni base de datos)."""

from src.ingest import programador
from src.monitoring import metricas


def valor(contador) -> float:
    return contador._value.get()


def test_intervalo_por_defecto_y_minimo(monkeypatch):
    monkeypatch.delenv("ETL_INTERVALO_MIN", raising=False)
    assert programador.intervalo_minutos() == 5
    monkeypatch.setenv("ETL_INTERVALO_MIN", "1")  # demasiado rápido para las APIs
    assert programador.intervalo_minutos() == 2
    monkeypatch.setenv("ETL_INTERVALO_MIN", "abc")
    assert programador.intervalo_minutos() == 5


def test_se_puede_desactivar(monkeypatch):
    monkeypatch.setenv("ETL_AUTOMATICO", "false")
    assert not programador.activado()
    assert programador.iniciar() is None
    monkeypatch.setenv("ETL_AUTOMATICO", "true")
    assert programador.activado()


def test_descarga_correcta_actualiza_estado_y_metrica():
    antes = valor(metricas.ETL_EJECUCIONES.labels(resultado="ok"))
    assert programador.descargar_una_vez(lambda: {"posiciones": 3}) is True
    assert valor(metricas.ETL_EJECUCIONES.labels(resultado="ok")) == antes + 1
    assert programador.estado["ultima"] is not None
    assert programador.estado["ultimo_error"] is None


def test_descarga_fallida_no_rompe_y_se_apunta():
    def falla():
        raise ConnectionError("API caída")

    antes = valor(metricas.ETL_EJECUCIONES.labels(resultado="error"))
    assert programador.descargar_una_vez(falla) is False
    assert valor(metricas.ETL_EJECUCIONES.labels(resultado="error")) == antes + 1
    assert "API caída" in programador.estado["ultimo_error"]


def test_rag_solo_se_crea_si_falta():
    creados = []
    assert not programador.preparar_rag_si_falta(lambda: True, lambda: creados.append(1))
    assert creados == []
    assert programador.preparar_rag_si_falta(lambda: False, lambda: 12)


def test_rag_sin_ollama_no_rompe():
    def sin_ollama():
        raise ConnectionError("Ollama apagado")

    assert programador.preparar_rag_si_falta(lambda: False, sin_ollama) is False
