"""Configuración de los logs (registros de lo que hace el sistema).

- LOG_FORMAT=texto (por defecto): líneas fáciles de leer en la terminal.
- LOG_FORMAT=json: una línea JSON por evento, como se recomienda en producción
  (tema 5: observabilidad). Así otras herramientas pueden buscar y filtrar los logs.
"""

import json
import logging
import os
from datetime import datetime, timezone

FORMATO_TEXTO = "%(asctime)s %(levelname)s %(name)s: %(message)s"


class FormatoJSON(logging.Formatter):
    """Convierte cada registro en una línea JSON."""

    def format(self, registro: logging.LogRecord) -> str:
        evento = {
            "hora": datetime.fromtimestamp(registro.created, tz=timezone.utc).isoformat(),
            "nivel": registro.levelname,
            "componente": registro.name,
            "mensaje": registro.getMessage(),
        }
        if registro.exc_info:
            evento["error"] = self.formatException(registro.exc_info)
        return json.dumps(evento, ensure_ascii=False)


def configurar(formato: str | None = None) -> None:
    """Prepara los logs de todo el programa según LOG_FORMAT (texto o json)."""
    formato = (formato or os.getenv("LOG_FORMAT", "texto")).lower()
    salida = logging.StreamHandler()
    salida.setFormatter(FormatoJSON() if formato == "json" else logging.Formatter(FORMATO_TEXTO))
    raiz = logging.getLogger()
    raiz.handlers = [salida]
    raiz.setLevel(logging.INFO)
    logging.getLogger("httpx").setLevel(logging.WARNING)  # menos ruido de cada petición
