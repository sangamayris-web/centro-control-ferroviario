"""Tests del RAG. Usan embeddings falsos: no necesitan Ollama."""

from langchain_chroma import Chroma
from langchain_core.embeddings import DeterministicFakeEmbedding

from src.rag.almacen import buscar
from src.rag.documentos import cargar_documentos, fragmentar, leer_cabecera


def test_leer_cabecera_separa_metadatos_y_contenido():
    texto = "---\ntitulo: Prueba\nvigente: false\n---\n# Hola\nContenido"
    metadatos, contenido = leer_cabecera(texto)
    assert metadatos == {"titulo": "Prueba", "vigente": False}
    assert contenido.startswith("# Hola")


def test_todos_los_documentos_tienen_titulo_y_fuente():
    documentos = cargar_documentos()
    assert len(documentos) >= 4
    for doc in documentos:
        assert doc.metadata["titulo"]
        assert doc.metadata["fuente"]
        assert isinstance(doc.metadata["vigente"], bool)


def test_fragmentos_conservan_la_fuente_y_el_apartado():
    fragmentos = fragmentar(cargar_documentos())
    assert len(fragmentos) > 10
    assert all(f.metadata.get("fuente") for f in fragmentos)
    assert any(f.metadata.get("apartado") for f in fragmentos)


def test_buscar_nunca_devuelve_documentos_obsoletos():
    almacen = Chroma(collection_name="test", embedding_function=DeterministicFakeEmbedding(size=32))
    almacen.add_documents(fragmentar(cargar_documentos()))

    resultados = buscar("niveles de alerta por retraso", k=50, almacen=almacen)

    assert resultados
    assert all("sustituido" not in r["titulo"].lower() for r in resultados)
