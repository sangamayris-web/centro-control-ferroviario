"""Informe de situación: detectar -> consultar el protocolo -> explicar y proponer acciones.

Es el "operador asistido" del enunciado. Funciona en 3 pasos:
  1. El CÓDIGO detecta las anomalías (src/agents/anomalias.py). Es rápido y no se equivoca
     con los números.
  2. El RAG busca en el protocolo del centro de control qué hacer en cada tipo de situación.
  3. La IA redacta el informe: explica cada anomalía y propone acciones SOLO a partir del
     protocolo. El código añade las fuentes al final.

La IA propone, pero no ejecuta nada: decide siempre una persona (ver LÍMITES).
"""

import json
import time

from src.agents.guardrails import filtrar_salida
from src.monitoring.metricas import registrar_error, registrar_respuesta

MAX_ANOMALIAS_IA = 8  # a la IA solo le pasamos las más graves: respuesta más rápida y centrada

# Qué buscar en el protocolo para cada tipo de anomalía.
CONSULTAS_PROTOCOLO = {
    "retraso_anomalo": "acciones ante un retraso anómalo o alerta roja de un tren",
    "retraso_que_crece": "acciones cuando un retraso se propaga y crece entre cargas",
    "retraso_generalizado": "acciones ante un retraso generalizado de varios trenes",
    "incidencia_multiservicio": "acciones ante una incidencia que afecta a varios servicios",
}

INSTRUCCIONES_INFORME = """Eres el asistente del centro de control ferroviario de España.
Escribe un INFORME DE SITUACIÓN breve en español para la persona que opera la red.

Usa SOLO las ANOMALÍAS y el PROTOCOLO que te doy. Estructura:
1. Resumen: una frase con lo más grave.
2. Situaciones detectadas: una línea por anomalía, diciendo qué pasa y por qué es anómala.
3. Acciones propuestas: para cada tipo de situación, las acciones que indica el PROTOCOLO,
   citando el número del fragmento entre corchetes, por ejemplo [1].

LÍMITES: no inventes trenes, números ni acciones que no estén en el protocolo.
Son propuestas: la decisión la toma siempre una persona del centro de control."""

SIN_ANOMALIAS = (
    "Informe de situación: no se detectan anomalías en la última carga de datos. "
    "No hay trenes en alerta roja, retrasos que crezcan, retrasos generalizados ni "
    "incidencias que afecten a varios servicios."
)


def buscar_protocolo(anomalias: list[dict], buscar=None) -> list[dict]:
    """Busca en el RAG los fragmentos del protocolo para los tipos de anomalía presentes."""
    if buscar is None:
        from src.rag.almacen import buscar  # ChromaDB solo se carga si hace falta
    fragmentos, vistos = [], set()
    for tipo in dict.fromkeys(a["tipo"] for a in anomalias):  # tipos sin repetir, en orden
        for fragmento in buscar(CONSULTAS_PROTOCOLO[tipo], k=2):
            clave = (fragmento.get("titulo"), fragmento.get("texto"))
            if clave not in vistos:
                vistos.add(clave)
                fragmentos.append(fragmento)
    return fragmentos


def generar_informe(modelo, anomalias: list[dict] | None = None, buscar=None) -> dict:
    """Devuelve {"respuesta", "anomalias", "fuentes", "herramientas", "tokens"}."""
    inicio = time.perf_counter()
    try:
        if anomalias is None:
            from src.agents.anomalias import anomalias_actuales

            anomalias = anomalias_actuales()
        if not anomalias:
            resultado = {
                "respuesta": SIN_ANOMALIAS,
                "anomalias": [],
                "fuentes": [],
                "herramientas": ["detectar_anomalias"],
                "tokens": {},
            }
            registrar_respuesta(resultado, "informe", time.perf_counter() - inicio)
            return resultado

        anomalias = anomalias[:MAX_ANOMALIAS_IA]
        fragmentos = buscar_protocolo(anomalias, buscar)
        protocolo = "\n\n".join(
            f"[{i}] {f.get('titulo')} - {f.get('apartado') or ''}\n{f.get('texto')}"
            for i, f in enumerate(fragmentos, start=1)
        )
        mensajes = [
            {"role": "system", "content": INSTRUCCIONES_INFORME},
            {
                "role": "user",
                "content": f"ANOMALÍAS:\n{json.dumps(anomalias, ensure_ascii=False, indent=1)}"
                f"\n\nPROTOCOLO:\n{protocolo or '(sin fragmentos)'}",
            },
        ]
        mensaje = modelo.invoke(mensajes)
    except Exception:
        registrar_error("informe")
        raise

    fuentes = []
    for f in fragmentos:
        cita = f"{f.get('titulo')} ({f.get('fuente')}, consultado {f.get('consultado')})"
        if cita not in fuentes:
            fuentes.append(cita)
    respuesta = filtrar_salida(mensaje.content)
    if fuentes:
        respuesta += "\n\nFuentes:\n" + "\n".join(f"- {f}" for f in fuentes)
    uso = getattr(mensaje, "usage_metadata", None) or {}
    resultado = {
        "respuesta": respuesta,
        "anomalias": anomalias,
        "fuentes": fuentes,
        "herramientas": ["detectar_anomalias", "buscar_normativa"],
        "tokens": {
            "entrada": uso.get("input_tokens", 0),
            "salida": uso.get("output_tokens", 0),
        },
    }
    registrar_respuesta(resultado, "informe", time.perf_counter() - inicio)
    return resultado
