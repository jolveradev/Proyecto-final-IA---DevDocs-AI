"""Extrae y limpia la documentación descargada (por ahora, solo React).

CÓMO EJECUTARLO (desde la carpeta del proyecto):
    python -m ingestion.limpiar

¿QUÉ HACE ESTE ARCHIVO?
Toma un archivo .md de React y devuelve un diccionario con:
  - sus datos (tecnología, versión, título, dirección web...)
  - su texto limpio, sin las etiquetas propias del sitio de React

ORDEN EN QUE OCURRE (empieza a leer por read_document, al final del archivo):
  1. Separar el encabezado del resto del texto      -> split_front_matter
  2. Separar el texto en trozos de código y prosa   -> split_blocks
  3. Limpiar SOLO la prosa; el código no se toca    -> convert_anchors, remove_tags

NOCIÓN BÁSICA: EXPRESIONES REGULARES ("regex", módulo re)
Una regex es un patrón para buscar texto. Los símbolos que aparecen aquí:
  ^  inicio          $  final            .  cualquier carácter
  *  cero o más      +  uno o más        ?  opcional
  [abc]  una de esas letras              [^abc]  cualquiera menos esas
  (...)  grupo: guarda lo encontrado     |  "o"
  \\  quita el significado especial al símbolo que sigue
re.compile(patrón) prepara el patrón una vez para usarlo muchas veces.
"""

import json
import os
import re
from pathlib import Path

import yaml  # convierte texto YAML en diccionarios de Python

# Reutilizamos la función que ya lee y valida config/fuentes.yaml
from ingestion.descargar_docs import load_sources


# =============================================================================
# PASO 1: separar el encabezado
# =============================================================================
# Cada archivo empieza así:
#     ---
#     title: useState
#     ---
#     Aquí empieza el contenido...
# A ese bloque entre rayas se le llama "front matter".

# \A = comienzo del archivo; (.*?) = guarda lo que haya entre las dos líneas ---
# re.DOTALL permite que el punto también incluya saltos de línea.
FRONT_MATTER = re.compile(r"\A---[ \t]*\n(.*?)\n---[ \t]*\n", re.DOTALL)


def split_front_matter(text: str) -> tuple[dict, str]:
    """Devuelve dos cosas: (el encabezado como diccionario, el resto del texto)."""
    # Windows termina las líneas con \r\n; lo unificamos a \n
    text = text.replace("\r\n", "\n")

    match = FRONT_MATTER.match(text)  # ¿el texto empieza con un encabezado?
    if not match:
        return {}, text               # no: diccionario vacío y texto completo

    header = yaml.safe_load(match.group(1))  # group(1) = lo que guardó (.*?)
    if not isinstance(header, dict):
        header = {}

    body = text[match.end():]  # todo lo que viene después del encabezado
    return header, body


# =============================================================================
# PASO 2: separar código y prosa
# =============================================================================
# En Markdown un bloque de código empieza y termina con una "cerca": tres o más
# comillas invertidas (o tres o más ~). Necesitamos distinguirlos porque dentro
# del código hay cosas como <App /> que NO debemos borrar.

# [ \t]*          espacios opcionales (cercas dentro de una lista)
# (?:>[ \t]*)*    símbolos ">" opcionales (cercas dentro de una cita)
# (`{3,}|~{3,})   grupo 1: la cerca
# (.*)            grupo 2: lo que va después, por ejemplo "js"
FENCE = re.compile(r"^[ \t]*(?:>[ \t]*)*(`{3,}|~{3,})(.*)$")


def split_blocks(text: str) -> list[tuple[str, str]]:
    """Divide el texto en una lista de parejas (tipo, contenido).

    tipo es "prose" (texto normal) o "code" (bloque de código).
    Si pegas todos los contenidos, obtienes el texto original.

    Funciona como un interruptor: leemos línea por línea y recordamos si
    estamos dentro o fuera de un bloque de código.
    """
    blocks = []    # resultado final
    lines = []     # líneas del bloque que estamos armando ahora
    opening = ""   # cerca que abrió el código; "" significa "estoy en prosa"

    def flush(kind: str) -> None:
        """Cierra el bloque actual, lo guarda con su tipo y empieza uno nuevo."""
        if lines:
            blocks.append((kind, "".join(lines)))  # une las líneas en un texto
            lines.clear()

    # keepends=True conserva el salto de línea al final de cada línea
    for line in text.splitlines(keepends=True):
        match = FENCE.match(line.rstrip("\r\n"))
        # marker = la cerca encontrada, rest = lo que va detrás
        marker, rest = match.groups() if match else ("", "")

        # CASO A: estoy en prosa y aparece una cerca -> empieza código.
        # (Si detrás hay más comillas, es código dentro de una frase, no cerca.)
        if not opening and marker and not (marker[0] == "`" and "`" in rest):
            flush("prose")     # guardo la prosa que llevaba
            opening = marker   # recuerdo con qué cerca se abrió
            lines.append(line)

        # CASO B: estoy en código y aparece la cerca que lo cierra:
        # mismo símbolo, igual de larga o más, y sin texto detrás.
        elif opening and marker.startswith(opening) and not rest.strip():
            lines.append(line)
            flush("code")      # guardo el bloque de código completo
            opening = ""       # vuelvo a prosa

        # CASO C: una línea cualquiera -> se añade al bloque actual
        else:
            lines.append(line)

    # Al terminar queda el último bloque. Si el código nunca se cerró,
    # lo tratamos como código para no alterarlo.
    flush("code" if opening else "prose")
    return blocks


