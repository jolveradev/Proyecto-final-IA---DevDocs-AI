"""Limpieza de la especificación OpenAPI (solo versión 3.1.2).

Omite las versiones históricas (1.2, 2.0, 3.0.x, 3.2.x) y los borradores
*-editors.md para mantener una única versión estable en el índice.
"""

import re
from pathlib import Path

from ingestion.limpieza.comun import (
    get_document_type,
    split_blocks,
    split_front_matter,
    tidy_blank_lines,
)
from ingestion.limpieza.html_comun import clean_html, remove_comments

TARGET_VERSION_FILE = "3.1.2.md"

TOC_SECTION = re.compile(
    r"(?m)^#{1,3}\s+Table of Contents\s*\n.*?(?=^##\s)",
    re.DOTALL | re.IGNORECASE,
)


def clean_text(body: str) -> str:
    """Limpia HTML/anclas y quita la tabla de contenidos, respetando código."""
    body = TOC_SECTION.sub("", body, count=1)
    result = []
    for kind, content in remove_comments(split_blocks(body)):
        if kind == "prose":
            content = clean_html(content)
        result.append(content)
    return tidy_blank_lines("".join(result)).strip()


def read_document(file: Path, source: dict, source_dir: Path) -> dict | None:
    """Procesa únicamente versions/3.1.2.md; el resto devuelve None."""
    if file.name != TARGET_VERSION_FILE:
        return None

    relative_path = file.relative_to(source_dir)
    original = file.read_text(encoding="utf-8-sig")
    _, body = split_front_matter(original)
    text = clean_text(body)
    if not text:
        return None

    return {
        "technology": source["technology"],
        "version": source["version"],
        "document_type": get_document_type(source, relative_path),
        "title": "OpenAPI Specification 3.1.2",
        "source_url": f"{source['base_url']}v3.1.2.html",
        "source_path": relative_path.as_posix(),
        "text": text,
    }