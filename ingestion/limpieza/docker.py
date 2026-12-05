"""Limpieza propia de Docker.

Su sitio usa "shortcodes", órdenes entre {{< >}} o {{% %}}:

    ANTES                                   DESPUÉS
    {{% include "root-errors.md" %}}        (el texto de ese archivo)
    {{% param "docker_ce_version" %}}       29.10.1
    {{< tab name="Linux" >}}                Tab: Linux
    {{< tabs >}}                            (se quita)

También reemplaza los tokens de ejemplo de Docker Swarm por un marcador, para
que GitHub no los confunda con claves reales.

Empieza a leer por read_document, al final del archivo.
"""

import re  # expresiones regulares: buscar patrones de texto
from functools import cache  # cache: recuerda el resultado y no lo recalcula
from pathlib import Path

import yaml

from ingestion.limpieza.comun import (
    CODIGO_EN_FRASE,
    get_document_type,
    split_blocks,
    split_front_matter,
)
from ingestion.limpieza.html_comun import clean_text

PARAMS_FILE = Path(__file__).resolve().parents[2] / "config" / "docker_params.yaml"

# =============================================================================
# PATRONES
# =============================================================================

# {{% include "archivo.md" %}}
INCLUDE = re.compile(r"""\{\{%\s*include\s+["']([^"']+)["']\s*%\}\}""")
# {{% param "nombre" %}}   (también puede ser {{< param nombre >}})
PARAM = re.compile(r"""\{\{[<%]\s*param\s+["']?([\w.-]+)["']?\s*[>%]\}\}""")
# Bloques ".inline":  {{% nombre.inline %}} contenido {{% /nombre.inline %}}
BLOQUE_INLINE = re.compile(
    r"\{\{%\s*(?P<nombre>\w+\.inline)\s*%\}\}(?P<contenido>.*?)\{\{%\s*/(?P=nombre)\s*%\}\}",
    re.DOTALL,
)
# Repetición de un bloque anterior:  {{% nombre.inline /%}}
REPETIR_INLINE = re.compile(r"\{\{%\s*(\w+\.inline)\s*/%\}\}")
# Cualquier otro shortcode
SHORTCODE = re.compile(
    CODIGO_EN_FRASE
    + r"|\{\{[<%](?!/\*)\s*(?P<cierre>/?)\s*(?P<nombre>[\w.-]+)(?P<argumentos>.*?)/?\s*[>%]\}\}",
    re.DOTALL,
)
# Argumentos:  nombre="valor"  o  nombre=valor
ARGUMENTO = re.compile(r"""([\w-]+)=(?:"([^"]*)"|`([^`]*)`|([^\s"`]+))""")
# Tokens y claves de ejemplo de Docker Swarm
TOKEN_SWARM = re.compile(r"SWM(TKN|KEY)-1-[A-Za-z0-9+/-]+")

# Shortcodes que solo dan forma a la página (o generan contenido que no tenemos)
SIN_TEXTO = {
    "tabs", "grid", "summary-bar", "recipe-list", "interactive-diagram",
    "youtube-embed", "copy-as-prompt", "card", "cards",
}


# =============================================================================
# PASO 1: insertar otros archivos y valores
# =============================================================================

def expand_includes(text: str, includes_dir: Path, depth: int = 0) -> str:
    """Sustituye cada include por el contenido del archivo."""
    if depth > 5:
        raise ValueError("Demasiados include anidados (¿hay un ciclo?)")

    def replace(encontrado: re.Match) -> str:
        file = includes_dir / encontrado.group(1)
        _, body = split_front_matter(file.read_text(encoding="utf-8-sig"))
        # Un include puede contener otros include
        return expand_includes(body.strip(), includes_dir, depth + 1)

    return INCLUDE.sub(replace, text)


def expand_inline_blocks(text: str) -> str:
    """Conserva el texto de los bloques .inline y descarta las plantillas."""
    saved = {}

    def replace(encontrado: re.Match) -> str:
        content = encontrado["contenido"]
        # Las plantillas de programación llevan {{- o {{ $ y no son texto
        if "{{-" in content or "{{ $" in content:
            content = ""
        saved[encontrado["nombre"]] = content
        return content

    text = BLOQUE_INLINE.sub(replace, text)
    return REPETIR_INLINE.sub(lambda found: saved.get(found.group(1), ""), text)


@cache
def site_params() -> dict:
    """Lee config/docker_params.yaml (una sola vez)."""
    return yaml.safe_load(PARAMS_FILE.read_text(encoding="utf-8"))["params"]


def expand_params(text: str, header: dict) -> str:
    """Sustituye {{% param "x" %}} por su valor, también dentro del código."""
    page_params = header.get("params") or {}

    def replace(encontrado: re.Match) -> str:
        name = encontrado.group(1)
        # Primero los valores de la página; si no, los globales del sitio
        for values in (page_params, header, site_params()):
            if name in values:
                return str(values[name]).strip()
        raise ValueError(f"Parámetro de Docker sin valor: {name}")

    # Un valor puede contener a su vez otro param: se repite una vez más
    return PARAM.sub(replace, PARAM.sub(replace, text))


