"""Limpieza de la documentación oficial de Flask."""

from pathlib import Path

from ingestion.limpieza.comun import get_document_type
from ingestion.limpieza.rst_comun import extract_title, rst_to_markdown

SKIP_NAMES = {"index.rst", "changes.rst", "license.rst", "contributing.rst"}


def flask_url(base_url: str, relative_path: Path) -> str:
    """docs/blueprints.rst -> [https://flask.palletsprojects.com/en/stable/blueprints.html](https://flask.palletsprojects.com/en/stable/blueprints.html)"""
    page = relative_path.relative_to("docs").with_suffix(".html")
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
        "source_url": flask_url(source["base_url"], relative_path),
        "source_path": relative_path.as_posix(),
        "text": text,
    }