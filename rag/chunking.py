"""Chunking: parte cada documento en fragmentos (chunks) para los embeddings.

¿POR QUÉ? Un embedding resume el significado de un texto en una lista de
números. Si el texto es una página entera, mezcla muchos temas; si es una sola
frase, le falta contexto. Un chunk debe tratar UNA idea y caber en el modelo
(gemini-embedding-001 admite hasta 2048 tokens, unos 6000 caracteres de prosa).

CÓMO FUNCIONA, de lo grande a lo pequeño:

    documento
      └─ 1. secciones   se corta por títulos (#, ##, ###)
           └─ 2. piezas       cada sección se divide en párrafos y bloques de código
                └─ 3. chunks       se juntan piezas hasta llegar al tamaño objetivo

REGLAS QUE SE RESPETAN:
    - Un bloque de código nunca se parte por la mitad (salvo que sea enorme; en
      ese caso cada parte lleva su propia cerca ``` de apertura y de cierre).
    - Si una sección necesita varios chunks, cada uno repite el final del
      anterior (solapamiento) para no perder el hilo entre ellos.
    - Cada chunk guarda la ruta de títulos donde está ("Instalar > Linux").

Los tamaños se miden en CARACTERES, no en palabras, porque el código tiene
"palabras" muy largas y el límite del modelo se mide en tokens.

Empieza a leer por chunk_document, que está después de las funciones de apoyo.
"""

# Tamaños por defecto, en caracteres (ajustables desde ingestion/fragmentar.py)
TARGET_SIZE = 1800    # tamaño al que se intenta llegar (unas 300 palabras)
MAX_SIZE = 2500       # ningún chunk lo supera
OVERLAP = 300         # lo que se repite del chunk anterior (unas 50 palabras)
MIN_SECTION = 900     # una sección más corta se une a la vecina


# =============================================================================
# 1. Reconocer bloques de código y títulos
# =============================================================================
# En Markdown un bloque de código empieza y termina con una "cerca": tres o más
# ` (o ~) seguidos. Hay que reconocerlos porque dentro del código aparecen líneas
# como "# comentario" que NO son títulos, y porque no queremos partirlo.

def find_fence(line: str) -> str:
    """Si la línea abre o cierra un bloque de código, devuelve su cerca.

    Ejemplos:
        "```python"      ->  "```"
        "   ~~~"         ->  "~~~"    (con sangría: está dentro de una lista)
        "```x``` y más"  ->  ""       (código dentro de una frase, no un bloque)
        "texto normal"   ->  ""
    """
    text = line.strip()
    for symbol in ("`", "~"):
        # lstrip(symbol) quita ese símbolo del inicio; la diferencia de largos
        # dice cuántos había
        count = len(text) - len(text.lstrip(symbol))
        if count >= 3:
            rest = text[count:]            # lo que va después de la cerca
            if symbol == "`" and "`" in rest:
                return ""                  # ```x``` en una línea: es código en la frase
            return symbol * count          # "`" * 3 es "```"
    return ""


def closes_fence(line: str, opening: str) -> bool:
    """¿Esta línea cierra el bloque que abrió la cerca `opening`?

    Cierra si solo tiene ese mismo símbolo, igual de largo o más.
    """
    text = line.strip()
    return text.startswith(opening) and text.strip(opening[0]) == ""


def read_heading(line: str) -> tuple[int, str]:
    """Si la línea es un título devuelve (nivel, texto); si no, (0, "").

    Ejemplos:
        "## Instalar"   ->  (2, "Instalar")
        "#!/bin/bash"   ->  (0, "")      (no hay espacio tras la #)
        "texto"         ->  (0, "")
    """
    level = len(line) - len(line.lstrip("#"))  # cuántas # hay al inicio
    if 1 <= level <= 6 and line[level:level + 1] == " ":
        title = line[level + 1:].strip()
        # Algunos títulos terminan con un ancla: "Estado {#estado}". Se quita.
        if title.endswith("}") and "{#" in title:
            title = title[:title.rfind("{#")].strip()
        return level, title
    return 0, ""


# =============================================================================
# 2. Dividir el documento en secciones
# =============================================================================

def add_section(sections: list, path: str, lines: list) -> None:
    """Guarda una sección (ruta, texto) si tiene contenido."""
    body = "\n".join(lines).strip()
    if body:
        sections.append((path, body))


