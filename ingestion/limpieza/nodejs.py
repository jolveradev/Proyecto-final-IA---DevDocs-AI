"""Limpieza propia de Node.js.

Sus páginas no tienen encabezado YAML al inicio. En cambio traen:
  - comentarios con la versión en que apareció cada función:
        <!-- YAML
        added: v15.7.0
        -->                          ->   - Added in: v15.7.0
  - al final, una lista de enlaces:
        [Buffer]: buffer.md          ->   se quita; en la frase queda "Buffer"

Empieza a leer por read_document, al final del archivo.
"""

import re  # expresiones regulares: buscar patrones de texto
from pathlib import Path

import yaml

from ingestion.limpieza.comun import CODIGO_EN_FRASE, get_document_type, split_blocks
from ingestion.limpieza.html_comun import clean_text

# =============================================================================
# PATRONES
# =============================================================================

# El comentario <!-- YAML ... -->; los paréntesis guardan lo de en medio
COMENTARIO_DE_VERSION = re.compile(r"<!--[ \t]*YAML[ \t]*\n(.*?)-->", re.DOTALL)

# El nombre de un enlace puede llevar código (`Buffer`) o texto sin corchetes
PARTE_DE_NOMBRE = r"(?:`[^`\n]*`|[^\[\]\n])"

# Definición, una línea completa:   [nombre]: destino
DEFINICION = re.compile(
    r"^[ \t]{0,3}\[((?:`[^`\n]*`|[^\]\n])+)\]:[ \t]*\S+.*\n?",
    re.MULTILINE,  # ^ significa "inicio de cualquier línea"
)

# Uso dentro de una frase:   [texto]   o   [texto][nombre]
TEXTO_ENTRE_CORCHETES = r"\[(?P<texto>" + PARTE_DE_NOMBRE + r"+)\]"
NOMBRE_OPCIONAL = r"(?:\[(?P<nombre>" + PARTE_DE_NOMBRE + r"*)\])?"
NO_SEGUIDO_DE = r"(?![(:\[])"  # así no se toca [texto](destino)

USO_DE_ENLACE = re.compile(
    CODIGO_EN_FRASE + "|" + TEXTO_ENTRE_CORCHETES + NOMBRE_OPCIONAL + NO_SEGUIDO_DE
)


# =============================================================================
# VERSIONES
# =============================================================================

def as_list(value: object) -> str:
    """added puede ser "v1.0.0" o una lista; devuelve siempre un texto."""
    if not isinstance(value, list):
        return str(value)
    texts = []
    for item in value:
        texts.append(str(item))
    return ", ".join(texts)


def version_to_text(encontrado: re.Match) -> str:
    """Convierte el comentario YAML en frases legibles."""
    data = yaml.safe_load(encontrado.group(1))  # group(1) = lo de en medio
    if not isinstance(data, dict):
        return ""

    lines = []
    # (clave en el YAML, palabras que se escriben)
    labels = [
        ("added", "Added in"),
        ("deprecated", "Deprecated in"),
        ("removed", "Removed in"),
        ("napiVersion", "Node-API version"),
    ]
    for key, label in labels:
        if key in data:
            lines.append("- " + label + ": " + as_list(data[key]))

    for change in data.get("changes") or []:  # "or []": si no hay, lista vacía
        version = as_list(change.get("version", "?"))
        description = " ".join(str(change.get("description", "")).split())
        lines.append("- Changed in " + version + ": " + description)

    return "\n".join(lines)


def convert_versions(text: str) -> str:
    """Aplica version_to_text solo en la prosa."""
    result = []
    for kind, content in split_blocks(text):
        if kind == "prose":
            content = COMENTARIO_DE_VERSION.sub(version_to_text, content)
        result.append(content)
    return "".join(result)


# =============================================================================
# ENLACES
# =============================================================================

def normalize(name: str) -> str:
    """Los nombres de enlace no distinguen mayúsculas ni espacios repetidos."""
    return " ".join(name.split()).lower()


def remove_link_definitions(text: str) -> str:
    """Quita la lista de enlaces y deja en cada frase solo el texto del enlace."""
    blocks = split_blocks(text)

    # 1. Anotar qué enlaces están definidos. set() = conjunto sin repetidos
    defined = set()
    for kind, content in blocks:
        if kind == "prose":
            for name in DEFINICION.findall(content):
                defined.add(normalize(name))

    # 2. Función que decide qué hacer con cada [texto] encontrado
    def replace(encontrado: re.Match) -> str:
        if encontrado["codigo"]:
            return encontrado["codigo"]
        name = encontrado["nombre"] or encontrado["texto"]
        # Solo se cambia si ese enlace existe; así no se rompe un texto como [0]
        if normalize(name) in defined:
            return encontrado["texto"]
        return encontrado.group()

    # 3. Borrar las definiciones y simplificar los usos
    result = []
    for kind, content in blocks:
        if kind == "prose":
            content = DEFINICION.sub("", content)
            content = USO_DE_ENLACE.sub(replace, content)
        result.append(content)
    return "".join(result).strip()


# =============================================================================
# DATOS DE CADA PÁGINA
# =============================================================================

def find_title(text: str, file: Path) -> str:
    """El título es la primera línea de prosa que empieza con "# "."""
    for kind, content in split_blocks(text):
        if kind != "prose":
            continue  # dentro del código, "#" es un comentario, no un título
        for line in content.split("\n"):
            if line.startswith("# "):
                return line[2:].strip()
    return file.stem


def read_document(file: Path, source: dict, source_dir: Path) -> dict:
    """FUNCIÓN PRINCIPAL: de un archivo .md de Node saca sus datos y su texto."""
    relative_path = file.relative_to(source_dir)
    body = file.read_text(encoding="utf-8-sig").replace("\r\n", "\n")

    # El orden importa: clean_text borra los comentarios, así que las
    # versiones se convierten antes
    text = convert_versions(body)
    text = clean_text(text)
    text = remove_link_definitions(text)

    return {
        "technology": source["technology"],
        "version": source["version"],
        "document_type": get_document_type(source, relative_path),
        "title": find_title(text, file),
        "source_url": source["base_url"] + file.stem + ".html",
        "source_path": relative_path.as_posix(),
        "text": text,
    }
