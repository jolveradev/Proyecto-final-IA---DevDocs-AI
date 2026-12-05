"""Limpieza de Pro Git (el libro de Git), escrito en AsciiDoc y no en Markdown.

Convierte AsciiDoc a Markdown para que las seis fuentes tengan el mismo formato:

    ANTES (AsciiDoc)                 DESPUÉS (Markdown)
    === Getting a Repository         # Getting a Repository
    [source,console]                 ```console
    ----                             $ git init
    $ git init                       ```
    ----
    (((git commands, init)))         (se quita: es una marca para el índice)

Cada capítulo (ch01..., A-..., B-..., C-...) incluye sus secciones. Se genera
UN documento por sección, igual que las páginas de git-scm.com.

Empieza a leer por read_document, al final del archivo.
"""

import re  # expresiones regulares: buscar patrones de texto
from functools import cache  # cache: recuerda el resultado y no lo recalcula
from pathlib import Path

from ingestion.limpieza.comun import CODIGO_EN_FRASE, tidy_blank_lines

# =============================================================================
# PATRONES
# =============================================================================

ANCLA = re.compile(r"\[\[([^\]]+)\]\]")                  # [[nombre]]
INCLUDE = re.compile(r"^include::([^\[]+)\[[^\]]*\]$")  # include::archivo[]
IMAGEN = re.compile(r"^image::[^\[]+\[(?P<texto>[^\]]*)\]$")

# Cosas que pueden aparecer dentro de una frase
INDICE_OCULTO = re.compile(r"\(\(\(.*?\)\)\)")           # (((marca de índice)))
INDICE_VISIBLE = re.compile(r"\(\((.*?)\)\)(?!\))")      # ((palabra))
REFERENCIA = re.compile(r"<<([^,>]+)(?:,\s*([^>]*))?>>") # <<ancla,texto>>
NOTA_AL_PIE = re.compile(r"footnote:\[((?:[^\[\]]|\[[^\]]*\])*)\]")
ENLACE = re.compile(r"(?:link:)?((?:https?://|link:)[^\s\[\]]+)\[([^\]]*)\]")
COMILLAS = re.compile(r'"`(.*?)`"')                      # "`texto`" = “texto”

AVISOS = {
    "[NOTE]": "Note:", "[TIP]": "Tip:", "[WARNING]": "Warning:",
    "[CAUTION]": "Caution:", "[IMPORTANT]": "Important:",
}


# =============================================================================
# PASO 1: juntar el capítulo con sus secciones
# =============================================================================

def expand_includes(file: Path, source_dir: Path) -> list[str]:
    """Devuelve las líneas del archivo, con cada include sustituido."""
    lines = []
    for line in file.read_text(encoding="utf-8-sig").replace("\r\n", "\n").split("\n"):
        found = INCLUDE.match(line.strip())
        if not found:
            lines.append(line)
            continue
        # La ruta puede ser relativa a la raíz o al archivo que incluye
        included = source_dir / found.group(1)
        if not included.is_file():
            included = file.parent / found.group(1)
        lines.append("")
        lines.extend(expand_includes(included, source_dir))  # extend: añade varias
        lines.append("")
    return lines


@cache
def anchor_titles(source_dir: Path) -> dict:
    """{ancla: título que le sigue}, para convertir referencias <<ancla>>."""
    titles = {}
    for file in source_dir.rglob("*.asc"):
        pending = []  # anclas vistas que esperan su título
        for line in file.read_text(encoding="utf-8-sig").split("\n"):
            line = line.strip()
            if line.startswith("[[") and line.endswith("]]"):
                pending.append(line[2:-2])
            elif line.startswith("=") and " " in line:
                for anchor in pending:
                    titles[anchor] = line.split(" ", 1)[1]
                pending = []
            elif line:
                pending = []
    return titles


# =============================================================================
# PASO 2: convertir AsciiDoc a Markdown
# =============================================================================

def convert_inline(line: str, titles: dict) -> str:
    """Convierte las marcas que aparecen dentro de una frase."""
    line = COMILLAS.sub("“\\1”", line)   # primero: usan comillas invertidas
    line = INDICE_OCULTO.sub("", line)
    line = INDICE_VISIBLE.sub(r"\1", line)
    line = ANCLA.sub("", line)

    def reference(found: re.Match) -> str:
        if found.group(2):
            return found.group(2)
        anchor = found.group(1).split("#")[-1]
        return "“" + titles.get(anchor, anchor) + "”"

    def link(found: re.Match) -> str:
        url = found.group(1).removeprefix("link:")
        text = found.group(2).rstrip("^")
        if not text:
            return url
        return "[" + text + "](" + url + ")"

    line = REFERENCIA.sub(reference, line)
    line = NOTA_AL_PIE.sub(r" (\1)", line)
    return ENLACE.sub(link, line)


