"""Tests del servidor MCP: un cliente MCP en memoria habla con el servidor.

No necesitan PostgreSQL: la consulta a la base de datos se sustituye por datos falsos.
"""

import json

import anyio
import pandas as pd
from mcp.shared.memory import create_connected_server_and_client_session

from src.agents import herramientas
from src.servidor_mcp.servidor import servidor


def usar_servidor(funcion):
    """Abre una sesión cliente-servidor en memoria y ejecuta 'funcion(sesion)'."""

    async def principal():
        async with create_connected_server_and_client_session(servidor._mcp_server) as sesion:
            return await funcion(sesion)

    return anyio.run(principal)


def test_el_servidor_publica_solo_herramientas_de_lectura():
    async def listar(sesion):
        return {h.name for h in (await sesion.list_tools()).tools}

    nombres = usar_servidor(listar)

    assert {"resumen_red", "detectar_anomalias", "buscar_normativa"} <= nombres
    assert not any(n.startswith(("borrar", "modificar", "insertar")) for n in nombres)


def test_una_herramienta_responde_por_mcp(monkeypatch):
    monkeypatch.setattr(
        herramientas,
        "consultar",
        lambda sql, params=None: pd.DataFrame([{"id_tren": "00622", "retraso_min": 45.0}]),
    )

    async def llamar(sesion):
        return await sesion.call_tool("trenes_mas_retrasados", {"limite": 3})

    resultado = usar_servidor(llamar)

    assert json.loads(resultado.content[0].text)[0]["id_tren"] == "00622"


def test_buscar_normativa_rechaza_preguntas_vacias():
    async def llamar(sesion):
        return await sesion.call_tool("buscar_normativa", {"pregunta": "  "})

    assert "error" in usar_servidor(llamar).content[0].text
