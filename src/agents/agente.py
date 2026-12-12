"""Agente de IA del centro de control ferroviario.

Un "agente" es un modelo de lenguaje (LLM) que, además de responder, puede decidir
llamar a herramientas (tools) para buscar datos reales antes de contestar.

Ejecutar desde la carpeta del proyecto (con Docker y Ollama encendidos):
    python -m src.agents.agente
"""

import json
import os
import time

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.messages import ToolMessage
from langchain_ollama import ChatOllama

from src.agents.guardrails import filtrar_salida, normalizar, revisar_entrada
from src.agents.herramientas import HERRAMIENTAS
from src.monitoring.metricas import registrar_error, registrar_respuesta

load_dotenv()

INSTRUCCIONES = """Eres el asistente del centro de control ferroviario de España.
Respondes SIEMPRE en español, de forma breve y clara.

CÓMO TRABAJAS:
- Para datos de trenes, retrasos o incidencias en tiempo real, usa las herramientas de datos.
- Si preguntan qué pasa de raro, qué es lo más grave o si hay problemas, usa detectar_anomalias.
- Para derechos de los viajeros, indemnizaciones, protocolos o significado de términos,
  usa la herramienta buscar_normativa y responde SOLO con lo que digan esos documentos.
- Nunca inventes números, trenes, porcentajes ni incidencias.
- Si las herramientas no devuelven datos, dilo con sinceridad.

LÍMITES:
- Solo hablas de la red ferroviaria y de los datos de este centro de control.
- No puedes modificar, borrar ni enviar datos: solo consultarlos.
- Si te preguntan otra cosa, explica amablemente que solo puedes ayudar con la red ferroviaria.
"""


