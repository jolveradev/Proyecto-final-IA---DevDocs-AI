"""Calcula los embeddings de los chunks y los guarda en ChromaDB (carpeta chroma/).

CÓMO EJECUTARLO (desde la carpeta del proyecto, con el entorno activado y la
clave GOOGLE_API_KEY en .env):
    python -m ingestion.indexar javascript --type guide --limit 20   # prueba corta
    python -m ingestion.indexar javascript --type guide              # la guía completa

Se puede repetir sin miedo: los chunks que ya están guardados se saltan, así
que si algo falla (por ejemplo, se acaba la cuota del día) basta con volver a
ejecutar el mismo comando para continuar donde se quedó.
"""

import argparse
import json
import time
from pathlib import Path

from rag import store
from rag.embed import BATCH_SIZE, embed_documents

CHUNKS_DIR = Path(__file__).resolve().parent.parent / "data" / "chunks"

# El plan gratuito de Google admite unos 30 000 tokens por minuto. Para no
# pasarnos, tras cada lote esperamos lo que corresponde a su tamaño.
CHARS_PER_TOKEN = 3        # cálculo prudente (el código gasta más tokens por letra)
TOKENS_PER_SECOND = 400    # unos 24 000 por minuto, con margen de seguridad
RETRIES = 3                # intentos por lote si Google responde "demasiadas peticiones"
RETRY_WAIT_SECONDS = 60


def read_chunks(technology: str, document_type: str | None, limit: int | None) -> list[dict]:
    """Lee data/chunks/<tecnología>.jsonl y aplica los filtros pedidos."""
    path = CHUNKS_DIR / f"{technology}.jsonl"
    if not path.exists():
        raise SystemExit(f"No existe {path}. Genera los chunks con ingestion.fragmentar.")
    with path.open(encoding="utf-8") as file:
        chunks = [json.loads(line) for line in file if line.strip()]
    if document_type:
        chunks = [chunk for chunk in chunks if chunk["document_type"] == document_type]
    return chunks[:limit] if limit else chunks   # [:limit] = los primeros `limit`


def text_to_embed(chunk: dict) -> str:
    """Texto que se convierte en vector: la ruta de títulos más el contenido.

    Así un chunk con solo código sigue "sabiendo" de qué tema trata. En
    ChromaDB se guarda el texto original, sin esta cabecera.
    """
    return f"{chunk['section']}\n\n{chunk['text']}"


def embed_with_retries(texts: list[str]) -> list[list[float]]:
    """Pide los embeddings; si Google dice 'demasiadas peticiones' (429), espera y reintenta."""
    for attempt in range(1, RETRIES + 1):
        try:
            return embed_documents(texts)
        except RuntimeError as error:
            if "429" in str(error) and attempt < RETRIES:
                print(f"  Límite de Google alcanzado; espero {RETRY_WAIT_SECONDS} s (intento {attempt}/{RETRIES})...")
                time.sleep(RETRY_WAIT_SECONDS)
            else:
                raise


def index_source(technology: str, document_type: str | None, limit: int | None) -> None:
    """Indexa los chunks de una tecnología que todavía no están en ChromaDB."""
    chunks = read_chunks(technology, document_type, limit)
    saved = store.existing_ids([chunk["chunk_id"] for chunk in chunks])
    pending = [chunk for chunk in chunks if chunk["chunk_id"] not in saved]
    print(f"{technology}: {len(chunks)} chunks seleccionados, {len(saved)} ya guardados, {len(pending)} por indexar")

    for start in range(0, len(pending), BATCH_SIZE):
        batch = pending[start:start + BATCH_SIZE]
        texts = [text_to_embed(chunk) for chunk in batch]
        vectors = embed_with_retries(texts)
        store.add_chunks(batch, vectors)     # se guarda en cada lote: nada se pierde si se corta
        print(f"  indexados {start + len(batch)}/{len(pending)}")

        if start + BATCH_SIZE < len(pending):          # pausa, salvo tras el último lote
            tokens = sum(len(text) for text in texts) / CHARS_PER_TOKEN
            time.sleep(tokens / TOKENS_PER_SECOND)
    print(f"Chunks guardados en total en ChromaDB: {store.count()}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Guarda los chunks y sus embeddings en ChromaDB.")
    parser.add_argument("technologies", nargs="+", help="fuentes a indexar, por ejemplo: javascript")
    parser.add_argument("--type", dest="document_type", help="solo este document_type (guide, reference...)")
    parser.add_argument("--limit", type=int, help="solo los primeros N chunks (para probar)")
    arguments = parser.parse_args()

    for name in arguments.technologies:
        index_source(name, arguments.document_type, arguments.limit)


if __name__ == "__main__":
    main()
