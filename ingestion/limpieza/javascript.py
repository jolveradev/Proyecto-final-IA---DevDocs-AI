"""Limpieza propia de JavaScript (documentación de MDN).

MDN usa "macros" entre llaves dobles, que su sitio reemplaza al publicar:

    ANTES                                   DESPUÉS
    {{jsxref("Array")}}                     Array
    {{Glossary("binding", "bindings")}}     bindings
    {{optional_inline}}                     (optional)
    {{Compat}}                              (se quita, con su título de sección)
    {{InteractiveExample("...")}}           (se quita; el código se queda)

Empieza a leer por read_document, al final del archivo.
"""

import re  # expresiones regulares: buscar patrones de texto
from pathlib import Path

from ingestion.limpieza.comun import (
    CODIGO_EN_FRASE,
    get_document_type,
    split_blocks,
    split_front_matter,
    tidy_blank_lines,
)
from ingestion.limpieza.html_comun import clean_text

# =============================================================================
# PATRONES
# =============================================================================

# Una macro:  {{nombre}}  o  {{nombre(argumentos)}}
MACRO = re.compile(
    CODIGO_EN_FRASE                                     # el código se respeta
    + r"|\{\{\s*(?P<nombre>[A-Za-z_][\w-]*)\s*"         # {{ y el nombre
    + r"(?:\((?P<argumentos>.*?)\))?\s*\}\}"            # (argumentos) y }}
)
# Cada argumento: "entre comillas", 'entre comillas' o suelto, como 1
ARGUMENTO = re.compile(r""""([^"]*)"|'([^']*)'|([^,\s"'][^,]*)""")

# Fórmula matemática; dentro trae la misma fórmula escrita como texto (TeX)
FORMULA = re.compile(
    r"<math\b.*?<annotation[^>]*>(?P<tex>.*?)</annotation>.*?</math>", re.DOTALL
)

# =============================================================================
# QUÉ HACER CON CADA MACRO  (los nombres se comparan en minúsculas)
# =============================================================================

# Enlaces: se queda el texto que mostraría el sitio
LINK_MACROS = {"jsxref", "domxref", "glossary", "cssxref", "httpheader", "httpmethod"}

# Avisos: se reemplazan por una palabra
LABEL_MACROS = {
    "optional_inline": "(optional)",
    "deprecated_inline": "(deprecated)",
    "experimental_inline": "(experimental)",
    "non-standard_inline": "(non-standard)",
    "non-standard_header": "(non-standard)",
    "seecompattable": "(experimental)",
}

# Navegación y contenido que genera el sitio: se quitan
REMOVED_MACROS = {
    "compat", "specifications", "interactiveexample", "embedlivesample",
    "previousnext", "previous", "next", "jsref", "listsubpages",
}

# Secciones que quedan vacías al quitar su macro
GENERATED_SECTIONS = {"## Browser compatibility", "## Specifications"}


# =============================================================================
# MACROS
# =============================================================================

def read_arguments(text: str) -> list[str]:
    """'"Statement", "statements"'  ->  ["Statement", "statements"]"""
    arguments = []
    for double, single, bare in ARGUMENTO.findall(text):
        arguments.append(double or single or bare.strip())
    return arguments


def replace_macro(encontrado: re.Match) -> str:
    """Decide qué texto queda en el lugar de una macro."""
    if encontrado["codigo"]:
        return encontrado["codigo"]

    name = encontrado["nombre"].lower()
    arguments = read_arguments(encontrado["argumentos"] or "")

    if name in LINK_MACROS:
        # El segundo argumento es el texto a mostrar; si no hay, el primero
        if len(arguments) > 1 and arguments[1]:
            return arguments[1]
        return arguments[0]
    if name == "htmlelement":
        return "<" + arguments[0] + ">"
    if name == "rfc":
        return "RFC " + arguments[0]
    if name == "js_property_attributes":
        # Tres números: ¿se puede escribir?, ¿enumerar?, ¿configurar?
        words = []
        for number in arguments:
            words.append("yes" if number == "1" else "no")
        return f"Writable: {words[0]}, Enumerable: {words[1]}, Configurable: {words[2]}"
    if name in LABEL_MACROS:
        return LABEL_MACROS[name]
    if name in REMOVED_MACROS:
        return ""

    # Una macro desconocida detiene todo: mejor avisar que borrar en silencio
    raise ValueError(f"Macro de MDN sin regla: {encontrado.group()}")


def formula_to_text(encontrado: re.Match) -> str:
    """Cambia la fórmula por su versión en texto, entre signos $."""
    return "$" + " ".join(encontrado["tex"].split()) + "$"


def replace_macros_and_formulas(body: str) -> str:
    """Aplica las dos conversiones solo en la prosa."""
    result = []
    for kind, content in split_blocks(body):
        if kind == "prose":
            content = FORMULA.sub(formula_to_text, content)
            content = MACRO.sub(replace_macro, content)
        result.append(content)
    return "".join(result)


def remove_empty_sections(text: str) -> str:
    """Quita "## Specifications" y similares si ya no tienen nada debajo."""
    lines = text.split("\n")
    result = []
    for number, line in enumerate(lines):
        if line.strip() in GENERATED_SECTIONS:
            # Buscamos la siguiente línea que tenga contenido
            following = ""
            for next_line in lines[number + 1:]:
                if next_line.strip():
                    following = next_line
                    break
            # Vacía si no hay nada más o viene otra sección "## "
            if following == "" or following.startswith("## "):
                continue
        result.append(line)
    return tidy_blank_lines("\n".join(result)).strip()


# =============================================================================
# DATOS DE CADA PÁGINA
# =============================================================================

def read_document(file: Path, source: dict, source_dir: Path) -> dict:
    """FUNCIÓN PRINCIPAL: de un archivo .md de MDN saca sus datos y su texto."""
    relative_path = file.relative_to(source_dir)
    header, body = split_front_matter(file.read_text(encoding="utf-8-sig"))

    text = replace_macros_and_formulas(body)  # antes de quitar el HTML
    text = clean_text(text)
    text = remove_empty_sections(text)

    # status avisa si algo está obsoleto o es experimental
    status = header.get("status")
    if status:
        text = "Status: " + ", ".join(status) + "\n\n" + text

    return {
        "technology": source["technology"],
        "version": source["version"],
        "document_type": get_document_type(source, relative_path),
        "title": str(header["title"]),
        "source_url": source["base_url"] + header["slug"],
        "source_path": relative_path.as_posix(),
        "text": text,
    }
