"""Prueba la recuperación: escribe una pregunta y muestra los chunks más parecidos.

CÓMO EJECUTARLO (después de indexar con ingestion.indexar):
    python -m ingestion.buscar "¿Qué es un closure?"
    python -m ingestion.buscar "¿Cómo funcionan las promesas?" --top-k 3 --tech javascript

Cada búsqueda usa UNA petición de embedding (la de la pregunta) y ninguna de
generación, así que no gasta las 20 respuestas diarias de Gemini.
"""

import argparse

from rag import store
from rag.embed import embed_query


def main() -> None:
    parser = argparse.ArgumentParser(description="Busca los chunks más parecidos a una pregunta.")
    parser.add_argument("question", help="la pregunta, entre comillas")
    parser.add_argument("--top-k", type=int, default=4, help="cuántos chunks mostrar")
    parser.add_argument("--tech", help="filtrar por tecnología, por ejemplo: javascript")
    parser.add_argument("--version", help="filtrar por versión")
    arguments = parser.parse_args()

    if store.count() == 0:
        raise SystemExit("ChromaDB está vacío. Indexa primero con: python -m ingestion.indexar javascript --type guide")

    results = store.search(embed_query(arguments.question), arguments.top_k, arguments.tech, arguments.version)
    print(f"Pregunta: {arguments.question}\n")
    for position, result in enumerate(results, start=1):
        print(f"[{position}] score {result['score']:.3f} | {result['title']} > {result['section']}")
        print(f"    {result['source']}")
        print(f"    {result['text'][:160]!r}...\n")


if __name__ == "__main__":
    main()
