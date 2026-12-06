"""Limpieza de la documentación oficial de Django (.txt en formato reST)."""

from pathlib import Path

from ingestion.limpieza.comun import get_document_type
from ingestion.limpieza.rst_comun import extract_title, rst_to_markdown


def django_url(base_url: str, relative_path: Path) -> str:
    """docs/intro/tutorial01.txt -> [https://docs.djangoproject.com/en/5.2/intro/tutorial01/](https://docs.djangoproject.com/en/5.2/intro/tutorial01/)"""
    page = relative_path.relative_to("docs").with_suffix("")
    if page.name == "index":
        page = page.parent
    slug = page.as_posix().strip(".")
    return base_url + (slug + "/" if slug else "")


def read_document(file: Path, source: dict, source_dir: Path) -> dict | None:
    relative_path = file.relative_to(source_dir)
    text = rst_to_markdown(file.read_text(encoding="utf-8-sig"))
    if len(text) < 150:
        return None

    return {
        "technology": source["technology"],
        "version": source["version"],
        "document_type": get_document_type(source, relative_path),
        "title": extract_title(text, file.stem),
        "source_url": django_url(source["base_url"], relative_path),
        "source_path": relative_path.as_posix(),
        "text": text,
    }