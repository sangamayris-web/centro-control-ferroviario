"""Descarga automática de datos: ejecuta el ETL cada pocos minutos.

Así el centro de control vigila la red de forma CONTINUA, sin que nadie pulse un botón,
y la regla "retraso que se propaga" tiene varias cargas seguidas que comparar.

- Se arranca solo con la app (si ETL_AUTOMATICO=true, el valor por defecto).
- Intervalo en ETL_INTERVALO_MIN (5 por defecto, mínimo 2): cada ETL hace 3 peticiones,
  muy por debajo del límite de RadarDeTrenes (10 por minuto).
- La primera vez también crea el índice del RAG si no existe: con Docker basta un comando.
- Si una descarga falla, lo apunta en las métricas y lo vuelve a intentar en la siguiente.

También se puede lanzar solo, sin la app:
    python -m src.ingest.programador
"""

import logging
import os
import threading
from datetime import datetime, timedelta, timezone

from src.monitoring import metricas

log = logging.getLogger("programador")

MINIMO_MIN = 2


def intervalo_minutos() -> int:
    """Minutos entre descargas (nunca menos de 2, para respetar los límites de las APIs)."""
    try:
        minutos = int(os.getenv("ETL_INTERVALO_MIN", "5"))
    except ValueError:
        minutos = 5
    return max(MINIMO_MIN, minutos)


def activado() -> bool:
    """¿Está encendida la descarga automática? (ETL_AUTOMATICO en el .env)."""
    return os.getenv("ETL_AUTOMATICO", "true").strip().lower() in {"1", "true", "si", "sí"}


# Estado que la interfaz muestra en la barra lateral.
estado = {"ultima": None, "proxima": None, "ultimo_error": None, "descargas": 0}


def descargar_una_vez(ejecutar=None) -> bool:
    """Ejecuta el ETL una vez. Devuelve True si fue bien. Nunca lanza errores."""
    if ejecutar is None:
        from src.ingest.etl import ejecutar
    try:
        filas = ejecutar()
    except Exception as error:  # API caída, BD apagada...: se reintenta en la siguiente vuelta
        metricas.ETL_EJECUCIONES.labels(resultado="error").inc()
        metricas.registrar_error("etl")
        estado["ultimo_error"] = str(error)
        log.warning("La descarga automática falló: %s", error)
        return False
    metricas.ETL_EJECUCIONES.labels(resultado="ok").inc()
    estado.update(ultima=datetime.now(timezone.utc), ultimo_error=None)
    estado["descargas"] += 1
    log.info("Descarga automática terminada: %s", filas)
    return True


def preparar_rag_si_falta(existe=None, indexar=None) -> bool:
    """Crea el índice del RAG si todavía no existe. Devuelve True si lo ha creado."""
    from src.rag import almacen

    existe = existe or (lambda: almacen.CARPETA_CHROMA.exists())
    indexar = indexar or almacen.indexar
    if existe():
        return False
    try:
        fragmentos = indexar()
    except Exception as error:  # Ollama apagado: el chat de normativa avisará
        metricas.registrar_error("datos")
        log.warning("No se pudo crear el índice del RAG (¿Ollama encendido?): %s", error)
        return False
    log.info("Índice del RAG creado: %d fragmentos", fragmentos)
    return True


def bucle(parar: threading.Event, ejecutar=None) -> None:
    """Prepara el RAG y descarga datos cada intervalo hasta que se pida parar."""
    preparar_rag_si_falta()
    while not parar.is_set():
        descargar_una_vez(ejecutar)
        espera = intervalo_minutos() * 60
        estado["proxima"] = datetime.now(timezone.utc) + timedelta(seconds=espera)
        parar.wait(espera)


def iniciar() -> threading.Thread | None:
    """Arranca la descarga automática en segundo plano (una sola vez por proceso)."""
    if not activado():
        log.info("Descarga automática desactivada (ETL_AUTOMATICO=false)")
        return None
    hilo = threading.Thread(
        target=bucle, args=(threading.Event(),), daemon=True, name="etl-automatico"
    )
    hilo.start()
    log.info("Descarga automática cada %d min", intervalo_minutos())
    return hilo


if __name__ == "__main__":
    from src import logs

    logs.configurar()
    bucle(threading.Event())