# =============================================================================
# PASO 3a: convertir las anclas
# =============================================================================
# Antes:    ## Reference {/*reference*/}
# Después:  ## Reference {#reference}
# El ancla sirve para citar la sección exacta: .../useState#reference

HEADING_ANCHOR = re.compile(
    r"^([ \t]*#{1,6}[ \t].*?)"             # grupo 1: los # y el título
    r"[ \t]*\{/\*[ \t]*([^*\s]+)[ \t]*\*/\}"  # grupo 2: nombre del ancla
    r"[ \t]*$",                            # final de la línea
    re.MULTILINE,                          # ^ y $ valen para cada línea
)


def convert_anchors(prose: str) -> str:
    """Cambia el formato de las anclas de los encabezados."""
    # \1 y \2 son lo que guardaron los grupos 1 y 2
    return HEADING_ANCHOR.sub(r"\1 {#\2}", prose)


# =============================================================================
# PASO 3b: quitar etiquetas
# =============================================================================
# Antes:    <Pitfall>
#           No llames Hooks dentro de un if.
#           </Pitfall>
# Después:  Pitfall:
#           No llames Hooks dentro de un if.

# Etiquetas que se reemplazan por una palabra, porque avisan de algo importante.
# Las demás se borran, pero el texto que envuelven se queda.
LABELS = {
    "Note": "Note:",
    "Pitfall": "Pitfall:",
    "DeepDive": "Deep dive:",
    "Deprecated": "Deprecated:",
    "ExperimentalBadge": "(Experimental)",
    "CanaryBadge": "(Canary)",
}

# Un solo patrón que busca tres cosas. Python avanza de izquierda a derecha y
# se queda con la primera que encuentre:
#   code    -> código dentro de una frase, como `<div>`  (se deja igual)
#   comment -> comentario {/* ... */}                    (se borra)
#   tag     -> etiqueta <Nombre ...> o </Nombre>
# (?P<nombre>...) es un grupo con nombre, más fácil de leer que un número.
MARKUP = re.compile(
    r"(?P<code>(?P<ticks>`+)[^\n]*?(?P=ticks))"
    r"|(?P<comment>\{/\*.*?\*/\})"
    r"|(?P<tag><(?P<closing>/?)"
    # Nombre: empieza con mayúscula (componentes de React) o es "img"
    r"(?P<name>[A-Z][A-Za-z0-9.]*|img)(?![A-Za-z0-9-])"
    # Atributos: texto entre comillas, entre llaves {...} o suelto
    r"""(?P<attrs>(?:"[^"]*"|'[^']*'|\{(?:[^{}]|\{[^{}]*\})*\}|[^<>"'{}])*)>)""",
    re.DOTALL,  # una etiqueta puede ocupar varias líneas
)

# Atributos cuyo texto vale la pena conservar: descripciones de imágenes y
# títulos de secciones de ejemplos. Ejemplo:  alt="A tree graph"
ATTRIBUTE = re.compile(r"""\b(alt|caption|titleText)=(?:"([^"]*)"|'([^']*)')""")


def replace_markup(match: re.Match) -> str:
    """Decide con qué se sustituye cada cosa que encontró MARKUP."""
    if match["code"]:
        return match["code"]   # el código se devuelve tal cual
    if match["comment"]:
        return ""              # los comentarios desaparecen
    if match["closing"]:
        return ""              # las etiquetas de cierre </...> desaparecen

    name = match["name"]
    parts = []
    if name in LABELS:
        parts.append(LABELS[name])

    # Rescata las descripciones escritas dentro de la etiqueta
    for attribute, double_quoted, single_quoted in ATTRIBUTE.findall(match["attrs"]):
        value = double_quoted or single_quoted
        prefix = "Image: " if attribute == "alt" else ""
        parts.append(prefix + value)

    return " ".join(parts)  # si no había nada que conservar, queda vacío


def remove_tags(prose: str) -> str:
    """Quita etiquetas y comentarios de un trozo de prosa."""
    # sub() llama a replace_markup una vez por cada coincidencia
    text = MARKUP.sub(replace_markup, prose)
    # Limpieza de huecos que dejan las etiquetas borradas:
    text = re.sub(r"^[ \t]+$", "", text, flags=re.MULTILINE)  # líneas solo con espacios
    return re.sub(r"\n{3,}", "\n\n", text)                    # varias líneas vacías -> una


