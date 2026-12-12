"""Servidor MCP del centro de control ferroviario.

MCP (Model Context Protocol) es un estándar para que CUALQUIER aplicación de IA
(Claude Desktop, VS Code, otro agente...) pueda usar herramientas externas.
Este servidor publica las herramientas de SOLO LECTURA del proyecto: así otra IA
puede consultar el estado de la red sin tocar la base de datos ni el código.

Arrancar (lo normal es que lo arranque la aplicación cliente):
    python -m src.servidor_mcp.servidor
Probarlo con un cliente de ejemplo:
    python -m src.servidor_mcp.probar
"""

from mcp.server.fastmcp import FastMCP

from src.agents import herramientas as h
from src.agents.guardrails import MAX_CARACTERES

servidor = FastMCP(
    "centro-control-ferroviario",
    instructions=(
        "Herramientas de solo lectura sobre la red ferroviaria española: estado de la red, "
        "trenes con retraso, incidencias, anomalías y normativa con fuentes. "
        "No permiten modificar datos."
    ),
)


@servidor.tool()
def resumen_red() -> str:
    """Resumen de la red en la última carga: trenes circulando, retraso medio,
    trenes con retraso e incidencias."""
    return h.resumen_red.invoke({})


@servidor.tool()
def trenes_mas_retrasados(limite: int = 10) -> str:
    """Trenes con más minutos de retraso ahora mismo (entre 1 y 20)."""
    return h.trenes_mas_retrasados.invoke({"limite": limite})


@servidor.tool()
def buscar_tren(id_tren: str) -> str:
    """Posición, origen, destino y retraso de un tren por su número (ej. '00622')."""
    return h.buscar_tren.invoke({"id_tren": id_tren})


@servidor.tool()
def incidencias_actuales(nivel: str = "todas") -> str:
    """Incidencias de la red. nivel: 'afecta', 'aviso', 'info' o 'todas'."""
    return h.incidencias_actuales.invoke({"nivel": nivel})


@servidor.tool()
def detectar_anomalias() -> str:
    """Anomalías de la red ahora: retrasos anómalos, retrasos que se propagan,
    retrasos generalizados e incidencias que afectan a varios servicios."""
    return h.detectar_anomalias.invoke({})


@servidor.tool()
def buscar_normativa(pregunta: str) -> str:
    """Busca en la normativa y el protocolo del centro de control (derechos de los
    viajeros, indemnizaciones, acciones ante anomalías). Devuelve fragmentos con fuente."""
    if not pregunta.strip() or len(pregunta) > MAX_CARACTERES:  # guardrail también aquí
        return '{"error": "Pregunta vacía o demasiado larga."}'
    return h.buscar_normativa.invoke({"pregunta": pregunta})


if __name__ == "__main__":
    servidor.run()  # transporte "stdio": el cliente habla con el servidor por la terminal
