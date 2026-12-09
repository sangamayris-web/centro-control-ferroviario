"""Agente de IA del centro de control ferroviario.

Un "agente" es un modelo de lenguaje (LLM) que, además de responder, puede decidir
llamar a herramientas (tools) para buscar datos reales antes de contestar.

Ejecutar desde la carpeta del proyecto (con Docker y Ollama encendidos):
    python -m src.agents.agente
"""

import os

from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_ollama import ChatOllama

from src.agents.herramientas import HERRAMIENTAS

load_dotenv()

INSTRUCCIONES = """Eres el asistente del centro de control ferroviario de España.
Respondes SIEMPRE en español, de forma breve y clara.

CÓMO TRABAJAS:
- Para cualquier dato de trenes, retrasos o incidencias, usa las herramientas.
- Nunca inventes números, trenes ni incidencias: usa solo lo que devuelven las herramientas.
- Si una herramienta no devuelve datos, dilo con sinceridad.
- Indica la hora de la última carga de datos cuando sea útil.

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


def herramientas_usadas(mensajes) -> list[str]:
    """Devuelve los nombres de las herramientas que el agente llamó."""
    nombres = []
    for mensaje in mensajes:
        for llamada in getattr(mensaje, "tool_calls", None) or []:
            nombres.append(llamada["name"])
    return nombres


def preguntar(agente, pregunta: str) -> dict:
    """Envía una pregunta al agente y devuelve la respuesta y las herramientas usadas."""
    resultado = agente.invoke({"messages": [{"role": "user", "content": pregunta}]})
    mensajes = resultado["messages"]
    return {
        "respuesta": mensajes[-1].content,
        "herramientas": herramientas_usadas(mensajes),
    }


def main() -> None:
    agente = crear_agente()
    print("Centro de control ferroviario. Escribe tu pregunta (o 'salir').")
    while True:
        pregunta = input("\nTú: ").strip()
        if pregunta.lower() in {"salir", "exit", "q"}:
            break
        if not pregunta:
            continue
        resultado = preguntar(agente, pregunta)
        print(f"\n[herramientas usadas: {', '.join(resultado['herramientas']) or 'ninguna'}]")
        print(f"Agente: {resultado['respuesta']}")


if __name__ == "__main__":
    main()
