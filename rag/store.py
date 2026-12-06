"""Almacenamiento en ChromaDB: guarda los chunks con sus vectores y busca los
más parecidos a una pregunta.

ChromaDB es una base de datos pensada para vectores. De cada chunk guarda:
    - su vector (lo calculamos nosotros con Google AI, ver rag/embed.py)
    - su texto
    - sus metadatos (tecnología, versión, fuente...), que permiten filtrar
Los datos quedan en la carpeta chroma/ del proyecto: al reiniciar el programa
NO se pierden (la carpeta está en .gitignore, no se sube a GitHub).

Dos decisiones importantes:
    - Distancia por COSENO: mide el ángulo entre vectores, es decir, si dos
      textos "apuntan" al mismo significado. La distancia es 1 - similitud, y
      aquí devolvemos la similitud (score): 1 = igual, 0 = sin relación.
    - embedding_function=None: Chroma trae un modelo propio de embeddings, pero
      el enunciado pide que los vectores salgan de Google AI. Siempre le damos
      nosotros los vectores y así nunca usa el suyo.
"""

from functools import cache  # cache: recuerda el resultado y no lo recalcula
from pathlib import Path

import chromadb

CHROMA_PATH = Path(__file__).resolve().parent.parent / "chroma"
COLLECTION_NAME = "devdocs"

# Datos de cada chunk que se guardan como metadatos (todos texto o número)
METADATA_FIELDS = (
    "technology", "version", "document_type", "title", "section",
    "source_url", "source_path", "chunk_index",
)


@cache
def get_collection() -> chromadb.Collection:
    """Abre (o crea la primera vez) la colección donde viven todos los chunks."""
    client = chromadb.PersistentClient(path=str(CHROMA_PATH))
    return client.get_or_create_collection(
        COLLECTION_NAME,
        configuration={"hnsw": {"space": "cosine"}},  # distancia por coseno
        embedding_function=None,
    )


def count() -> int:
    """Cuántos chunks hay guardados."""
    return get_collection().count()


def existing_ids(ids: list[str]) -> set[str]:
    """De esta lista de identificadores, cuáles ya están guardados.

    Sirve para no volver a pedir embeddings (que gastan cuota) de lo ya hecho.
    """
    if not ids:
        return set()
    # include=[] = solo queremos los identificadores, no los textos ni vectores
    found = get_collection().get(ids=ids, include=[])
    return set(found["ids"])


def add_chunks(chunks: list[dict], vectors: list[list[float]]) -> None:
    """Guarda los chunks con su vector. vectors[i] es el vector de chunks[i].

    upsert = "insertar o actualizar": si el chunk ya existía, se reemplaza en
    lugar de duplicarse, así que repetir la carga es seguro.
    """
    if len(chunks) != len(vectors):
        raise ValueError("Debe haber un vector por cada chunk")
    get_collection().upsert(
        ids=[chunk["chunk_id"] for chunk in chunks],
        embeddings=vectors,
        documents=[chunk["text"] for chunk in chunks],
        metadatas=[{name: chunk[name] for name in METADATA_FIELDS} for chunk in chunks],
    )


def search(
    query_vector: list[float],
    top_k: int = 4,
    technology: str | None = None,
    version: str | None = None,
) -> list[dict]:
    """Devuelve los `top_k` chunks más parecidos al vector de la pregunta.

    technology y version son filtros opcionales: si se indican, solo se buscan
    chunks de esa tecnología (y versión).

    Cada resultado es un diccionario con:
        id, text, score (similitud: 1 = igual), source (la URL de la fuente),
        title, section, technology, version, document_type, source_path
    ordenados del más parecido al menos parecido.
    """
    collection = get_collection()
    if collection.count() == 0:
        return []

    # Armamos el filtro: ninguno, uno, o los dos juntos ($and = "y")
    conditions = []
    if technology:
        conditions.append({"technology": technology})
    if version:
        conditions.append({"version": version})
    where = None
    if len(conditions) == 1:
        where = conditions[0]
    elif len(conditions) > 1:
        where = {"$and": conditions}

    response = collection.query(
        query_embeddings=[query_vector],
        n_results=top_k,
        where=where,
        include=["documents", "metadatas", "distances"],
    )

    # Chroma responde con listas dentro de listas (una por pregunta); como
    # mandamos una sola pregunta, nos quedamos con la posición [0]
    results = []
    for chunk_id, text, metadata, distance in zip(
        response["ids"][0],
        response["documents"][0],
        response["metadatas"][0],
        response["distances"][0],
    ):
        results.append({
            "id": chunk_id,
            "text": text,
            "score": round(1 - distance, 4),  # distancia -> similitud
            "source": metadata["source_url"],
            **metadata,                       # ** copia aquí el resto de metadatos
        })
    return results
