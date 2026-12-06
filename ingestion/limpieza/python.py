"""Limpieza de la documentación oficial de Python (Tutorial y Reference)."""

from pathlib import Path

from ingestion.limpieza.comun import get_document_type
from ingestion.limpieza.rst_comun import extract_title, rst_to_markdown

SKIP_NAMES = {"index.rst", "contents.rst"}


def python_url(base_url: str, relative_path: Path) -> str:
    """Doc/tutorial/controlflow.rst -> [https://docs.python.org/3.13/tutorial/controlflow.html](https://docs.python.org/3.13/tutorial/controlflow.html)"""
    page = relative_path.relative_to("Doc").with_suffix(".html")
    return base_url + page.as_posix()


def read_document(file: Path, source: dict, source_dir: Path) -> dict | None:
    if file.name in SKIP_NAMES:
        return None

    relative_path = file.relative_to(source_dir)
    text = rst_to_markdown(file.read_text(encoding="utf-8-sig"))
    if len(text) < 100:
        return None

    return {
        "technology": source["technology"],
        "version": source["version"],
        "document_type": get_document_type(source, relative_path),
        "title": extract_title(text, file.stem),
        "source_url": python_url(source["base_url"], relative_path),
        "source_path": relative_path.as_posix(),
        "text": text,
    }