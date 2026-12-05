"""Funciones de limpieza que sirven para todas las fuentes.

Aquí casi todo se hace con métodos normales de texto:
    texto.startswith("a")   ¿empieza con "a"?
    texto.endswith("a")     ¿termina con "a"?
    texto.split("\\n")       lo parte en una lista de líneas
    "\\n".join(lista)        vuelve a unir la lista en un texto
    texto.lstrip(" ")       quita los espacios del principio (rstrip: del final)
    texto[3:]               todo menos los 3 primeros caracteres
"""

import json
import os
from pathlib import Path

import yaml  # convierte texto YAML en diccionarios de Python

# Expresión regular para "código escrito dentro de una frase", como `<div>`.
# La usan varios módulos para NO modificar lo que hay entre esas comillas.
#   (?P<comillas>`+)   una o más comillas invertidas; se recuerdan como "comillas"
#   [^\n]*?            cualquier cosa en la misma línea
#   (?P=comillas)      las mismas comillas, que cierran
CODIGO_EN_FRASE = r"(?P<codigo>(?P<comillas>`+)[^\n]*?(?P=comillas))"


# =============================================================================
# 1. Separar el encabezado
# =============================================================================
# Cada archivo empieza así:
#     ---
#     title: useState
#     ---
#     Aquí empieza el contenido...
# A ese bloque entre rayas se le llama "front matter".

def split_front_matter(text: str) -> tuple[dict, str]:
    """Devuelve dos cosas: (el encabezado como diccionario, el resto del texto)."""
    # Windows termina las líneas con \r\n; lo unificamos a \n
    text = text.replace("\r\n", "\n")
    lines = text.split("\n")

    if lines[0].rstrip(" \t") != "---":   # no empieza con encabezado
        return {}, text

    # Buscamos la línea "---" que lo cierra
    # (puede ser la última línea del archivo, si no tiene texto después)
    for number in range(2, len(lines)):
        if lines[number].rstrip(" \t") == "---":
            header_text = "\n".join(lines[1:number])  # lo de en medio
            body = "\n".join(lines[number + 1:])      # lo que va después

            header = yaml.safe_load(header_text)
            if not isinstance(header, dict):
                header = {}
            return header, body

    return {}, text  # nunca se cerró


# =============================================================================
# 2. Separar código y prosa
# =============================================================================
# En Markdown un bloque de código empieza y termina con una "cerca": tres o más
# comillas invertidas (o tres o más ~). Necesitamos distinguirlos porque dentro
# del código hay cosas como <App /> que NO debemos borrar.

def find_fence(line: str) -> tuple[str, str]:
    """Si la línea es una cerca devuelve (cerca, lo que sigue); si no, ("", "")."""
    # Una cerca puede ir con sangría (en una lista) o tras ">" (en una cita)
    text = line.lstrip(" \t")
    while text.startswith(">"):
        text = text[1:].lstrip(" \t")

    for symbol in ("`", "~"):
        # lstrip(symbol) quita ese símbolo del inicio; la diferencia de largos
        # dice cuántos había
        count = len(text) - len(text.lstrip(symbol))
        if count >= 3:
            return text[:count], text[count:]
    return "", ""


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
        # marker = la cerca encontrada, rest = lo que va detrás
        marker, rest = find_fence(line.rstrip("\r\n"))

        # Una línea con ```algo``` es código dentro de una frase, no una cerca
        is_inline = marker.startswith("`") and "`" in rest

        # CASO A: estoy en prosa y aparece una cerca -> empieza código
        if not opening and marker and not is_inline:
            flush("prose")     # guardo la prosa que llevaba
            opening = marker   # recuerdo con qué cerca se abrió
            lines.append(line)

        # CASO B: estoy en código y aparece la cerca que lo cierra:
        # mismo símbolo, igual de larga o más, y sin texto detrás
        elif opening and marker.startswith(opening) and not rest.strip():
            lines.append(line)
            flush("code")      # guardo el bloque de código completo
            opening = ""       # vuelvo a prosa

        # CASO C: una línea cualquiera -> se añade al bloque actual
        else:
            lines.append(line)

    # Al terminar queda el último bloque. Si el código nunca se cerró,
    # lo tratamos como código para no alterarlo.
    if opening:
        flush("code")
    else:
        flush("prose")
    return blocks


# =============================================================================
# 3. Arreglar los huecos que deja la limpieza
# =============================================================================

def tidy_blank_lines(text: str) -> str:
    """Vacía las líneas que solo tienen espacios y junta varias líneas vacías."""
    lines = []
    for line in text.split("\n"):
        if line.strip(" \t") == "":
            line = ""
        lines.append(line)
    text = "\n".join(lines)

    # Tres saltos seguidos = dos líneas vacías; lo reducimos a una
    while "\n\n\n" in text:
        text = text.replace("\n\n\n", "\n\n")
    return text


# =============================================================================
# 4. Metadatos comunes
# =============================================================================

def get_document_type(source: dict, relative_path: Path) -> str:
    """Busca en qué carpeta del YAML está el archivo y devuelve su tipo."""
    for entry in source["paths"]:
        if relative_path.is_relative_to(entry["path"]):  # ¿está dentro?
            return entry["document_type"]
    raise ValueError(f"{relative_path} no pertenece a ninguna ruta configurada")


# =============================================================================
# 5. Guardar el resultado en formato JSONL
# =============================================================================
# JSONL = un objeto JSON por línea. Cada línea es un documento completo, así que
# la siguiente etapa podrá leerlos de uno en uno.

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
