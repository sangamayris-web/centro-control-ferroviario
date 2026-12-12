"""Detector de anomalías de la red: el código detecta, la IA explica.

Las reglas son sencillas y explicables (no hace falta un modelo de IA para detectar):

1. Retraso anómalo: un tren va con alerta roja (60 min o más) o lleva más del doble
   del retraso típico (la mediana) de los trenes de su mismo tipo.
2. Retraso que se propaga: el mismo tren aparece en varias cargas seguidas (de las últimas
   2 horas) y su retraso ha crecido 10 minutos o más (no es puntual: va a peor).
3. Retraso generalizado: 3 o más trenes del mismo tipo llevan 15 min o más de retraso a la
   vez (posible causa común: infraestructura, meteorología...).
4. Incidencia que afecta a varios servicios: una incidencia de nivel "afecta" que nombra
   2 o más líneas o regiones, o una línea con 2 o más incidencias activas a la vez.

Las funciones de detección reciben tablas de pandas y no tocan la base de datos,
así se pueden probar con datos falsos (tests/test_anomalias.py).
"""

import json
import re

import pandas as pd

from src.agents.herramientas import consultar

UMBRAL_ROJA = 60  # protocolo v2: alerta roja
UMBRAL_AMARILLA = 15  # protocolo v2: alerta amarilla
FACTOR_ANOMALO = 2  # "más del doble de lo típico"
MIN_TRENES_TIPO = 3  # para calcular lo "típico" de un tipo de tren hacen falta varios trenes
CRECIMIENTO_MIN = 10  # minutos que tiene que crecer un retraso para considerarse propagación
CARGAS_HISTORIAL = 3  # cuántas cargas del ETL se miran hacia atrás
VENTANA_HORAS = 2  # y solo si son de las últimas 2 horas (un tren de ayer es otro servicio)
MAX_POR_TIPO = 5  # como mucho 5 anomalías de cada tipo (las más graves)

ORDEN_GRAVEDAD = {"alta": 0, "media": 1}


def separar_lista(valor) -> list[str]:
    """Convierte '["R2", "R3"]', 'R2, R3' o 'R2 / R3' en ['R2', 'R3']."""
    if valor is None or (isinstance(valor, float) and pd.isna(valor)):
        return []
    if isinstance(valor, list):
        elementos = valor
    else:
        texto = str(valor).strip()
        try:
            cargado = json.loads(texto)
            elementos = cargado if isinstance(cargado, list) else [cargado]
        except ValueError:
            elementos = re.split(r"\s*(?:,|;|/|\|)\s*", texto)
    return sorted({str(e).strip() for e in elementos if str(e).strip()})


def retrasos_anomalos(retrasos: pd.DataFrame) -> list[dict]:
    """Regla 1: trenes en rojo o con más del doble del retraso típico de su tipo."""
    if retrasos.empty:
        return []
    tabla = retrasos.copy()
    tabla["producto"] = tabla["producto"].fillna("Sin tipo")
    tipicos = tabla.groupby("producto")["retraso_min"].agg(["median", "count"])
    anomalias = []
    for _, tren in tabla.sort_values("retraso_min", ascending=False).iterrows():
        retraso = float(tren["retraso_min"])
        tipico = tipicos.loc[tren["producto"]]
        doble = (
            tipico["count"] >= MIN_TRENES_TIPO
            and retraso >= UMBRAL_AMARILLA
            and retraso > FACTOR_ANOMALO * tipico["median"]
        )
        if retraso >= UMBRAL_ROJA or doble:
            motivo = (
                f"alerta roja ({retraso:.0f} min, umbral {UMBRAL_ROJA})"
                if retraso >= UMBRAL_ROJA
                else f"más del doble de lo típico en {tren['producto']} "
                f"({retraso:.0f} min frente a una mediana de {tipico['median']:.0f})"
            )
            anomalias.append(
                {
                    "tipo": "retraso_anomalo",
                    "gravedad": "alta" if retraso >= UMBRAL_ROJA else "media",
                    "titulo": f"Tren {tren['id_tren']} ({tren['producto']}): {retraso:.0f} min",
                    "detalle": f"Retraso anómalo: {motivo}.",
                }
            )
    return anomalias[:MAX_POR_TIPO]


def retrasos_que_crecen(historial: pd.DataFrame) -> list[dict]:
    """Regla 2: el retraso del mismo tren crece entre cargas (se propaga, no es puntual)."""
    if historial.empty or historial["cargado_en"].nunique() < 2:
        return []
    anomalias = []
    for id_tren, filas in historial.sort_values("cargado_en").groupby("id_tren"):
        if len(filas) < 2:
            continue
        primero, ultimo = filas["retraso_min"].iloc[0], filas["retraso_min"].iloc[-1]
        crecimiento = float(ultimo - primero)
        if crecimiento >= CRECIMIENTO_MIN:
            producto = filas["producto"].iloc[-1]
            anomalias.append(
                {
                    "tipo": "retraso_que_crece",
                    "gravedad": "alta" if ultimo >= UMBRAL_ROJA else "media",
                    "titulo": f"Tren {id_tren} ({producto}): de {primero:.0f} a {ultimo:.0f} min",
                    "detalle": (
                        f"El retraso se propaga: ha crecido {crecimiento:.0f} min en las "
                        f"últimas {len(filas)} cargas de datos."
                    ),
                    "_orden": -crecimiento,
                }
            )
    anomalias.sort(key=lambda a: a.pop("_orden"))
    return anomalias[:MAX_POR_TIPO]