# =============================================================================
# PASO 2: convertir shortcodes
# =============================================================================

def read_arguments(text: str) -> dict:
    """'name="Linux" all=true'  ->  {"name": "Linux", "all": "true"}"""
    arguments = {}
    for name, double, backtick, bare in ARGUMENTO.findall(text):
        arguments[name] = double or backtick or bare
    return arguments


def cards_to_list(cards: list) -> str:
    """Las tarjetas de una cuadrícula están en el encabezado: se listan."""
    lines = []
    for card in cards or []:
        line = "- " + str(card.get("title", ""))
        if card.get("description"):
            line += ": " + str(card["description"]).strip()
        if card.get("link"):
            line += " (" + str(card["link"]) + ")"
        lines.append(line)
    return "\n".join(lines)


def shortcode_to_text(name: str, args: dict, header: dict) -> str:
    """Decide qué texto deja cada shortcode de apertura."""
    if name == "tab":
        return "Tab: " + args.get("name", "")
    if name == "grid":
        return cards_to_list(header.get(args.get("items", "grid")))
    if name == "accordion":
        return args.get("title", "") + ":"
    if name == "release-date":
        return "Release date: " + args.get("date", "")
    if name == "setting-metadata":
        parts = []
        for key, value in args.items():
            parts.append(key + ": " + value)
        return "Setting " + ", ".join(parts)
    if name in ("desktop-install", "desktop-install-v2"):
        return "Docker Desktop version " + args.get("version", "")
    if name == "button":
        return "[" + args.get("text", "") + "](" + args.get("url", "") + ")"
    if name in ("inline-image", "figure"):
        words = []
        if args.get("alt"):
            words.append("Image: " + args["alt"])
        if args.get("caption"):
            words.append(args["caption"])
        return " ".join(words)
    if name == "badge":
        return "(" + args.get("text", "") + ")"
    if name == "experimental":
        return "(Experimental)"
    if name in SIN_TEXTO or name.endswith(".inline"):
        return ""
    # Mejor detenerse que borrar en silencio algo desconocido
    raise ValueError(f"Shortcode de Docker sin regla: {name}")


def convert_shortcodes(text: str, header: dict) -> str:
    """Aplica shortcode_to_text solo en la prosa."""

    def replace(encontrado: re.Match) -> str:
        if encontrado["codigo"]:
            return encontrado["codigo"]
        if encontrado["cierre"]:
            return ""
        args = read_arguments(encontrado["argumentos"])
        return shortcode_to_text(encontrado["nombre"], args, header)

    result = []
    for kind, content in split_blocks(text):
        if kind == "prose":
            content = SHORTCODE.sub(replace, content)
        result.append(content)
    # {{</* x */>}} es la forma de MOSTRAR un shortcode: se quitan los /* */
    return "".join(result).replace("{{</*", "{{<").replace("*/>}}", ">}}")


# =============================================================================
# DATOS DE CADA PÁGINA
# =============================================================================

def docker_url(base_url: str, header: dict, page_path: Path) -> str:
    """manuals/engine/install/_index.md -> https://docs.docker.com/engine/install/"""
    if header.get("url"):  # la página puede fijar su propia dirección
        return base_url + str(header["url"]).lstrip("/")

    page = page_path.with_suffix("")
    if page.name in ("_index", "index"):
        page = page.parent
    parts = list(page.parts)
    if parts and parts[0] == "manuals":
        parts = parts[1:]  # el sitio no incluye "manuals" en la dirección
    if not parts:
        return base_url
    return base_url + "/".join(parts) + "/"


def read_document(file: Path, source: dict, source_dir: Path) -> dict | None:
    """FUNCIÓN PRINCIPAL. Devuelve None si el archivo no es una página."""
    relative_path = file.relative_to(source_dir)
    page_path = relative_path.relative_to("content")
    # Los include no son páginas: se insertan dentro de otras
    if page_path.parts[0] == "includes":
        return None

    header, body = split_front_matter(file.read_text(encoding="utf-8-sig"))
    build = header.get("build") or {}
    if build.get("render") == "never":  # el sitio no publica esta página
        return None

    text = expand_includes(body, source_dir / "content" / "includes")
    text = expand_inline_blocks(text)
    text = expand_params(text, header)
    text = convert_shortcodes(text, header)
    text = clean_text(text)
    text = TOKEN_SWARM.sub(r"SWM\1-EJEMPLO", text)

    if not text:  # páginas que solo tienen encabezado
        return None
    if header.get("description"):
        text = str(header["description"]).strip() + "\n\n" + text

    title = header.get("title") or header.get("linkTitle") or page_path.stem
    return {
        "technology": source["technology"],
        "version": source["version"],
        "document_type": get_document_type(source, relative_path),
        "title": str(title),
        "source_url": docker_url(source["base_url"], header, page_path),
        "source_path": relative_path.as_posix(),
        "text": text,
    }
