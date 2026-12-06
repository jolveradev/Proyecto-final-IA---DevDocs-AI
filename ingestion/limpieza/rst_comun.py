"""Conversión de reStructuredText / Sphinx a Markdown limpio.

Compartido por Python, Flask, Django y SQLAlchemy. Qué hace:
    - Convierte títulos subrayados (===, ---, ~~~) en encabezados #, ##, ###.
    - Convierte bloques .. code-block::, .. console:: y literales :: en cercas ```.
    - Conserva avisos (.. note::, .. warning::) y definiciones (.. class::, .. function::).
    - Limpia roles en línea (:doc:, :ref:, :class:, :func:, ``código``) sin tocar código.
    - Descarta directivas de navegación/metadatos (toctree, index, include, rst-class).
"""

import re
import textwrap

from ingestion.limpieza.comun import split_blocks, tidy_blank_lines

ADORNMENT_CHARS = set("=-~^\"'+#*:._")

DIRECTIVE_RE = re.compile(r"^([ \t]*)\.\.\s+([a-zA-Z0-9_:-]+)::(?:\s*(.*))?$")
SUBSTITUTION_RE = re.compile(r"^[ \t]*\.\.\s+\|[^|]+\|\s+\w+::")
TARGET_RE = re.compile(r"^[ \t]*\.\.\s+_[^:]+:")
OPTION_RE = re.compile(r"^[ \t]*:[a-zA-Z0-9_-]+:(?:\s.*)?$")

DROP_DIRECTIVES = {
    "toctree", "index", "include", "rst-class", "cssclass", "contents",
    "meta", "raw", "highlight", "default-domain", "currentmodule",
    "moduleauthor", "sectionauthor", "codeauthor", "testsetup", "testcleanup",
    "tabularcolumns", "centered", "hlist", "image", "figure", "literalinclude",
    "autosummary", "autoclass", "autofunction", "automodule", "automethod",
}

CODE_DIRECTIVES = {
    "code-block", "code", "sourcecode", "console", "doctest",
    "testcode", "testoutput", "parsed-literal", "snippet",
}

ADMONITION_LABELS = {
    "note": "Note",
    "warning": "Warning",
    "tip": "Tip",
    "important": "Important",
    "caution": "Caution",
    "attention": "Attention",
    "danger": "Danger",
    "hint": "Hint",
    "seealso": "See also",
    "deprecated": "Deprecated",
    "versionadded": "Version added",
    "versionchanged": "Version changed",
    "versionremoved": "Version removed",
}

API_DIRECTIVES = {
    "function", "class", "method", "classmethod", "staticmethod",
    "attribute", "data", "decorator", "exception", "module",
    "setting", "option", "templatetag", "templatefilter",
    "fieldlookup", "django-admin", "django-admin-option", "envvar", "describe",
}

CODE_ROLES = {
    "func", "class", "meth", "attr", "mod", "data", "exc", "const", "obj",
    "param", "envvar", "option", "setting", "file", "command", "program",
    "kbd", "samp", "code", "literal", "c", "djadmin", "djadminopt",
    "ttag", "tfilter", "lookup", "field",
}

INLINE_PATTERN = re.compile(
    r"(?P<literal>``[^`\n]+``)"
    r"|:(?:[a-zA-Z0-9_-]+:)?(?P<role>[a-zA-Z0-9_-]+):`(?P<rbody>[^`\n]+)`"
    r"|`(?P<ltext>[^`<\n]+?)\s*<(?P<lurl>https?://[^>\s]+)>`_"
    r"|`(?P<ref>[^`\n]+)`_"
)


def _indent(line: str) -> int:
    return len(line) - len(line.lstrip(" "))


def _is_adornment(line: str) -> str:
    """Devuelve el carácter de adorno si la línea es una regla (p. ej. =====), o ''."""
    s = line.strip()
    if len(s) >= 3 and s[0] in ADORNMENT_CHARS and len(set(s)) == 1:
        return s[0]
    return ""


