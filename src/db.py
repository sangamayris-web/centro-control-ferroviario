"""Conexión a PostgreSQL con SQLAlchemy. Las credenciales salen del archivo .env."""

import os

from dotenv import load_dotenv
from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL, Engine

load_dotenv()


def url_bd() -> URL:
    """Construye la dirección de la base de datos a partir de las variables de entorno."""
    return URL.create(
        "postgresql+psycopg",
        username=os.getenv("POSTGRES_USER", "ferroviario"),
        password=os.getenv("POSTGRES_PASSWORD", ""),
        host=os.getenv("POSTGRES_HOST", "localhost"),
        port=int(os.getenv("POSTGRES_PORT", "5432")),
        database=os.getenv("POSTGRES_DB", "centro_control"),
    )


def obtener_engine() -> Engine:
    """Devuelve el 'motor' de SQLAlchemy, el objeto que habla con PostgreSQL."""
    return create_engine(url_bd(), pool_pre_ping=True)


def comprobar_conexion(engine: Engine) -> str:
    """Devuelve la versión de PostgreSQL si la conexión funciona."""
    with engine.connect() as conexion:
        return conexion.execute(text("SELECT version()")).scalar_one()
