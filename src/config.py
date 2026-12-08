"""Configuración central: lee las variables de entorno del archivo .env."""

import os

from dotenv import load_dotenv

load_dotenv()

RADAR_BASE_URL = os.getenv("RADAR_BASE_URL", "https://radardetrenes.com/api/v1")
TRENALIA_BASE_URL = os.getenv("TRENALIA_BASE_URL", "https://trenalia.org/api/v1")
HTTP_TIMEOUT = float(os.getenv("HTTP_TIMEOUT", "20"))
USER_AGENT = "centro-control-ferroviario/0.1 (proyecto academico)"