def _collect_indented(lines: list[str], start: int, base_indent: int) -> tuple[list[str], int]:
    """Recoge las líneas indentadas que pertenecen a un bloque y devuelve (bloque, siguiente_índice)."""
    block = []
    i = start
    while i < len(lines):
        line = lines[i]
        if line.strip() == "":
            block.append("")
            i += 1
        elif _indent(line) > base_indent:
            block.append(line)
            i += 1
        else:
            break

    while block and block[-1] == "":
        block.pop()
    return block, i


def _strip_directive_options(block: list[str]) -> list[str]:
    """Quita opciones :clave: valor al inicio de una directiva Sphinx."""
    i = 0
    while i < len(block) and block[i].strip() == "":
        i += 1
    while i < len(block) and OPTION_RE.match(block[i]):
        i += 1
        while i < len(block) and block[i].strip() and _indent(block[i]) > 0 and not OPTION_RE.match(block[i]):
            # Continuación multilínea de una opción solo si no hubo línea vacía
            break
    while i < len(block) and block[i].strip() == "":
        i += 1
    return block[i:]


def _dedent_lines(block: list[str]) -> list[str]:
    if not block:
        return []
    return textwrap.dedent("\n".join(block)).split("\n")


def _convert_lines(lines: list[str], heading_levels: dict) -> list[str]:
    """Convierte líneas de reST a Markdown manteniendo niveles de encabezado."""
    out = []
    i = 0
    n = len(lines)

    while i < n:
        line = lines[i].rstrip()
        stripped = line.strip()

        # 1. Título con línea superior e inferior (=== / Título / ===)
        if i + 2 < n and _is_adornment(line) and _indent(line) == 0:
            ch = _is_adornment(line)
            title = lines[i + 1].strip()
            if title and _is_adornment(lines[i + 2]) == ch and _indent(lines[i + 2]) == 0:
                key = (ch, True)
                level = heading_levels.setdefault(key, min(len(heading_levels) + 1, 6))
                out.append(f"{'#' * level} {title}")
                i += 3
                continue

        # 2. Título con solo línea inferior (Título / ===)
        if (
            i + 1 < n
            and stripped
            and _indent(line) == 0
            and not stripped.startswith((".. ", "- ", "* ", "| ", ":"))
            and _indent(lines[i + 1]) == 0
        ):
            ch = _is_adornment(lines[i + 1])
            if ch and len(lines[i + 1].strip()) >= max(3, len(stripped) - 2):
                key = (ch, False)
                level = heading_levels.setdefault(key, min(len(heading_levels) + 1, 6))
                out.append(f"{'#' * level} {stripped}")
                i += 2
                continue

        # 3. Sustituciones (.. |x| replace:: ...) y anclas (.. _etiqueta:)
        if SUBSTITUTION_RE.match(line) or TARGET_RE.match(line):
            base = _indent(line)
            _, i = _collect_indented(lines, i + 1, base)
            continue

        # 4. Directivas (.. nombre:: argumento)
        directive = DIRECTIVE_RE.match(line)
        if directive:
            base = len(directive.group(1).expandtabs(4))
            raw_name = directive.group(2).lower()
            name = raw_name.split(":")[-1]  # py:class -> class
            arg = (directive.group(3) or "").strip()
            block, next_i = _collect_indented(lines, i + 1, base)
            body_lines = _dedent_lines(_strip_directive_options(block))

            if raw_name in DROP_DIRECTIVES or name in DROP_DIRECTIVES:
                i = next_i
                continue

            if name == "rubric" and arg:
                out.append(f"### {arg}")
                i = next_i
                continue

            if name in CODE_DIRECTIVES:
                if name == "console":
                    lang = "console"
                elif name in ("doctest", "testcode"):
                    lang = "python"
                elif name == "testoutput":
                    lang = "text"
                else:
                    lang = arg.split()[0] if arg else ""
                code_text = "\n".join(body_lines).strip("\n")
                if code_text:
                    out.append(f"\n```{lang}\n{code_text}\n```\n")
                i = next_i
                continue

            if name in ADMONITION_LABELS:
                label = ADMONITION_LABELS[name]
                out.append(f"{label}: {arg}" if arg else f"{label}:")
                if body_lines:
                    out.extend(_convert_lines(body_lines, heading_levels))
                i = next_i
                continue

            if name in API_DIRECTIVES:
                if arg:
                    out.append(f"\n**`{arg}`**")
                if body_lines:
                    out.extend(_convert_lines(body_lines, heading_levels))
                i = next_i
                continue

            # Contenedores / pestañas / admonition genérica: conservamos el cuerpo
            if name in ("admonition", "topic", "sidebar", "tab", "group-tab") and arg:
                out.append(f"\n**{arg}**")
            if body_lines:
                out.extend(_convert_lines(body_lines, heading_levels))
            i = next_i
            continue

        # 5. Comentarios de reST (.. solo o .. texto)
        if stripped == ".." or stripped.startswith(".. "):
            base = _indent(line)
            _, i = _collect_indented(lines, i + 1, base)
            continue

        # 6. Bloques literales que terminan en "::"
        if stripped.endswith("::") and not stripped.startswith(":::"):
            base = _indent(line)
            # Buscar la siguiente línea no vacía para confirmar si es bloque indentado
            j = i + 1
            while j < n and lines[j].strip() == "":
                j += 1
            if j < n and _indent(lines[j]) > base:
                if stripped != "::":
                    prefix = line[:-2].rstrip() if line.endswith(" ::") else line[:-1]
                    out.append(prefix)
                block, next_i = _collect_indented(lines, j, base)
                code_text = "\n".join(_dedent_lines(block)).strip("\n")
                if code_text:
                    out.append(f"\n```\n{code_text}\n```\n")
                i = next_i
                continue

        out.append(line)
        i += 1

    return out