def split_sections(text: str, document_title: str) -> list[tuple[str, str]]:
    """Corta el texto en secciones. Devuelve [(ruta de títulos, texto), ...].

    Recorre el texto línea por línea. Para saber si un "#" es un título o un
    comentario dentro de código, recuerda si está dentro de un bloque de código.
    """
    sections = []
    titles = []                # títulos "abiertos": [(nivel, texto), ...]
    path = document_title      # el texto anterior al primer título usa el del documento
    lines = []                 # líneas de la sección que se está armando
    fence = ""                 # cerca del bloque de código abierto; "" = fuera de código

    for line in text.split("\n"):
        # DENTRO de un bloque de código: se copia sin interpretar
        if fence:
            lines.append(line)
            if closes_fence(line, fence):
                fence = ""
            continue

        marker = find_fence(line)
        if marker:                         # empieza un bloque de código
            fence = marker
            lines.append(line)
            continue

        level, title = read_heading(line)
        if level == 0:                     # una línea normal
            lines.append(line)
            continue

        # Es un título: termina la sección anterior y empieza otra
        add_section(sections, path, lines)
        lines = [line]                     # el título abre la sección nueva
        # Los títulos de igual o mayor nivel dejan de estar "abiertos":
        # al llegar a "## B", el "## A" anterior ya no es su padre
        while titles and titles[-1][0] >= level:
            titles.pop()                   # pop quita el último elemento
        titles.append((level, title))
        path = " > ".join(name for _, name in titles)

    add_section(sections, path, lines)
    return sections


def merge_short_sections(sections: list, minimum: int) -> list[tuple[str, str]]:
    """Une las secciones muy cortas con su vecina.

    Una sección de una línea ("## Resumen" y poco más) daría un chunk casi
    vacío, sin contexto suficiente para buscarlo. Se une con la que sigue; si es
    la última, con la anterior.
    """
    merged = []
    waiting_path = ""    # ruta de la sección corta que espera
    waiting_text = ""    # su texto

    for path, text in sections:
        if waiting_text:                   # lo que esperaba va al inicio de esta
            text = waiting_text + "\n\n" + text
            waiting_text = ""
        if len(text) < minimum:
            waiting_path, waiting_text = path, text
        else:
            merged.append((path, text))

    if waiting_text:                       # quedó una corta al final
        if merged:
            last_path, last_text = merged[-1]    # [-1] es el último elemento
            merged[-1] = (last_path, last_text + "\n\n" + waiting_text)
        else:                              # el documento entero es corto
            merged.append((waiting_path, waiting_text))
    return merged


# =============================================================================
# 3. Dividir cada sección en piezas
# =============================================================================
# Una "pieza" es un párrafo (texto separado por líneas vacías) o un bloque de
# código completo. Son las unidades que no queremos partir.

def split_pieces(text: str) -> list[tuple[str, str]]:
    """Devuelve [("prose" | "code", texto), ...]."""
    pieces = []
    lines = []       # líneas de la pieza que se está armando
    fence = ""       # cerca abierta; "" = estamos en prosa

    for line in text.split("\n"):
        if fence:                          # dentro de código
            lines.append(line)
            if closes_fence(line, fence):
                pieces.append(("code", "\n".join(lines)))
                lines = []
                fence = ""
            continue

        marker = find_fence(line)
        if marker:                         # empieza un bloque de código
            if lines:                      # antes cerramos el párrafo en curso
                pieces.append(("prose", "\n".join(lines)))
            lines = [line]
            fence = marker
        elif line.strip() == "":           # línea vacía: termina el párrafo
            if lines:
                pieces.append(("prose", "\n".join(lines)))
                lines = []
        else:
            lines.append(line)

    if lines:
        if fence:
            # El código nunca se cerró: añadimos la cerca para que quede completo
            indent = lines[0][:len(lines[0]) - len(lines[0].lstrip())]
            lines.append(indent + fence)
            pieces.append(("code", "\n".join(lines)))
        else:
            pieces.append(("prose", "\n".join(lines)))
    return pieces


# =============================================================================
# 4. Piezas demasiado grandes
# =============================================================================
# Casi ninguna pieza supera el máximo, pero pasa: tablas largas, listas de
# cientos de líneas, un bloque de código de 300 líneas.

