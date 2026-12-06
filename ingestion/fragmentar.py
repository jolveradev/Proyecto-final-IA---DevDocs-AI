"""Divide los documentos limpios (data/processed/) en chunks (data/chunks/).

CÓMO EJECUTARLO (desde la carpeta del proyecto):
    python -m ingestion.fragmentar git                 # una o varias fuentes
    python -m ingestion.fragmentar --all               # todas las que ya están limpias
    python -m ingestion.fragmentar git --target 1200 --max 2000 --overlap 200

Este archivo solo lee, llama a rag/chunking.py y guarda: la lógica del chunking
vive en rag/ para poder reutilizarla desde la API.
"""

import argparse
import json
import statistics
from pathlib import Path

from ingestion.limpieza.comun import write_jsonl
from rag.chunking import MAX_SIZE, OVERLAP, TARGET_SIZE, chunk_document

PROJECT_ROOT = Path(__file__).resolve().parent.parent
INPUT_DIR = PROJECT_ROOT / "data" / "processed"   # documentos limpios
OUTPUT_DIR = PROJECT_ROOT / "data" / "chunks"     # el resultado


def read_documents(path: Path) -> list[dict]:
    """Lee un .jsonl: un documento por línea."""
    with path.open(encoding="utf-8") as file:
        return [json.loads(line) for line in file if line.strip()]


def chunk_source(technology: str, target: int, maximum: int, overlap: int) -> None:
    """Fragmenta todos los documentos de una tecnología y guarda su .jsonl."""
    source_file = INPUT_DIR / f"{technology}.jsonl"
    if not source_file.exists():
        raise SystemExit(f"No existe {source_file}. Límpiala primero con ingestion.limpiar.")

    chunks = []
    documents = read_documents(source_file)
    for document in documents:
        chunks.extend(chunk_document(document, target, maximum, overlap))

    write_jsonl(chunks, OUTPUT_DIR / f"{technology}.jsonl")
    sizes = [len(chunk["text"]) for chunk in chunks]
    print(
        f"{technology}: {len(documents)} documentos -> {len(chunks)} chunks "
        f"(caracteres: mínimo {min(sizes)}, mediana {int(statistics.median(sizes))}, "
        f"máximo {max(sizes)})"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Divide los documentos limpios en chunks.")
    parser.add_argument("technologies", nargs="*", help="fuentes a fragmentar")
    parser.add_argument("--all", action="store_true", help="todas las de data/processed/")
    parser.add_argument("--target", type=int, default=TARGET_SIZE, help="tamaño objetivo (caracteres)")
    parser.add_argument("--max", type=int, default=MAX_SIZE, dest="maximum", help="tamaño máximo")
    parser.add_argument("--overlap", type=int, default=OVERLAP, help="solapamiento")
    arguments = parser.parse_args()

    if bool(arguments.technologies) == arguments.all:
        parser.error("indica una o más fuentes, o --all (no ambas cosas)")
    if arguments.all:
        selected = sorted(file.stem for file in INPUT_DIR.glob("*.jsonl"))
    else:
        selected = arguments.technologies

    for name in selected:
        chunk_source(name, arguments.target, arguments.maximum, arguments.overlap)


if __name__ == "__main__":
    main()