def _replace_inline(match: re.Match) -> str:
    if match.group("literal"):
        return "`" + match.group("literal")[2:-2] + "`"

    if match.group("role"):
        role = match.group("role").lower()
        body = match.group("rbody").strip()
        explicit = re.match(r"^(.+?)\s*<([^>]+)>$", body)
        label = explicit.group(1).strip() if explicit else body
        if label.startswith("~"):
            label = label.lstrip("~").split(".")[-1]
        if role in CODE_ROLES:
            if label.startswith("_") and "." in label:
                label = label.split(".")[-1]
            return f"`{label}`"
        return label

    if match.group("ltext"):
        return f"[{match.group('ltext').strip()}]({match.group('lurl')})"

    if match.group("ref"):
        return match.group("ref").strip()

    return match.group(0)


def clean_inline(prose: str) -> str:
    """Limpia roles y enlaces de reST dentro de la prosa."""
    text = INLINE_PATTERN.sub(_replace_inline, prose)
    text = text.replace("\\ ", " ")
    return text


def rst_to_markdown(raw_text: str) -> str:
    """Convierte un documento reStructuredText completo a Markdown limpio."""
    lines = raw_text.replace("\r\n", "\n").expandtabs(4).split("\n")
    converted = "\n".join(_convert_lines(lines, {}))

    cleaned = []
    for kind, content in split_blocks(converted):
        if kind == "prose":
            content = clean_inline(content)
        cleaned.append(content)

    return tidy_blank_lines("".join(cleaned)).strip()


def extract_title(markdown: str, fallback: str) -> str:
    """Devuelve el primer título # del Markdown, o un respaldo legible."""
    for line in markdown.split("\n"):
        if line.startswith("# "):
            return line[2:].strip()
    return fallback.replace("_", " ").replace("-", " ").title()