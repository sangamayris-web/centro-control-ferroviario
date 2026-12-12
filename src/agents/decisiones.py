"""Aprobación humana: la persona que opera aprueba o rechaza las acciones propuestas.

La IA y las reglas solo PROPONEN. Nada se da por hecho hasta que una persona decide,
y cada decisión queda registrada (quién, qué, cuándo y por qué) en la tabla "decisiones".

- La acción propuesta sale del protocolo vigente (docs/fuentes/protocolo-centro-control.md):
  así hay una sola fuente de verdad, la misma que usa el RAG.
- Las herramientas de la IA y el servidor MCP son de solo lectura: no pueden decidir.
"""

import re
from functools import lru_cache
from pathlib import Path

import pandas as pd
from sqlalchemy import (
    Column,
    DateTime,
    Integer,
    MetaData,
    String,
    Table,
    Text,
    func,
    insert,
    select,
)
from sqlalchemy.engine import Engine

from src.db import obtener_engine

PROTOCOLO = Path(__file__).resolve().parents[2] / "docs" / "fuentes" / "protocolo-centro-control.md"

# Cada tipo de anomalía corresponde a una sección "## Situación anómala: ..." del protocolo.
SECCIONES = {
    "retraso_anomalo": "retraso anómalo de un tren",
    "retraso_que_crece": "retraso que se propaga",
    "retraso_generalizado": "retraso generalizado en un tipo de tren",
    "incidencia_multiservicio": "incidencia que afecta a varios servicios",
}
DECISIONES_VALIDAS = ("aprobada", "rechazada")
MAX_COMENTARIO = 300

metadata = MetaData()
tabla_decisiones = Table(
    "decisiones",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=True),
    Column("decidido_en", DateTime(timezone=True), server_default=func.now(), nullable=False),
    Column("operador", String(60), nullable=False),
    Column("tipo", String(40), nullable=False),
    Column("titulo", String(200), nullable=False),
    Column("accion", Text, nullable=False),
    Column("decision", String(10), nullable=False),
    Column("comentario", String(MAX_COMENTARIO)),
)


@lru_cache
def acciones_del_protocolo(ruta: Path = PROTOCOLO) -> dict[str, str]:
    """Lee el protocolo y devuelve {tipo de anomalía: texto de las acciones}."""
    texto = ruta.read_text(encoding="utf-8")
    acciones = {}
    for tipo, seccion in SECCIONES.items():
        patron = rf"## Situación anómala: {re.escape(seccion)}\s+(.*?)(?=\n## |\Z)"
        encontrado = re.search(patron, texto, flags=re.S | re.I)
        if encontrado:
            cuerpo = " ".join(encontrado.group(1).split())
            partes = cuerpo.split("Acciones:", 1)
            accion = (partes[1] if len(partes) == 2 else cuerpo).strip()
            acciones[tipo] = accion[:1].upper() + accion[1:]
    return acciones


def accion_propuesta(anomalia: dict) -> str:
    """Acción del protocolo para una anomalía (o un aviso si el protocolo no la recoge)."""
    return acciones_del_protocolo().get(
        anomalia["tipo"], "El protocolo no recoge esta situación: valorar con el responsable."
    )


def _engine(engine: Engine | None) -> Engine:
    engine = engine or obtener_engine()
    metadata.create_all(engine, checkfirst=True)  # crea la tabla la primera vez
    return engine


def guardar_decision(
    anomalia: dict,
    decision: str,
    operador: str,
    comentario: str = "",
    engine: Engine | None = None,
) -> None:
    """Guarda la decisión de la persona. Comprueba los datos antes (nada de valores raros)."""
    if decision not in DECISIONES_VALIDAS:
        raise ValueError(f"Decisión no válida: {decision}")
    operador = (operador or "").strip()[:60]
    if not operador:
        raise ValueError("Falta el nombre de la persona que decide")
    fila = {
        "operador": operador,
        "tipo": anomalia["tipo"],
        "titulo": anomalia["titulo"][:200],
        "accion": accion_propuesta(anomalia),
        "decision": decision,
        "comentario": (comentario or "").strip()[:MAX_COMENTARIO] or None,
    }
    with _engine(engine).begin() as conexion:
        conexion.execute(insert(tabla_decisiones).values(**fila))


def ultimas_decisiones(limite: int = 50, engine: Engine | None = None) -> pd.DataFrame:
    """Registro de decisiones, de la más reciente a la más antigua."""
    consulta = (
        select(
            tabla_decisiones.c.decidido_en,
            tabla_decisiones.c.operador,
            tabla_decisiones.c.decision,
            tabla_decisiones.c.titulo,
            tabla_decisiones.c.comentario,
            tabla_decisiones.c.accion,
        )
        .order_by(tabla_decisiones.c.id.desc())
        .limit(limite)
    )
    with _engine(engine).connect() as conexion:
        return pd.read_sql(consulta, conexion)


def decision_de(anomalia: dict, registro: pd.DataFrame) -> dict | None:
    """Última decisión tomada sobre esta misma situación (mismo título), si la hay."""
    if registro.empty:
        return None
    previas = registro[registro["titulo"] == anomalia["titulo"]]
    return None if previas.empty else previas.iloc[0].to_dict()
