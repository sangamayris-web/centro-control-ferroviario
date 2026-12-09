"""Carga de los documentos del RAG (carpeta docs/fuentes) y división en fragmentos.

Cada documento .md empieza con una cabecera (entre líneas ---) con sus metadatos:
titulo, fuente (URL o referencia), consultado (fecha) y vigente (true/false).
Esos metadatos viajan con cada fragmento para poder CITAR la fuente en la respuesta.
"""

from pathlib import Path

from langchain_core.documents import Document
from langchain_text_splitters import MarkdownHeaderTextSplitter, RecursiveCharacterTextSplitter

CARPETA_FUENTES = Path(__file__).resolve().parents[2] / "docs" / "fuentes"


def leer_cabecera(texto: str) -> tuple[dict, str]:
    """Separa la cabecera de metadatos (entre ---) del contenido del documento."""
    metadatos: dict = {}
    if not texto.startswith("---"):
        return metadatos, texto
    _, cabecera, contenido = texto.split("---", 2)
    for linea in cabecera.strip().splitlines():
        if ":" in linea:
            clave, valor = linea.split(":", 1)
            valor = valor.strip()
            if valor.lower() in {"true", "false"}:
                valor = valor.lower() == "true"
            metadatos[clave.strip()] = valor
    return metadatos, contenido.strip()


def cargar_documentos(carpeta: Path = CARPETA_FUENTES) -> list[Document]:
    """Lee todos los .md de la carpeta y devuelve un Document por archivo."""
    documentos = []
    for ruta in sorted(carpeta.glob("*.md")):
        metadatos, contenido = leer_cabecera(ruta.read_text(encoding="utf-8"))
        metadatos.setdefault("titulo", ruta.stem)
        metadatos.setdefault("fuente", ruta.name)
        metadatos.setdefault("vigente", True)
        metadatos["archivo"] = ruta.name
        documentos.append(Document(page_content=contenido, metadata=metadatos))
    return documentos


def fragmentar(documentos: list[Document], tamano: int = 800, solape: int = 100) -> list[Document]:
    """Divide cada documento en fragmentos pequeños, primero por apartados (##)
    y después por tamaño. Cada fragmento conserva los metadatos de su documento."""
    por_apartados = MarkdownHeaderTextSplitter(
        headers_to_split_on=[("#", "documento"), ("##", "apartado")],
        strip_headers=False,  # el título del apartado se queda en el texto: mejora la búsqueda
    )
    por_tamano = RecursiveCharacterTextSplitter(chunk_size=tamano, chunk_overlap=solape)

    fragmentos = []
    for doc in documentos:
        for trozo in por_apartados.split_text(doc.page_content):
            metadatos = {**doc.metadata, **trozo.metadata}
            for texto in por_tamano.split_text(trozo.page_content):
                fragmentos.append(Document(page_content=texto, metadata=metadatos))
    return fragmentos