def cut_by_words(line: str, size: int, overlap: int) -> list[str]:
    """Parte UNA línea larguísima en trozos de hasta `size` caracteres.

    Corta entre palabras (nunca a la mitad de una) y cada trozo repite las
    últimas palabras del anterior, hasta unos `overlap` caracteres.
    """
    # Una "palabra" mayor que size (por ejemplo, un texto en base64) se corta
    # por caracteres: si no, el chunk se pasaría del límite del modelo
    words = []
    for word in line.split(" "):
        while len(word) > size:
            words.append(word[:size])      # word[:size] = los primeros `size` caracteres
            word = word[size:]             # word[size:] = el resto
        words.append(word)

    parts = []
    start = 0                              # primera palabra del trozo actual
    while start < len(words):
        # Avanzamos mientras la siguiente palabra (más un espacio) quepa
        end = start
        used = 0
        while end < len(words) and used + len(words[end]) + 1 <= size:
            used += len(words[end]) + 1
            end += 1
        if end == start:                   # por seguridad: al menos una palabra
            end = start + 1
        parts.append(" ".join(words[start:end]))
        if end >= len(words):
            break

        # El siguiente trozo empieza unas palabras ANTES del final de este
        back = end
        covered = 0
        while back > start + 1 and covered + len(words[back - 1]) + 1 <= overlap:
            back -= 1
            covered += len(words[back]) + 1
        start = back
    return parts


def split_prose(text: str, target: int, overlap: int, maximum: int) -> list[str]:
    """Parte un párrafo enorme por líneas (cada línea de una lista queda entera)."""
    parts = []
    current = []     # líneas del trozo que se arma
    size = 0
    for line in text.split("\n"):
        if len(line) > maximum:            # una sola línea gigante: se corta por palabras
            if current:
                parts.append("\n".join(current))
                current, size = [], 0
            parts.extend(cut_by_words(line, target, overlap))
            continue
        if current and size + len(line) + 1 > target:
            parts.append("\n".join(current))
            current, size = [], 0
        current.append(line)
        size += len(line) + 1              # +1 por el salto de línea
    if current:
        parts.append("\n".join(current))
    return parts


