"""Cliente MCP de ejemplo: arranca el servidor, lista sus herramientas y usa dos.

Necesita PostgreSQL encendido (docker compose up -d) y datos cargados:
    python -m src.servidor_mcp.probar
"""

import asyncio
import os
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

# El servidor se arranca con el mismo Python y las mismas variables de entorno que este script
SERVIDOR = StdioServerParameters(
    command=sys.executable, args=["-m", "src.servidor_mcp.servidor"], env=dict(os.environ)
)


async def main() -> None:
    async with stdio_client(SERVIDOR) as (lectura, escritura):
        async with ClientSession(lectura, escritura) as sesion:
            await sesion.initialize()

            herramientas = await sesion.list_tools()
            print("Herramientas del servidor MCP:")
            for herramienta in herramientas.tools:
                print(f"  - {herramienta.name}")

            for nombre in ("resumen_red", "detectar_anomalias"):
                resultado = await sesion.call_tool(nombre, {})
                print(f"\n{nombre}:\n{resultado.content[0].text}")


if __name__ == "__main__":
    asyncio.run(main())
