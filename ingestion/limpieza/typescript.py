"""Limpieza propia de TypeScript.

El HTML se limpia en html_comun. Aquí quedan las instrucciones que los ejemplos
llevan para el sitio web (bloques "twoslash") y los datos de cada página.

    ANTES                          DESPUÉS
    // @strict: false              (se quita)
    //    ^?                       (se quita)
    // ---cut---                   (se quita)
    // @errors: 2322               // Expected error: TS2322
    // @filename: a.ts             (se conserva)
    // @ts-ignore                  (se conserva: es TypeScript real)

Empieza a leer por read_document, al final del archivo.
"""

from pathlib import Path

from ingestion.limpieza.comun import get_document_type, split_blocks, split_front_matter
from ingestion.limpieza.html_comun import clean_text

# Opciones del compilador que usa el sitio. Es una lista cerrada: así no se
# borran por error @filename ni @ts-ignore, que sí importan.
COMPILER_OPTIONS = {
    "strict", "noErrors", "experimentalDecorators", "showEmit",
    "strictPropertyInitialization", "module", "checkJs", "target",
    "noImplicitAny", "noUncheckedIndexedAccess", "types",
    "emitDecoratorMetadata", "noUnusedLocals", "esModuleInterop", "noLib",
    "moduleResolution", "rootDir", "outDir", "strictNullChecks",
    "noImplicitThis", "useUnknownInCatchVariables", "noImplicitOverride",
    "exactOptionalPropertyTypes",
}


def split_comment(line: str) -> tuple[str, str]:
    """Separa "   // algo" en (sangría, "algo"). Si no es comentario: ("", "")."""
    # La sangría puede incluir ">" cuando el bloque está dentro de una cita
    code = line.lstrip(" \t>")
    if not code.startswith("//"):
        return "", ""
    indent = line[:len(line) - len(code)]
    return indent, code[2:].strip(" \t")


def is_site_instruction(comment: str) -> bool:
    """¿Este comentario solo sirve para el sitio web y se puede quitar?"""
    # Flechas que señalan algo:  ^?   ^|   ^^^^
    if comment in ("^?", "^|"):
        return True
    if comment != "" and comment.strip("^") == "":   # solo tiene "^"
        return True

    # Marcas para ocultar partes:  ---cut---
    if comment.startswith("---cut") and comment.endswith("---") and " " not in comment:
        return True

    # Opciones del compilador:  @strict: false
    if comment.startswith("@"):
        words = comment[1:].replace(":", " ").split()
        if words and words[0] in COMPILER_OPTIONS:
            return True

    return False


def translate_expected_errors(indent: str, comment: str) -> str:
    """"@errors: 2322 2345" -> "// Expected errors: TS2322, TS2345"; si no, ""."""
    if not comment.startswith("@errors:"):
        return ""
    numbers = comment.removeprefix("@errors:").split()
    if not numbers or not all(number.isdigit() for number in numbers):
        return ""

    codes = []
    for number in numbers:
        codes.append("TS" + number)

    if len(codes) == 1:
        label = "Expected error"
    else:
        label = "Expected errors"
    return indent + "// " + label + ": " + ", ".join(codes) + "\n"


def clean_twoslash(block: str) -> str:
    """Quita o traduce las instrucciones de un bloque de código "twoslash"."""
    lines = block.splitlines(keepends=True)
    if "twoslash" not in lines[0]:   # los demás bloques no se tocan
        return block

    result = [lines[0]]              # la cerca de apertura
    for line in lines[1:]:           # el resto de las líneas
        indent, comment = split_comment(line.rstrip("\r\n"))

        if is_site_instruction(comment):
            continue                 # continue = salta a la siguiente línea

        translated = translate_expected_errors(indent, comment)
        if translated:
            line = translated

        # No dejar líneas vacías justo después de la cerca de apertura
        is_blank = line.strip(" >\r\n") == ""
        if len(result) == 1 and is_blank:
            continue

        result.append(line)
    return "".join(result)


def clean_code_blocks(text: str) -> str:
    """Aplica clean_twoslash a cada bloque de código; la prosa no cambia."""
    result = []
    for kind, content in split_blocks(text):
        if kind == "code":
            content = clean_twoslash(content)
        result.append(content)
    return "".join(result)


def read_document(file: Path, source: dict, source_dir: Path) -> dict | None:
    """FUNCIÓN PRINCIPAL: de un archivo .md saca sus datos y su texto limpio.

    Devuelve None si el archivo no es una página publicada.
    """
    relative_path = file.relative_to(source_dir)
    header, body = split_front_matter(file.read_text(encoding="utf-8-sig"))

    # "permalink" es la dirección de la página; sin él no hay nada que citar
    if "permalink" not in header:
        return None

    text = clean_text(body)          # 1. quita el HTML de la prosa
    text = clean_code_blocks(text)   # 2. quita instrucciones en el código

    summary = header.get("oneline")  # resumen que trae el encabezado
    if summary:
        text = str(summary).strip() + "\n\n" + text

    return {
        "technology": source["technology"],
        "version": source["version"],
        "document_type": get_document_type(source, relative_path),
        "title": str(header.get("title") or file.stem),
        "source_url": source["base_url"] + header["permalink"],
        "source_path": relative_path.as_posix(),
        "text": text,
    }
