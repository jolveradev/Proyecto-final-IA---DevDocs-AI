"""Genera los archivos limpios de data/processed/.

CÓMO EJECUTARLO (desde la carpeta del proyecto):
    python -m ingestion.limpiar react    # una o varias fuentes
    python -m ingestion.limpiar --all    # todas las que ya tienen limpieza
"""

import argparse
from pathlib import Path

# Reutilizamos la función que ya lee y valida config/fuentes.yaml
from ingestion.descargar_docs import load_sources
from ingestion.limpieza import (
    django, docker, fastapi, flask, git, javascript,
    nodejs, openapi, python, react, sqlalchemy, typescript,
    java, springboot, maven, postgresql, mongodb, redis,
)
from ingestion.limpieza.comun import write_jsonl

PROJECT_ROOT = Path(__file__).resolve().parent.parent  # carpeta del proyecto
DOCS_DIR = PROJECT_ROOT / "data" / "docs"              # lo descargado
OUTPUT_DIR = PROJECT_ROOT / "data" / "processed"       # el resultado

# Qué módulo limpia cada fuente. Al añadir una fuente, se agrega aquí.
CLEANERS = {
    "react": react,
    "typescript": typescript,
    "nodejs": nodejs,
    "javascript": javascript,
    "docker": docker,
    "git": git,
    "fastapi": fastapi,
    "openapi": openapi,
    "python": python,
    "flask": flask,
    "django": django,
    "sqlalchemy": sqlalchemy,
    "java": java,
    "springboot": springboot,
    "maven": maven,
    "postgresql": postgresql,
    "mongodb": mongodb,
    "redis": redis,
}


def clean_source(source: dict) -> None:
    """Limpia una fuente y genera su archivo .jsonl."""
    technology = source["technology"]
    source_dir = DOCS_DIR / technology
    output = OUTPUT_DIR / f"{technology}.jsonl"

    files = sorted(  # ordenados: el resultado es igual en cada ejecución
        file for file in source_dir.rglob("*")  # rglob busca en subcarpetas
        if file.suffix in source["extensions"]
    )
    if not files:
        raise SystemExit(f"No hay documentos en {source_dir}. Descárgalos primero.")

    read_document = CLEANERS[technology].read_document
    results = [read_document(file, source, source_dir) for file in files]
    # Un limpiador devuelve: un documento, una lista de documentos (un capítulo
    # con varias secciones) o None si el archivo no es una página
    documents = []
    skipped = 0
    for result in results:
        if result is None:
            skipped += 1
        elif isinstance(result, list):
            documents.extend(result)
        else:
            documents.append(result)
    if skipped:
        print(f"{technology}: {skipped} archivos no generan documento propio")
    write_jsonl(documents, output)
    print(f"{len(documents)} documentos guardados en {output}")


def main() -> None:
    """Lee qué fuentes se pidieron y las limpia una por una."""
    parser = argparse.ArgumentParser(description="Limpia la documentación descargada.")
    parser.add_argument("technologies", nargs="*", help=f"disponibles: {', '.join(CLEANERS)}")
    parser.add_argument("--all", action="store_true", help="todas las disponibles")
    arguments = parser.parse_args()

    if bool(arguments.technologies) == arguments.all:
        parser.error("indica una o más fuentes, o --all (no ambas cosas)")
    selected = list(CLEANERS) if arguments.all else arguments.technologies
    unknown = [name for name in selected if name not in CLEANERS]
    if unknown:
        parser.error(f"todavía no hay limpieza para: {', '.join(unknown)}")

    sources = load_sources(PROJECT_ROOT / "config" / "fuentes.yaml")
    by_name = {source["technology"]: source for source in sources}
    for name in selected:
        clean_source(by_name[name])


# Esto se ejecuta solo al correr el archivo, no al importar sus funciones
if __name__ == "__main__":
    main()
