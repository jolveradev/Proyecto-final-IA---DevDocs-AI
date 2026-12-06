"""Limpieza de la documentación de FastAPI (Markdown + MkDocs Material).

Qué hace con una página:
    - Inserta los ejemplos de código referenciados con {* ../../docs_src/... *}.
    - Convierte bloques de aviso/pestañas (/// tip, /// tab | ...) a texto claro.
    - Normaliza anclas { #nombre } -> {#nombre} para que rag/chunking.py las limpie.
    - Quita etiquetas HTML (<dfn>, <abbr>, <img>, etc.) y comentarios sin tocar código.
    - Omite los archivos .py de docs_src/ (solo sirven como fragmentos incluidos).
"""

import re
from pathlib import Path

from ingestion.limpieza.comun import (
    CODIGO_EN_FRASE,
    get_document_type,
    split_blocks,
    split_front_matter,
    tidy_blank_lines,
)
from ingestion.limpieza.html_comun import clean_html, keep_inline_code, remove_comments

# Inserciones de código de FastAPI: {* ../../docs_src/archivo.py hl[1:3] *}
INCLUDE_PATTERNS = (
    re.compile(r"^\s*\{\*\s*([^\*]+?)\s*\*\}\s*$"),
    re.compile(r"^\s*\{!\s*([^!]+?)\s*!\}\s*$"),
)

# Bloques de pymdownx: /// tip, /// note | Título, /// tab | Python 3.10+, ///
BLOCK_START = re.compile(r"^\s*///\s*([a-zA-Z0-9_-]+)(?:\s*\|\s*(.*))?$")
BLOCK_END = re.compile(r"^\s*///\s*$")

# Etiquetas HTML que usa FastAPI además de las de html_comun.py
EXTRA_HTML = re.compile(
    CODIGO_EN_FRASE + r"|</?(?:dfn|abbr|mark|figure|figcaption|iframe|picture|source)(?![\w-])[^<>]*>"
)

# Atributos de MkDocs Material como { .annotate } o { .md-button }
ATTR_LIST = re.compile(CODIGO_EN_FRASE + r"|\{\s*\.[^{}\n]+\}")

# Anclas en títulos: ## Título { #ancla } -> ## Título {#ancla}
HEADING_ANCHOR = re.compile(r"^(#{1,6}\s+.*?)\s*\{\s*(#[A-Za-z0-9_-]+)\s*\}\s*$")

LANG_BY_SUFFIX = {
    ".py": "python",
    ".sh": "bash",
    ".bash": "bash",
    ".console": "console",
    ".yml": "yaml",
    ".yaml": "yaml",
    ".json": "json",
    ".toml": "toml",
    ".dockerfile": "dockerfile",
    ".txt": "text",
}

BLOCK_LABELS = {
    "note": "Note",
    "tip": "Tip",
    "info": "Info",
    "warning": "Warning",
    "danger": "Danger",
    "caution": "Caution",
    "check": "Check",
    "details": "Details",
    "tab": "Tab",
}


def expand_code_includes(text: str, source_dir: Path) -> str:
    """Reemplaza {* ../../docs_src/... *} por el bloque de código real."""
    result = []
    for line in text.split("\n"):
        spec = None
        for pattern in INCLUDE_PATTERNS:
            found = pattern.match(line)
            if found:
                spec = found.group(1)
                break
        if not spec:
            result.append(line)
            continue

        path_match = re.search(r"(docs_src/[^\s]+)", spec)
        if not path_match:
            continue

        code_file = source_dir / path_match.group(1)
        if not code_file.is_file():
            continue

        code = code_file.read_text(encoding="utf-8-sig").replace("\r\n", "\n")

        # Si el include especifica un rango de líneas: ln[inicio:fin]
        ln_match = re.search(r"\bln\[(\d*):(\d*)\]", spec)
        if ln_match:
            lines = code.splitlines()
            start = int(ln_match.group(1)) - 1 if ln_match.group(1) else 0
            end = int(ln_match.group(2)) if ln_match.group(2) else len(lines)
            code = "\n".join(lines[max(start, 0):end])

        lang = LANG_BY_SUFFIX.get(code_file.suffix.lower(), "")
        if code_file.name.lower().startswith("dockerfile"):
            lang = "dockerfile"

        result.append(f"\n```{lang}\n{code.strip()}\n```\n")
    return "\n".join(result)