def split_code(text: str, maximum: int) -> list[str]:
    """Parte un bloque de código enorme por líneas completas.

    Cada parte lleva su propia cerca de apertura (con el lenguaje) y de cierre,
    así ningún chunk queda con un bloque sin cerrar.
    """
    lines = text.split("\n")
    opening = lines[0]                     # por ejemplo "```python"
    closing = lines[-1]                    # por ejemplo "```"
    budget = maximum - len(opening) - len(closing) - 2   # espacio que queda para código

    # Una línea de código más larga que el espacio disponible se corta por caracteres
    code_lines = []
    for line in lines[1:-1]:               # lines[1:-1] = todo menos la primera y la última
        while len(line) > budget:
            code_lines.append(line[:budget])
            line = line[budget:]
        code_lines.append(line)

    # Partes PAREJAS: primero se calcula cuántas hacen falta y luego se reparte,
    # para no terminar con una parte enorme y otra de dos líneas.
    total = sum(len(line) + 1 for line in code_lines)
    count = -(-total // budget)            # división hacia arriba (-(-7 // 2) es 4)
    limit = min(budget, -(-total // count))

    parts = []
    current = []
    size = 0
    for line in code_lines:
        if current and size + len(line) + 1 > limit:
            parts.append(opening + "\n" + "\n".join(current) + "\n" + closing)
            current, size = [], 0
        current.append(line)
        size += len(line) + 1
    if current:
        parts.append(opening + "\n" + "\n".join(current) + "\n" + closing)
    return parts


def shrink_piece(kind: str, text: str, target: int, overlap: int, maximum: int) -> list[tuple[str, str]]:
    """Devuelve la pieza tal cual si cabe, o varias más pequeñas si no."""
    if len(text) <= maximum:
        return [(kind, text)]
    if kind == "code":
        return [("code", part) for part in split_code(text, maximum)]
    return [("prose", part) for part in split_prose(text, target, overlap, maximum)]


# =============================================================================
# 5. Juntar piezas en chunks
# =============================================================================

def overlap_tail(text: str, overlap: int) -> str:
    """Las últimas palabras de `text`, hasta unos `overlap` caracteres.

    Empieza siempre al inicio de una palabra, nunca a la mitad.
    """
    if len(text) <= overlap:
        return text
    tail = text[-overlap:]                 # text[-300:] = los últimos 300 caracteres
    space = tail.find(" ")                 # primer espacio: ahí empieza una palabra
    if space != -1:
        tail = tail[space + 1:]
    return tail.strip()


def pack_pieces(pieces: list, target: int, overlap: int, maximum: int, min_tail: int) -> list[str]:
    """Agrupa piezas seguidas hasta acercarse a `target` caracteres.

    Cuando una pieza ya no cabe, se cierra el chunk y el siguiente empieza
    repitiendo el final del anterior (solapamiento). Si el anterior terminaba
    en código, no se repite nada: un trozo de código suelto confunde.

    Excepciones, para no dejar chunks diminutos:
        - si lo que falta por colocar es muy poco (menos de `min_tail`) y cabe
          sin pasar de `maximum`, se queda en el chunk actual;
        - si el chunk actual aún es corto, admite la pieza siguiente mientras
          no pase de `maximum`.
    """
    # rest[i] = caracteres que ocupan las piezas desde la i hasta el final
    rest = [0] * (len(pieces) + 1)
    for i in range(len(pieces) - 1, -1, -1):             # de atrás hacia adelante
        rest[i] = rest[i + 1] + len(pieces[i][1]) + 2

    chunks = []
    current = []         # textos de las piezas del chunk que se arma
    size = 0
    last_kind = ""       # tipo de la última pieza añadida

    for i, (kind, text) in enumerate(pieces):            # enumerate da (posición, elemento)
        does_not_fit = size + 2 + len(text) > target     # el +2 es la línea vacía de unión
        small_rest = rest[i] < min_tail and size + rest[i] <= maximum
        # Un chunk todavía corto (por ejemplo, solo un título) no se cierra si la
        # pieza siguiente cabe: un título separado de su contenido no sirve
        small_current = size < min_tail and size + 2 + len(text) <= maximum
        if current and does_not_fit and not small_rest and not small_current:
            chunks.append("\n\n".join(current))
            tail = ""
            if last_kind == "prose":
                tail = overlap_tail(current[-1], overlap)   # current[-1] = última pieza
            current, size = [], 0
            if tail and len(tail) + 2 + len(text) <= maximum:
                current, size = [tail], len(tail)

        if current:
            size += 2
        current.append(text)
        size += len(text)
        last_kind = kind

    if current:
        chunks.append("\n\n".join(current))
    return chunks


# =============================================================================
# FUNCIÓN PRINCIPAL
# =============================================================================

def chunk_document(
    document: dict,
    target: int = TARGET_SIZE,
    maximum: int = MAX_SIZE,
    overlap: int = OVERLAP,
    min_section: int = MIN_SECTION,
) -> list[dict]:
    """Divide UN documento en chunks.

    `document` es un diccionario con technology, version, document_type, title,
    source_url, source_path y text (lo que genera ingestion/limpiar.py; también
    sirve para un archivo subido por el usuario si se arma con esos campos).

    Devuelve una lista de diccionarios con estos campos:
        chunk_id, chunk_index, technology, version, document_type, title,
        section, source_url, source_path, text
    """
    if not 0 <= overlap < target <= maximum:
        raise ValueError("Se requiere 0 <= overlap < target <= maximum")

    text = document["text"].replace("\r\n", "\n").strip()
    if not text:
        return []

    sections = split_sections(text, document["title"])
    sections = merge_short_sections(sections, min_section)

    chunks = []
    for path, body in sections:
        pieces = []
        for kind, piece in split_pieces(body):
            pieces.extend(shrink_piece(kind, piece, target, overlap, maximum))

        for chunk_text in pack_pieces(pieces, target, overlap, maximum, min_section):
            index = len(chunks)            # posición del chunk dentro del documento
            chunks.append({
                # Identificador único y estable: ChromaDB lo pide para cada chunk
                "chunk_id": f"{document['technology']}:{document['source_url']}:{index}",
                "chunk_index": index,
                "technology": document["technology"],
                "version": document["version"],
                "document_type": document["document_type"],
                "title": document["title"],
                "section": path,
                "source_url": document["source_url"],
                "source_path": document["source_path"],
                "text": chunk_text,
            })
    return chunks
