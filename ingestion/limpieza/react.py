"""Limpieza propia de React.

Qué hace con una página:

    ANTES                                  DESPUÉS
    ## Reference {/*reference*/}           ## Reference {#reference}
    <Pitfall>                              Pitfall:
    No uses Hooks dentro de un if.         No uses Hooks dentro de un if.
    </Pitfall>

Empieza a leer por read_document, al final del archivo.
"""

import re  # re = "regular expressions": buscar y reemplazar patrones de texto
from pathlib import Path

from ingestion.limpieza.comun import (
    CODIGO_EN_FRASE,
    get_document_type,
    split_blocks,
    split_front_matter,
    tidy_blank_lines,
)


# =============================================================================
# 1. ANCLAS:  ## Reference {/*reference*/}   ->   ## Reference {#reference}
# =============================================================================
# El ancla sirve para citar la sección exacta: .../useState#reference

def convert_anchor_line(line: str) -> str:
    """Convierte el ancla de UNA línea; si no es un título con ancla, no la toca."""
    text = line.rstrip(" \t")

    # ¿Es un título?  de 1 a 6 "#" seguidos de un espacio
    without_indent = text.lstrip(" \t")
    hashes = len(without_indent) - len(without_indent.lstrip("#"))
    if hashes < 1 or hashes > 6 or without_indent[hashes:hashes + 1] != " ":
        return line

    # ¿Termina con un ancla {/*nombre*/}?
    start = text.rfind("{/*")  # rfind busca la última aparición; -1 si no está
    if start == -1 or not text.endswith("*/}"):
        return line

    name = text[start + 3:-3].strip()  # lo que hay entre {/* y */}
    if name == "" or " " in name or "*" in name:
        return line

    title = text[:start].rstrip(" \t")  # lo que hay antes del ancla
    return title + " {#" + name + "}"


def convert_anchors(prose: str) -> str:
    """Aplica convert_anchor_line a cada línea."""
    new_lines = []
    for line in prose.split("\n"):
        new_lines.append(convert_anchor_line(line))
    return "\n".join(new_lines)


# =============================================================================
# 2. ETIQUETAS:  <Note>  </Note>  <Diagram alt="..." />
# =============================================================================
# Esta es la única parte que de verdad necesita expresiones regulares, porque
# una etiqueta puede tener formas muy distintas. No hace falta que memorices los
# símbolos: basta con saber QUÉ reconoce cada pieza.

# Comentarios:  {/* nota interna */}
COMENTARIO = r"(?P<comentario>\{/\*.*?\*/\})"

# "<", y quizá "/" si es una etiqueta de cierre
APERTURA = r"<(?P<cierre>/?)"
# El nombre empieza con mayúscula (componentes de React) o es "img"
NOMBRE = r"(?P<nombre>[A-Z][A-Za-z0-9.]*|img)(?![A-Za-z0-9-])"

# Dentro de la etiqueta puede haber cuatro tipos de cosas:
ENTRE_COMILLAS_DOBLES = r'"[^"]*"'                    # "texto"
ENTRE_COMILLAS_SIMPLES = r"'[^']*'"                   # 'texto'
ENTRE_LLAVES = r"\{(?:[^{}]|\{[^{}]*\})*\}"           # {2} o {{margin: 0}}
TEXTO_SUELTO = r"""[^<>"'{}]"""                       # cualquier otra cosa

# "|" significa "o". El * del final: cualquier cantidad de esas cosas.
ATRIBUTOS = (
    "(?P<atributos>(?:"
    + ENTRE_COMILLAS_DOBLES + "|"
    + ENTRE_COMILLAS_SIMPLES + "|"
    + ENTRE_LLAVES + "|"
    + TEXTO_SUELTO
    + ")*)"
)
ETIQUETA = APERTURA + NOMBRE + ATRIBUTOS + ">"

# Un solo patrón que busca las tres cosas a la vez. Así, una etiqueta escrita
# como código (`<div>`) se reconoce primero como código y no se borra.
# re.DOTALL: una etiqueta puede ocupar varias líneas.
PATRON_MARCADO = re.compile(CODIGO_EN_FRASE + "|" + COMENTARIO + "|" + ETIQUETA, re.DOTALL)

# Atributos cuyo texto vale la pena conservar:  alt="A tree graph"
PATRON_DESCRIPCION = re.compile(
    r"\b(?P<atributo>alt|caption|titleText)="
    r"""(?:"(?P<doble>[^"]*)"|'(?P<simple>[^']*)')"""
)

