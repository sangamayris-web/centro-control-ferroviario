"""Base de datos vectorial (ChromaDB) para el RAG.

RAG = Retrieval-Augmented Generation: antes de responder, el agente BUSCA los fragmentos
de documentos más parecidos a la pregunta y responde a partir de ellos, citando la fuente.

Para buscar "por significado" cada fragmento se convierte en un vector de números
(embedding) con el modelo bge-m3 de Ollama. Preguntas y fragmentos parecidos tienen
vectores cercanos.

Crear o actualizar el índice (con Ollama encendido):
    python -m src.rag.almacen
"""

import logging
import os
import shutil
from pathlib import Path

from dotenv import load_dotenv
from langchain_chroma import Chroma
from langchain_ollama import OllamaEmbeddings

from src.rag.documentos import cargar_documentos, fragmentar

load_dotenv()
log = logging.getLogger("rag")

CARPETA_CHROMA = Path(__file__).resolve().parents[2] / "data" / "chroma"
COLECCION = "normativa_ferroviaria"


def crear_embeddings() -> OllamaEmbeddings:
    """Modelo que convierte texto en vectores. Se elige en el .env (OLLAMA_EMBED_MODEL)."""
    return OllamaEmbeddings(
        model=os.getenv("OLLAMA_EMBED_MODEL", "bge-m3"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
    )


def abrir_almacen(embeddings=None) -> Chroma:
    """Abre la base de datos vectorial guardada en data/chroma."""
    return Chroma(
        collection_name=COLECCION,
        embedding_function=embeddings or crear_embeddings(),
        persist_directory=str(CARPETA_CHROMA),
    )


def indexar(embeddings=None) -> int:
    """Borra el índice anterior y lo vuelve a crear con los documentos de docs/fuentes."""
    if CARPETA_CHROMA.exists():
        shutil.rmtree(CARPETA_CHROMA)
    fragmentos = fragmentar(cargar_documentos())
    almacen = abrir_almacen(embeddings)
    almacen.add_documents(fragmentos)
    return len(fragmentos)


def buscar(pregunta: str, k: int = 4, almacen: Chroma | None = None) -> list[dict]:
    """Devuelve los k fragmentos más parecidos a la pregunta.

    GUARDRAIL en los datos: el filtro {"vigente": True} hace que NUNCA se usen
    documentos obsoletos, aunque sigan guardados en el índice.
    """
    almacen = almacen or abrir_almacen()
    resultados = almacen.similarity_search(pregunta, k=k, filter={"vigente": True})
    return [
        {
            "texto": doc.page_content,
            "titulo": doc.metadata.get("titulo"),
            "apartado": doc.metadata.get("apartado"),
            "fuente": doc.metadata.get("fuente"),
            "consultado": doc.metadata.get("consultado"),
        }
        for doc in resultados
    ]


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    total = indexar()
    log.info("Índice creado en %s con %d fragmentos", CARPETA_CHROMA, total)
    for r in buscar("¿Cuánto me devuelven si mi AVE llega con 70 minutos de retraso?", k=2):
        log.info("Prueba de búsqueda -> %s / %s", r["titulo"], r["apartado"])