def clean_mkdocs_lines(prose: str) -> str:
    """Convierte bloques ///, quita directivas ::: de mkdocstrings y normaliza anclas."""
    lines = []
    skip_mkdocstrings = False

    for line in prose.split("\n"):
        if skip_mkdocstrings:
            if line.strip() == "" or line.startswith((" ", "\t")):
                continue
            skip_mkdocstrings = False

        if line.lstrip().startswith(":::"):
            skip_mkdocstrings = True
            continue

        if BLOCK_END.match(line):
            continue

        block = BLOCK_START.match(line)
        if block:
            kind = block.group(1).lower()
            label = BLOCK_LABELS.get(kind, kind.capitalize())
            title = (block.group(2) or "").strip()
            lines.append(f"{label}: {title}" if title else f"{label}:")
            continue

        line = HEADING_ANCHOR.sub(r"\1 {\2}", line)
        lines.append(line)
    return "\n".join(lines)


def clean_text(body: str, source_dir: Path) -> str:
    """Limpia la prosa y deja intactos los bloques de código."""
    expanded = expand_code_includes(body, source_dir)
    result = []
    for kind, content in remove_comments(split_blocks(expanded)):
        if kind == "prose":
            content = clean_mkdocs_lines(content)
            content = EXTRA_HTML.sub(keep_inline_code, content)
            content = ATTR_LIST.sub(keep_inline_code, content)
            content = clean_html(content)
        result.append(content)
    return tidy_blank_lines("".join(result)).strip()


def extract_title(header: dict, body: str, relative_path: Path) -> str:
    """Obtiene el título desde el front matter, el primer # o el nombre del archivo."""
    if header.get("title"):
        return str(header["title"]).strip()

    for line in body.split("\n"):
        if line.startswith("# "):
            title = line[2:].strip()
            if "{#" in title:
                title = title[:title.rfind("{#")].strip()
            elif "{ #" in title:
                title = title[:title.rfind("{ #")].strip()
            return title

    if relative_path.stem == "index":
        return relative_path.parent.name.replace("-", " ").title()
    return relative_path.stem.replace("-", " ").title()


def fastapi_url(base_url: str, relative_path: Path) -> str:
    """docs/en/docs/tutorial/dependencies/index.md -> .../tutorial/dependencies/"""
    page = relative_path.relative_to("docs/en/docs").with_suffix("")
    if page.name == "index":
        page = page.parent
    slug = page.as_posix().strip(".")
    return base_url + (slug + "/" if slug else "")


def read_document(file: Path, source: dict, source_dir: Path) -> dict | None:
    """Lee un .md de FastAPI; devuelve None para los .py de docs_src/."""
    relative_path = file.relative_to(source_dir)
    if file.suffix != ".md" or not relative_path.is_relative_to("docs/en/docs"):
        return None

    original = file.read_text(encoding="utf-8-sig")
    header, body = split_front_matter(original)
    text = clean_text(body, source_dir)
    if not text:
        return None
    doc_type = get_document_type(source, relative_path)
    if doc_type == "reference" and ":::" in body and len(text) < 400:
        return None
    
    return {
        "technology": source["technology"],
        "version": source["version"],
        "document_type": get_document_type(source, relative_path),
        "title": extract_title(header, text, relative_path),
        "source_url": fastapi_url(source["base_url"], relative_path),
        "source_path": relative_path.as_posix(),
        "text": text,
    }