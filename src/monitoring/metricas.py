"""Métricas del sistema y de los datos con prometheus_client.

Prometheus funciona así: nuestra app publica sus números en una página web
(http://localhost:8000/metrics) y Prometheus la visita cada 15 s y guarda el histórico.
Grafana lee de Prometheus y dibuja los gráficos.

Tipos de métrica:
- Counter (contador): solo sube. Ej.: número de preguntas al asistente.
- Gauge (indicador): sube y baja. Ej.: trenes circulando ahora.
- Histogram (histograma): reparte valores en tramos. Ej.: cuánto tarda la IA en responder.
"""

import logging
import os
import threading
import time

import pandas as pd
from prometheus_client import Counter, Gauge, Histogram, start_http_server

log = logging.getLogger("metricas")

PUERTO_METRICAS = int(os.getenv("METRICS_PORT", "8000"))
INTERVALO_DATOS_S = 30

# ---------- Métricas del sistema (asistente de IA) ----------
LLM_LLAMADAS = Counter(
    "llm_calls_total", "Preguntas respondidas por el asistente", ["ruta"]
)  # ruta = agente | rag | bloqueada | error
LLM_LATENCIA = Histogram(
    "llm_latency_seconds",
    "Tiempo de respuesta del asistente (segundos)",
    ["ruta"],
    buckets=(0.5, 1, 2, 5, 10, 20, 30, 60, 120),
)
LLM_TOKENS = Counter("llm_tokens_total", "Tokens usados por el modelo", ["tipo"])  # entrada|salida
GUARDRAIL_BLOQUEOS = Counter(
    "guardrail_bloqueos_total", "Preguntas bloqueadas por los guardrails", ["motivo"]
)
HERRAMIENTAS_USADAS = Counter(
    "agente_herramientas_total", "Veces que el agente usó cada herramienta", ["herramienta"]
)
ETL_EJECUCIONES = Counter("etl_ejecuciones_total", "Ejecuciones del ETL", ["resultado"])

# ---------- Métricas de los datos (se recalculan cada 30 s) ----------
TRENES_CIRCULANDO = Gauge("trenes_circulando", "Trenes en la última carga")
RETRASO_MEDIO = Gauge("retraso_medio_minutos", "Retraso medio de los trenes (min)")
TRENES_CON_RETRASO = Gauge("trenes_con_retraso", "Trenes con 5 min o más de retraso")
ALERTAS = Gauge("alertas_retraso", "Trenes por nivel de alerta", ["nivel"])
INCIDENCIAS = Gauge("incidencias", "Incidencias por nivel", ["nivel"])
DATOS_ANTIGUEDAD = Gauge(
    "datos_antiguedad_segundos", "Segundos desde la última carga del ETL (frescura)"
)
POSICIONES_GPS = Gauge(
    "posiciones_gps_ratio", "Proporción de posiciones con GPS real (calidad de datos)"
)
CARGAS_TOTALES = Gauge("etl_cargas_totales", "Número de cargas guardadas en la base de datos")


def registrar_respuesta(resultado: dict, ruta: str, segundos: float) -> None:
    """Apunta una respuesta del asistente en las métricas."""
    LLM_LLAMADAS.labels(ruta=ruta).inc()
    LLM_LATENCIA.labels(ruta=ruta).observe(segundos)
    if resultado.get("bloqueada"):
        GUARDRAIL_BLOQUEOS.labels(motivo=resultado["bloqueada"]).inc()
    for herramienta in resultado.get("herramientas", []):
        HERRAMIENTAS_USADAS.labels(herramienta=herramienta).inc()
    for tipo, cantidad in (resultado.get("tokens") or {}).items():
        LLM_TOKENS.labels(tipo=tipo).inc(cantidad)


def actualizar_metricas_datos(
    posiciones: pd.DataFrame,
    retrasos: pd.DataFrame,
    incidencias: pd.DataFrame,
    historico: pd.DataFrame,
    ahora: pd.Timestamp | None = None,
) -> None:
    """Calcula las métricas de datos a partir de las tablas de la última carga."""
    ahora = ahora or pd.Timestamp.now(tz="UTC")
    TRENES_CIRCULANDO.set(len(posiciones))
    RETRASO_MEDIO.set(float(posiciones["retraso_min"].mean()) if len(posiciones) else 0)
    TRENES_CON_RETRASO.set(len(retrasos))
    for nivel in ("verde", "amarilla", "roja"):
        total = int((retrasos["alerta"] == nivel).sum()) if len(retrasos) else 0
        ALERTAS.labels(nivel=nivel).set(total)
    for nivel in ("afecta", "aviso", "info"):
        total = int((incidencias["nivel"] == nivel).sum()) if len(incidencias) else 0
        INCIDENCIAS.labels(nivel=nivel).set(total)
    if len(posiciones):
        DATOS_ANTIGUEDAD.set((ahora - posiciones["cargado_en"].max()).total_seconds())
        POSICIONES_GPS.set(float((posiciones["origen_posicion"] == "gps").mean()))
    CARGAS_TOTALES.set(len(historico))


def _bucle_datos(datos) -> None:
    while True:
        try:
            actualizar_metricas_datos(
                datos.posiciones_actuales(),
                datos.retrasos_actuales(),
                datos.incidencias_actuales(),
                datos.historico(),
            )
        except Exception as error:  # la BD puede estar apagada un momento
            log.warning("No se pudieron actualizar las métricas de datos: %s", error)
        time.sleep(INTERVALO_DATOS_S)


def iniciar(puerto: int = PUERTO_METRICAS) -> bool:
    """Abre la página /metrics y arranca la actualización periódica de datos.
    Devuelve False si ya estaba iniciado (por ejemplo, en otra pestaña)."""
    from src.ui import datos  # se importa aquí (y no arriba) para evitar importaciones circulares

    try:
        start_http_server(puerto)
    except OSError:
        return False
    threading.Thread(target=_bucle_datos, args=(datos,), daemon=True, name="metricas-datos").start()
    log.info("Métricas en http://localhost:%d/metrics", puerto)
    return True