def retraso_generalizado(retrasos: pd.DataFrame) -> list[dict]:
    """Regla 3: varios trenes del mismo tipo con retraso a la vez (posible causa común)."""
    if retrasos.empty:
        return []
    con_alerta = retrasos[retrasos["retraso_min"] >= UMBRAL_AMARILLA]
    conteo = con_alerta.groupby(con_alerta["producto"].fillna("Sin tipo"))["retraso_min"].agg(
        ["count", "mean"]
    )
    anomalias = []
    for producto, fila in conteo.sort_values("count", ascending=False).iterrows():
        if fila["count"] >= MIN_TRENES_TIPO:
            anomalias.append(
                {
                    "tipo": "retraso_generalizado",
                    "gravedad": "media",
                    "titulo": f"{int(fila['count'])} trenes {producto} con retraso",
                    "detalle": (
                        f"Retraso generalizado: {int(fila['count'])} trenes {producto} llevan "
                        f"{UMBRAL_AMARILLA} min o más (media {fila['mean']:.0f} min). "
                        "Puede haber una causa común."
                    ),
                }
            )
    return anomalias[:MAX_POR_TIPO]


def incidencias_multiservicio(incidencias: pd.DataFrame) -> list[dict]:
    """Regla 4: incidencias que afectan a varias líneas/regiones, o líneas con varias."""
    if incidencias.empty:
        return []
    afectan = incidencias[incidencias["nivel"] == "afecta"]
    anomalias = []
    for _, inc in afectan.iterrows():
        lineas, regiones = separar_lista(inc.get("linea")), separar_lista(inc.get("regiones"))
        if len(lineas) >= 2 or len(regiones) >= 2:
            donde = ", ".join(lineas or regiones)
            anomalias.append(
                {
                    "tipo": "incidencia_multiservicio",
                    "gravedad": "alta",
                    "titulo": str(inc.get("titulo") or "Incidencia sin título"),
                    "detalle": f"Incidencia que afecta a varios servicios: {donde}.",
                }
            )
    por_linea = {}
    for _, inc in incidencias[incidencias["nivel"].isin(["afecta", "aviso"])].iterrows():
        for linea in separar_lista(inc.get("linea")):
            por_linea.setdefault(linea, []).append(str(inc.get("titulo") or ""))
    for linea, titulos in sorted(por_linea.items(), key=lambda par: -len(par[1])):
        if len(titulos) >= 2:
            anomalias.append(
                {
                    "tipo": "incidencia_multiservicio",
                    "gravedad": "media",
                    "titulo": f"Línea {linea}: {len(titulos)} incidencias a la vez",
                    "detalle": "Varias incidencias activas en la misma línea: "
                    + "; ".join(t for t in titulos if t)
                    + ".",
                }
            )
    return anomalias[:MAX_POR_TIPO]


def detectar(historial: pd.DataFrame, incidencias: pd.DataFrame) -> list[dict]:
    """Aplica las 4 reglas y devuelve las anomalías, primero las más graves."""
    if historial.empty:
        actuales = historial
    else:
        actuales = historial[historial["cargado_en"] == historial["cargado_en"].max()]
    anomalias = (
        retrasos_anomalos(actuales)
        + retrasos_que_crecen(historial)
        + retraso_generalizado(actuales)
        + incidencias_multiservicio(incidencias)
    )
    return sorted(anomalias, key=lambda a: ORDEN_GRAVEDAD[a["gravedad"]])


def cargar_datos() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Lee de PostgreSQL los retrasos de las últimas cargas y las incidencias actuales."""
    historial = consultar(
        """
        SELECT id_tren, producto, retraso_min, cargado_en
        FROM retrasos
        WHERE cargado_en IN (
            SELECT DISTINCT cargado_en FROM retrasos ORDER BY cargado_en DESC LIMIT :cargas
        )
          AND cargado_en >= (SELECT MAX(cargado_en) FROM retrasos) - make_interval(hours => :horas)
        """,
        {"cargas": CARGAS_HISTORIAL, "horas": VENTANA_HORAS},
    )
    incidencias = consultar(
        """
        SELECT nivel, titulo, linea, regiones
        FROM incidencias
        WHERE cargado_en = (SELECT MAX(cargado_en) FROM incidencias)
        """
    )
    return historial, incidencias


def anomalias_actuales() -> list[dict]:
    """Atajo: lee los datos y detecta las anomalías de este momento."""
    return detectar(*cargar_datos())
