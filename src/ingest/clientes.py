"""Clientes HTTP para las fuentes de datos ferroviarios.

Fuentes (datos originales de Renfe y ADIF):
- RadarDeTrenes (https://radardetrenes.com): posiciones de la flota en tiempo real.
- Trenalia (https://trenalia.org): retrasos e incidencias.
"""

import logging
import time

import httpx
import pandas as pd

from src import config

log = logging.getLogger("clientes")


INTENTOS = 3
ESPERA_MAXIMA_S = 30
# Errores pasajeros que merece la pena reintentar: demasiadas peticiones o servidor caído
CODIGOS_REINTENTAR = {429, 500, 502, 503, 504}


def _segundos_de_espera(respuesta: httpx.Response | None, intento: int) -> float:
    """Cuánto esperar antes del siguiente intento.

    Si la API dice cuánto (cabecera Retry-After), se respeta (máx. 30 s).
    Si no, espera creciente: 2, 4, 8... segundos ("backoff exponencial").
    """
    if respuesta is not None:
        try:
            return min(float(respuesta.headers.get("Retry-After", "")), ESPERA_MAXIMA_S)
        except ValueError:
            pass
    return min(2**intento, ESPERA_MAXIMA_S)


def _get_json(url: str, params: dict | None = None, dormir=time.sleep) -> dict | list:
    """Hace una petición GET y devuelve el JSON.

    Si el fallo es pasajero (429, 5xx, tiempo agotado, red), lo reintenta hasta 3 veces
    esperando cada vez más. Si sigue fallando, lanza el error.
    """
    cabeceras = {"User-Agent": config.USER_AGENT, "Accept": "application/json"}
    for intento in range(1, INTENTOS + 1):
        respuesta = None
        try:
            respuesta = httpx.get(
                url, params=params, headers=cabeceras, timeout=config.HTTP_TIMEOUT
            )
            respuesta.raise_for_status()
            return respuesta.json()
        except httpx.HTTPStatusError:
            if respuesta.status_code not in CODIGOS_REINTENTAR or intento == INTENTOS:
                raise
        except httpx.TransportError:  # tiempo agotado, sin conexión...
            if intento == INTENTOS:
                raise
        espera = _segundos_de_espera(respuesta, intento)
        log.warning("Fallo pasajero en %s (intento %d), reintento en %s s", url, intento, espera)
        dormir(espera)
    raise RuntimeError("inalcanzable")  # pragma: no cover


def extraer_lista(datos: dict | list) -> list:
    """Busca la lista de registros dentro de la respuesta, tenga la forma que tenga."""
    if isinstance(datos, list):
        return datos
    for clave in ("trains", "delays", "incidents", "data", "items", "results"):
        valor = datos.get(clave)
        if isinstance(valor, list):
            return valor
    # Si no está en una clave conocida, cogemos la primera lista de registros (diccionarios)
    for valor in datos.values():
        if isinstance(valor, list) and valor and isinstance(valor[0], dict):
            return valor
    return []


def obtener_flota(tipo: str = "all") -> pd.DataFrame:
    """Trenes circulando ahora (RadarDeTrenes /fleet). tipo: 'ld', 'commuter' o 'all'.

    Límite de la API: 10 peticiones por minuto, no la llames en bucle.
    """
    datos = _get_json(f"{config.RADAR_BASE_URL}/fleet", params={"type": tipo})
    return limpiar_flota(pd.DataFrame(extraer_lista(datos)))


def obtener_retrasos(minimo: int = 5, limite: int = 1000) -> pd.DataFrame:
    """Trenes con `minimo` minutos o más de retraso (Trenalia /trains?min_delay=)."""
    params = {"min_delay": minimo, "limit": limite}
    datos = _get_json(f"{config.TRENALIA_BASE_URL}/trains", params=params)
    return pd.json_normalize(extraer_lista(datos))


def obtener_incidencias() -> pd.DataFrame:
    """Incidencias publicadas por ADIF (Trenalia /incidents)."""
    datos = _get_json(f"{config.TRENALIA_BASE_URL}/incidents")
    return pd.json_normalize(extraer_lista(datos))


def limpiar_flota(df: pd.DataFrame) -> pd.DataFrame:
    """Limpieza básica: tipos correctos, sin coordenadas vacías y sin duplicados."""
    if df.empty:
        return df
    df = df.copy()
    for col in ("latitude", "longitude", "delayMinutes"):
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    if "timestamp" in df.columns:
        df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", utc=True)
    columnas_coord = [c for c in ("latitude", "longitude") if c in df.columns]
    df = df.dropna(subset=columnas_coord)
    if "id" in df.columns:
        df = df.drop_duplicates(subset="id")
    if "delayMinutes" in df.columns:
        df["delayMinutes"] = df["delayMinutes"].fillna(0).clip(lower=0)
    return df.reset_index(drop=True)