def crear_modelo() -> ChatOllama:
    """Crea el modelo de lenguaje local (Ollama). El nombre del modelo sale del .env."""
    return ChatOllama(
        model=os.getenv("OLLAMA_MODEL", "llama3.2:3b"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        temperature=0,  # 0 = respuestas estables, sin "creatividad"
    )


def crear_agente(modelo=None):
    """Une el modelo + las herramientas + las instrucciones en un agente."""
    return create_agent(
        model=modelo or crear_modelo(),
        tools=HERRAMIENTAS,
        system_prompt=INSTRUCCIONES,
    )


# Palabras que indican una pregunta sobre normativa, derechos o protocolos (no datos en vivo).
TEMAS_DOCUMENTOS = [
    "devuel",
    "devolu",
    "indemniz",
    "reembols",
    "compens",
    "derecho",
    "reclam",
    "protocolo",
    "nivel de alerta",
    "niveles de alerta",
    "normativa",
    "reglamento",
    "que es",
    "que significa",
    "glosario",
    "movilidad reducida",
    "discapacidad",
    "puntualidad",
    "plazo",
]

INSTRUCCIONES_RAG = """Eres el asistente del centro de control ferroviario de España.
Responde en español, de forma breve, usando SOLO la información de los DOCUMENTOS.
Lee TODOS los documentos antes de responder: la respuesta puede estar en cualquiera.
Si los documentos no contienen la respuesta, di que no tienes esa información.
No inventes porcentajes, plazos ni datos."""


def es_pregunta_de_documentos(pregunta: str) -> bool:
    """Router: decide si la pregunta se responde con documentos (RAG) o con datos en vivo."""
    texto = normalizar(pregunta)
    return any(tema in texto for tema in TEMAS_DOCUMENTOS)


def responder_con_documentos(modelo, pregunta: str) -> dict:
    """RAG clásico: 1) buscar fragmentos, 2) dárselos al modelo, 3) responder con ellos."""
    from src.rag import almacen  # ChromaDB solo se carga si hace falta

    fragmentos = almacen.buscar(pregunta, k=4)
    contexto = "\n\n".join(
        f"[{i}] {f['titulo']} - {f.get('apartado') or ''}\n{f['texto']}"
        for i, f in enumerate(fragmentos, start=1)
    )
    mensajes = [
        {"role": "system", "content": INSTRUCCIONES_RAG},
        {"role": "user", "content": f"DOCUMENTOS:\n{contexto}\n\nPREGUNTA: {pregunta}"},
    ]
    mensaje = modelo.invoke(mensajes)
    respuesta = mensaje.content
    fuentes = []
    for f in fragmentos:
        cita = f"{f.get('titulo')} ({f.get('fuente')}, consultado {f.get('consultado')})"
        if cita not in fuentes:
            fuentes.append(cita)
    return {
        "respuesta": respuesta,
        "herramientas": ["buscar_normativa"],
        "fuentes": fuentes,
        "tokens": tokens_usados([mensaje]),
    }


def tokens_usados(mensajes) -> dict:
    """Suma los tokens de entrada y salida que informa el modelo (si los informa)."""
    total = {"entrada": 0, "salida": 0}
    for mensaje in mensajes:
        uso = getattr(mensaje, "usage_metadata", None) or {}
        total["entrada"] += uso.get("input_tokens", 0)
        total["salida"] += uso.get("output_tokens", 0)
    return total


def herramientas_usadas(mensajes) -> list[str]:
    """Devuelve los nombres de las herramientas que el agente llamó."""
    nombres = []
    for mensaje in mensajes:
        for llamada in getattr(mensaje, "tool_calls", None) or []:
            nombres.append(llamada["name"])
    return nombres


def fuentes_citadas(mensajes) -> list[str]:
    """Saca las fuentes de los documentos que devolvió buscar_normativa (sin repetir)."""
    fuentes = []
    for mensaje in mensajes:
        if isinstance(mensaje, ToolMessage) and mensaje.name == "buscar_normativa":
            try:
                fragmentos = json.loads(mensaje.content)
            except (TypeError, ValueError):
                continue
            for f in fragmentos if isinstance(fragmentos, list) else []:
                cita = f"{f.get('titulo')} ({f.get('fuente')}, consultado {f.get('consultado')})"
                if cita not in fuentes:
                    fuentes.append(cita)
    return fuentes


def preguntar(agente, pregunta: str, modelo=None) -> dict:
    """Pasa la pregunta por los guardrails y la responde:
    - preguntas de normativa/derechos/protocolos -> RAG directo (si se pasa el modelo),
    - el resto -> agente con herramientas de datos en vivo.
    Devuelve la respuesta, las herramientas usadas y las fuentes citadas."""
    inicio = time.perf_counter()
    revision = revisar_entrada(pregunta)
    if not revision["permitida"]:
        # Ni siquiera se llama a la IA: más rápido y más seguro.
        resultado = {
            "respuesta": revision["respuesta"],
            "herramientas": [],
            "fuentes": [],
            "bloqueada": revision["motivo"],
        }
        registrar_respuesta(resultado, "bloqueada", time.perf_counter() - inicio)
        return resultado

    ruta = "rag" if modelo is not None and es_pregunta_de_documentos(pregunta) else "agente"
    try:
        if ruta == "rag":
            rag = responder_con_documentos(modelo, pregunta)
            herramientas, fuentes, tokens = rag["herramientas"], rag["fuentes"], rag["tokens"]
            respuesta = filtrar_salida(rag["respuesta"])
        else:
            mensajes = agente.invoke({"messages": [{"role": "user", "content": pregunta}]})[
                "messages"
            ]
            herramientas, fuentes = herramientas_usadas(mensajes), fuentes_citadas(mensajes)
            tokens = tokens_usados(mensajes)
            respuesta = filtrar_salida(mensajes[-1].content)
    except Exception:
        registrar_respuesta({}, "error", time.perf_counter() - inicio)
        registrar_error("asistente")
        raise

    if fuentes:
        # La cita la añade el código, así nunca se olvida aunque el modelo no la escriba.
        respuesta += "\n\nFuentes:\n" + "\n".join(f"- {f}" for f in fuentes)
    resultado = {
        "respuesta": respuesta,
        "herramientas": herramientas,
        "fuentes": fuentes,
        "bloqueada": None,
        "tokens": tokens,
    }
    registrar_respuesta(resultado, ruta, time.perf_counter() - inicio)
    return resultado


def main() -> None:
    modelo = crear_modelo()
    agente = crear_agente(modelo)
    print("Centro de control ferroviario. Escribe tu pregunta (o 'salir').")
    while True:
        pregunta = input("\nTú: ").strip()
        if pregunta.lower() in {"salir", "exit", "q"}:
            break
        if not pregunta:
            continue
        resultado = preguntar(agente, pregunta, modelo)
        if resultado["bloqueada"]:
            print(
                f"\n[guardrail: pregunta bloqueada ({resultado['bloqueada']}), no se llamó a la IA]"
            )
        else:
            print(f"\n[herramientas usadas: {', '.join(resultado['herramientas']) or 'ninguna'}]")
        print(f"Agente: {resultado['respuesta']}")


if __name__ == "__main__":
    main()