def clean_text(body: str) -> str:
    """Une los pasos 2 y 3: limpia la prosa y deja el código intacto."""
    result = []
    for kind, content in split_blocks(body):
        if kind == "prose":
            content = convert_anchors(content)  # primero las anclas, porque
            content = remove_tags(content)      # esto borraría los {/* */}
        result.append(content)
    return "".join(result).strip()


# =============================================================================
# Metadatos: los datos que describen cada documento
# =============================================================================

def get_title(header: dict, file: Path) -> str:
    """Usa 'title'; si falta, el primer valor del encabezado o el nombre del archivo."""
    # Algunas páginas de React usan  link: "<link>"  en lugar de  title:
    # next(iter(...), None) toma el primer valor, o None si no hay ninguno
    title = header.get("title") or next(iter(header.values()), None)
    return str(title or file.stem)  # file.stem = nombre sin ".md"


def react_url(base_url: str, relative_path: Path) -> str:
    """src/content/reference/react/useState.md -> .../reference/react/useState"""
    # Quita el inicio "src/content" y la extensión ".md"
    page = relative_path.relative_to("src/content").with_suffix("")
    if page.name == "index":  # una carpeta se publica sin "index"
        page = page.parent
    return base_url + page.as_posix()  # as_posix() usa "/" también en Windows


def get_document_type(source: dict, relative_path: Path) -> str:
    """Busca en qué carpeta del YAML está el archivo y devuelve su tipo."""
    for entry in source["paths"]:
        if relative_path.is_relative_to(entry["path"]):  # ¿está dentro?
            return entry["document_type"]
    raise ValueError(f"{relative_path} no pertenece a ninguna ruta configurada")


def read_document(file: Path, source: dict, source_dir: Path) -> dict:
    """FUNCIÓN PRINCIPAL: de un archivo .md saca sus datos y su texto limpio.

    file       -> el archivo a leer
    source     -> la configuración de React que está en fuentes.yaml
    source_dir -> la carpeta data/docs/react
    """
    relative_path = file.relative_to(source_dir)  # ruta dentro de data/docs/react
    # utf-8-sig lee UTF-8 y descarta una marca invisible que a veces va al inicio
    header, body = split_front_matter(file.read_text(encoding="utf-8-sig"))
    return {
        "technology": source["technology"],
        "version": source["version"],
        "document_type": get_document_type(source, relative_path),
        "title": get_title(header, file),
        "source_url": react_url(source["base_url"], relative_path),
        "source_path": relative_path.as_posix(),
        "text": clean_text(body),
    }


# =============================================================================
# PASO 5: generar el archivo JSONL
# =============================================================================
# JSONL = un objeto JSON por línea. Cada línea es un documento completo, así que
# la siguiente etapa podrá leerlos de uno en uno.

PROJECT_ROOT = Path(__file__).resolve().parent.parent  # carpeta del proyecto
SOURCE_DIR = PROJECT_ROOT / "data" / "docs" / "react"  # lo descargado
OUTPUT_FILE = PROJECT_ROOT / "data" / "processed" / "react.jsonl"  # el resultado


def write_jsonl(documents: list[dict], output: Path) -> None:
    """Guarda los documentos, uno por línea."""
    output.parent.mkdir(parents=True, exist_ok=True)  # crea data/processed/
    # Se escribe en un archivo provisional y al final se renombra. Así, si algo
    # falla a la mitad, no queda un resultado incompleto.
    temporary = output.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8", newline="\n") as file:
        for document in documents:
            # ensure_ascii=False guarda los acentos y símbolos tal cual
            file.write(json.dumps(document, ensure_ascii=False) + "\n")
    os.replace(temporary, output)  # sustituye el archivo anterior


def main() -> None:
    """Limpia toda la documentación de React y genera react.jsonl."""
    sources = load_sources(PROJECT_ROOT / "config" / "fuentes.yaml")
    react = next(s for s in sources if s["technology"] == "react")

    files = sorted(  # ordenados: el resultado es igual en cada ejecución
        file for file in SOURCE_DIR.rglob("*")  # rglob busca en subcarpetas
        if file.suffix in react["extensions"]
    )
    if not files:
        raise SystemExit(f"No hay documentos en {SOURCE_DIR}. Descárgalos primero.")

    documents = [read_document(file, react, SOURCE_DIR) for file in files]
    write_jsonl(documents, OUTPUT_FILE)
    print(f"{len(documents)} documentos guardados en {OUTPUT_FILE}")


# Esto se ejecuta solo al correr el archivo, no al importar sus funciones
if __name__ == "__main__":
    main()