# Etiquetas que se cambian por una palabra, porque avisan de algo importante.
# Las demás se borran, pero el texto que envuelven se queda.
PALABRAS_DE_AVISO = {
    "Note": "Note:",
    "Pitfall": "Pitfall:",
    "DeepDive": "Deep dive:",
    "Deprecated": "Deprecated:",
    "ExperimentalBadge": "(Experimental)",
    "CanaryBadge": "(Canary)",
}


def texto_de_etiqueta(nombre: str, atributos: str) -> str:
    """Decide qué texto queda en el lugar de una etiqueta."""
    partes = []

    # Primero, la palabra de aviso, si esta etiqueta tiene una
    if nombre in PALABRAS_DE_AVISO:
        partes.append(PALABRAS_DE_AVISO[nombre])

    # Después, las descripciones escritas dentro de la etiqueta
    for encontrado in PATRON_DESCRIPCION.finditer(atributos):
        valor = encontrado["doble"] or encontrado["simple"] or ""
        if encontrado["atributo"] == "alt":
            partes.append("Image: " + valor)
        else:
            partes.append(valor)

    # Une las partes con espacios. Si no hay ninguna, devuelve texto vacío.
    return " ".join(partes)


def reemplazar(encontrado: re.Match) -> str:
    """Se llama una vez por cada cosa que encuentra PATRON_MARCADO.

    Lo que devuelve esta función es lo que queda escrito en su lugar.
    """
    if encontrado["codigo"]:
        return encontrado["codigo"]   # el código se deja igual
    if encontrado["comentario"]:
        return ""                     # los comentarios se borran
    if encontrado["cierre"]:
        return ""                     # </Note> se borra
    return texto_de_etiqueta(encontrado["nombre"], encontrado["atributos"])


def remove_tags(prose: str) -> str:
    """Quita etiquetas y comentarios de un trozo de prosa."""
    # sub() acepta una función: la usa para decidir cada reemplazo
    texto = PATRON_MARCADO.sub(reemplazar, prose)
    return tidy_blank_lines(texto)  # al borrar etiquetas quedan huecos


def clean_text(body: str) -> str:
    """Limpia la prosa y deja el código intacto."""
    trozos_limpios = []
    for tipo, contenido in split_blocks(body):
        if tipo == "prose":
            # Primero las anclas: remove_tags borraría los {/* */}
            contenido = convert_anchors(contenido)
            contenido = remove_tags(contenido)
        trozos_limpios.append(contenido)

    # Vuelve a pegar todos los trozos y quita espacios al inicio y al final
    return "".join(trozos_limpios).strip()


# =============================================================================
# 3. DATOS DE CADA PÁGINA
# =============================================================================

def get_title(header: dict, file: Path) -> str:
    """Busca el título de la página."""
    # Lo normal:  title: useState
    if header.get("title"):
        return str(header["title"])

    # Cuatro páginas usan  link: "<link>"  : tomamos el primer valor que haya
    for valor in header.values():
        if valor:
            return str(valor)
        break

    # Sin encabezado: el nombre del archivo sin ".md"
    return file.stem


def react_url(base_url: str, relative_path: Path) -> str:
    """src/content/reference/react/useState.md -> .../reference/react/useState"""
    pagina = relative_path.relative_to("src/content")  # quita "src/content"
    pagina = pagina.with_suffix("")                    # quita ".md"

    if pagina.name == "index":                         # learn/index -> learn
        pagina = pagina.parent

    return base_url + pagina.as_posix()                # as_posix() usa "/"


def read_document(file: Path, source: dict, source_dir: Path) -> dict:
    """FUNCIÓN PRINCIPAL: de un archivo .md saca sus datos y su texto limpio.

    file       -> el archivo a leer
    source     -> la configuración de React que está en fuentes.yaml
    source_dir -> la carpeta data/docs/react
    """
    relative_path = file.relative_to(source_dir)   # ruta dentro de data/docs/react

    # utf-8-sig lee UTF-8 y descarta una marca invisible que a veces va al inicio
    texto_original = file.read_text(encoding="utf-8-sig")

    # La función devuelve dos cosas y las guardamos en dos variables
    header, body = split_front_matter(texto_original)

    return {
        "technology": source["technology"],
        "version": source["version"],
        "document_type": get_document_type(source, relative_path),
        "title": get_title(header, file),
        "source_url": react_url(source["base_url"], relative_path),
        "source_path": relative_path.as_posix(),
        "text": clean_text(body),
    }