def to_markdown(lines: list[str], titles: dict) -> str:
    """Recorre las líneas como un interruptor: dentro o fuera de código."""
    result = []
    closing = ""    # línea que cierra el bloque de código actual; "" = fuera
    language = ""   # lenguaje anunciado por [source,xxx]
    in_comment = False

    for line in lines:
        stripped = line.rstrip()

        # DENTRO de un bloque de código: se copia tal cual
        if closing:
            if stripped == closing:
                result.append("```")
                closing = ""
            else:
                result.append(line)
            continue

        # Comentarios: //// ... ////  y  // una línea
        if stripped.startswith("////"):
            in_comment = not in_comment
            continue
        if in_comment or stripped.startswith("//"):
            continue

        # Empieza un bloque de código: una línea de 4 o más guiones o puntos
        if len(stripped) >= 4 and stripped.strip("-") in ("",) or stripped == "....":
            closing = stripped
            result.append("```" + language)
            language = ""
            continue

        if stripped.startswith("[source"):
            language = stripped.strip("[]").removeprefix("source").strip(", ")
            continue
        if stripped in AVISOS:
            result.append(AVISOS[stripped])
            continue
        # Otras marcas que no son texto
        if stripped.startswith("[[") and stripped.endswith("]]"):
            continue
        if stripped.startswith("[") and stripped.endswith("]"):
            continue
        if stripped == "--" or (len(stripped) >= 4 and stripped.strip("=") == ""):
            continue
        if stripped.startswith(("ifdef::", "ifndef::", "endif::", "toc::")):
            continue

        image = IMAGEN.match(stripped)
        if image:
            result.append("Image: " + image["texto"].split(",")[0].strip('"'))
            continue

        # Títulos:  == capítulo, === sección, ==== subsección
        marks = len(stripped) - len(stripped.lstrip("="))
        if marks >= 2 and stripped[marks:marks + 1] == " ":
            title = convert_inline(stripped[marks + 1:], titles)
            result.append("#" * max(marks - 2, 1) + " " + title)
            continue

        # ".Título de una figura"  y  ". elemento numerado"
        if stripped.startswith(". "):
            stripped = "1. " + stripped[2:]
        elif stripped.startswith(".") and stripped[1:2] not in ("", ".", " "):
            stripped = stripped[1:]

        converted = convert_inline(stripped.removesuffix(" +"), titles)
        # Si la línea era solo una marca de índice, no se añade una línea vacía
        if converted.strip() or not stripped:
            result.append(converted)

    if closing:
        raise ValueError("Bloque de código sin cerrar en Pro Git")
    return tidy_blank_lines("\n".join(result)).strip()


# =============================================================================
# PASO 3: dividir el capítulo en secciones y crear los documentos
# =============================================================================

def split_sections(markdown: str) -> tuple[str, list]:
    """Devuelve (título del capítulo, [(título de sección, texto), ...])."""
    chapter = ""
    intro = []
    sections = []  # cada elemento: [título, lista de líneas]
    in_code = False

    for line in markdown.split("\n"):
        if line.startswith("```"):
            in_code = not in_code
        # El capítulo y las secciones usan "# "; el primero es el capítulo
        if not in_code and line.startswith("# "):
            if not chapter:
                chapter = line[2:].strip()
            else:
                sections.append([line[2:].strip(), [line]])
            continue
        if sections:
            sections[-1][1].append(line)  # [-1] = la última sección
        else:
            intro.append(line)

    # El sitio muestra la introducción del capítulo junto a su primera sección
    if sections and "".join(intro).strip():
        sections[0][1] = intro + [""] + sections[0][1]

    texts = []
    for title, lines in sections:
        texts.append((title, tidy_blank_lines("\n".join(lines)).strip()))
    return chapter, texts


def progit_url(base_url: str, file: Path, chapter: str, section: str) -> str:
    """.../book/en/v2/Git-Basics-Getting-a-Git-Repository"""
    name = chapter + " " + section
    letter = file.name.split("-")[0]
    if letter in ("A", "B", "C"):  # los apéndices llevan su letra
        name = "Appendix " + letter + ": " + name
    for symbol in ("`", "“", "”"):
        name = name.replace(symbol, "")
    return base_url + "/" + "-".join(name.split())


def read_document(file: Path, source: dict, source_dir: Path) -> list | None:
    """FUNCIÓN PRINCIPAL: de un capítulo saca un documento por sección.

    Los demás archivos .asc devuelven None: ya están dentro de su capítulo.
    """
    if file.parent != source_dir:  # solo los capítulos están en la raíz
        return None

    titles = anchor_titles(source_dir)
    markdown = to_markdown(expand_includes(file, source_dir), titles)
    chapter, sections = split_sections(markdown)

    documents = []
    for section, text in sections:
        documents.append({
            "technology": source["technology"],
            "version": source["version"],
            "document_type": source["paths"][0]["document_type"],
            "title": chapter + " - " + section,
            "source_url": progit_url(source["base_url"], file, chapter, section),
            "source_path": file.relative_to(source_dir).as_posix(),
            "text": text,
        })
    return documents
