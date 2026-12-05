"""Limpieza de HTML dentro de Markdown, compartida por TypeScript y Node.js.

Qué hace:
    ANTES                                   DESPUÉS
    <tr><td>a</td><td>b</td></tr>           a | b
    <code>x</code>                          `x`
    <pre>let a;</pre>                       un bloque de código normal
    <!-- nota interna -->                   (se borra)

La función principal es clean_text, al final del archivo.
"""

import html      # html.unescape convierte símbolos como &lt; en <
import re        # re = expresiones regulares: buscar patrones de texto
import textwrap  # textwrap.dedent quita la sangría común de un texto

from ingestion.limpieza.comun import CODIGO_EN_FRASE, split_blocks, tidy_blank_lines


# =============================================================================
# PATRONES
# =============================================================================
# HTML tiene muchas formas de escribirse, así que aquí sí usamos expresiones
# regulares. Lee el comentario de cada una; no necesitas descifrar los símbolos.

# Solo se borran estas etiquetas. Así no se confunden con tipos de TypeScript
# escritos en una frase, como Array<string> o <T>.
HTML_TAGS = (
    "a|b|blockquote|br|caption|code|col|colgroup|dd|details|div|dl|dt|em|h[1-6]|hr|i|img|"
    "kbd|li|ol|p|pre|small|span|strong|sub|summary|sup|table|tbody|td|th|thead|tr|ul|var"
)

# <!-- comentario -->  (el código en una frase se reconoce primero y se respeta)
COMENTARIO = re.compile(CODIGO_EN_FRASE + r"|<!--.*?-->", re.DOTALL)
# Un <!-- suelto, que no se cierra en el mismo trozo
INICIO_DE_COMENTARIO = re.compile(CODIGO_EN_FRASE + r"|<!--")
# Cualquier etiqueta de la lista, de apertura o de cierre
ETIQUETA = re.compile(CODIGO_EN_FRASE + rf"|</?(?:{HTML_TAGS})(?![\w-])[^<>]*>")

# Tablas: la tabla entera, cada fila y cada celda
TABLA = re.compile(r"<table\b[^>]*>.*?</table>", re.DOTALL)
FILA = re.compile(r"<tr\b[^>]*>(.*?)</tr>", re.DOTALL)
# La celda termina en </td>, en la siguiente celda o al final de la fila (\Z).
# Así no se pierde texto si el HTML cierra las etiquetas en mal orden.
CELDA = re.compile(r"<t[dh]\b[^>]*>(.*?)(?=</t[dh]>|<t[dh]\b|\Z)", re.DOTALL)

# <code>x</code> corto: de una sola línea y sin otras etiquetas dentro
CODIGO_CORTO = re.compile(r"<code\b[^>]*>([^<\n]*)</code>")
# <pre>ejemplo</pre>, a veces envuelto en <code>
EJEMPLO_PRE = re.compile(r"(?:<code>\s*)?<pre\b[^>]*>(.*?)</pre>(?:\s*</code>)?", re.DOTALL)
# <br>, <br/> o <br />
SALTO = re.compile(r"<br\s*/?>")
# Exponentes y subíndices:  2<sup>53</sup>.  Si solo se quitara la etiqueta
# quedaría "253", que es un número distinto.
EXPONENTE = re.compile(CODIGO_EN_FRASE + r"|<(?P<tipo>sup|sub)\b[^>]*>(?P<valor>[^<]*)</(?P=tipo)>")


# =============================================================================
# FUNCIONES
# =============================================================================

def keep_inline_code(encontrado: re.Match) -> str:
    """Si lo encontrado es código se devuelve igual; si no, se borra."""
    if encontrado["codigo"]:
        return encontrado["codigo"]
    return ""


def exponent_to_text(encontrado: re.Match) -> str:
    """2<sup>53</sup> -> 2^53      x<sub>n</sub> -> x_n"""
    if encontrado["codigo"]:
        return encontrado["codigo"]
    valor = encontrado["valor"]
    if " " in valor:
        valor = "(" + valor + ")"  # 2^(n - 1) no es lo mismo que 2^n - 1
    if encontrado["tipo"] == "sup":
        return "^" + valor
    return "_" + valor


def table_to_text(encontrado: re.Match) -> str:
    """Convierte una tabla en una línea por fila:  celda | celda | celda"""
    tabla = encontrado.group()   # group() = todo el texto encontrado
    filas = []
    for fila in FILA.findall(tabla):   # findall = lista de todas las filas
        celdas = []
        for celda in CELDA.findall(fila):
            # split() parte por espacios y saltos; join los une con uno solo
            celdas.append(" ".join(celda.split()))
        filas.append(" | ".join(celdas))

    if not filas:
        return tabla  # no se reconoció nada: se deja para el paso siguiente
    return "\n".join(filas)


def remove_comments(blocks: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """Quita los comentarios <!-- -->, aunque contengan bloques de código.

    Un <!-- que aparece DENTRO de un bloque de código no cuenta: es parte
    del ejemplo.
    """
    resultado = []
    dentro = False  # ¿estamos dentro de un comentario que abarca varios bloques?

    for tipo, contenido in blocks:
        if dentro:
            if tipo == "code":
                continue                  # código comentado: se descarta
            fin = contenido.find("-->")   # posición del cierre, o -1
            if fin == -1:
                continue                  # todavía no se cierra
            contenido = contenido[fin + 3:]  # lo que sigue después de -->
            dentro = False

        if tipo == "prose":
            # Comentarios que empiezan y terminan en este mismo trozo
            contenido = COMENTARIO.sub(keep_inline_code, contenido)
            # ¿Quedó alguno abierto?
            for encontrado in INICIO_DE_COMENTARIO.finditer(contenido):
                if not encontrado["codigo"]:
                    contenido = contenido[:encontrado.start()]
                    dentro = True
                    break

        resultado.append((tipo, contenido))
    return resultado


def pre_to_block(contenido: str) -> str:
    """Convierte lo que había en un <pre> en un bloque de código con cercas."""
    codigo = SALTO.sub("", contenido)
    codigo = html.unescape(codigo)
    codigo = textwrap.dedent(codigo).strip("\n").rstrip()
    return "\n```ts\n" + codigo + "\n```\n"


def remove_indent_before_tags(texto: str) -> str:
    """El HTML suele ir con sangría; se quita en las líneas que son etiquetas."""
    lineas = []
    for linea in texto.split("\n"):
        if linea.lstrip(" \t").startswith("<"):
            linea = linea.lstrip(" \t")
        lineas.append(linea)
    return "\n".join(lineas)


def clean_html(texto: str) -> str:
    """Quita el HTML de un trozo de texto que no contiene ejemplos <pre>."""
    texto = EXPONENTE.sub(exponent_to_text, texto)  # antes de quitar etiquetas
    texto = CODIGO_CORTO.sub(r"`\1`", texto)      # \1 = lo que había dentro
    texto = TABLA.sub(table_to_text, texto)       # tablas -> filas de texto
    texto = remove_indent_before_tags(texto)
    texto = SALTO.sub("\n", texto)                # <br> es un salto de línea
    texto = ETIQUETA.sub(keep_inline_code, texto) # quita etiquetas, deja texto
    texto = html.unescape(texto)                  # &lt;  ->  <
    return tidy_blank_lines(texto)


def clean_prose(prosa: str) -> str:
    """Limpia un trozo de prosa, separando primero los ejemplos <pre>."""
    # split con un grupo devuelve: texto, ejemplo, texto, ejemplo, texto...
    partes = EJEMPLO_PRE.split(prosa)
    resultado = []
    for numero, parte in enumerate(partes):  # enumerate da la posición
        es_ejemplo = numero % 2 == 1         # las posiciones impares
        if es_ejemplo:
            resultado.append(pre_to_block(parte))
        else:
            resultado.append(clean_html(parte))
    return "".join(resultado)


def clean_text(body: str) -> str:
    """FUNCIÓN PRINCIPAL: limpia la prosa y deja el código intacto."""
    resultado = []
    for tipo, contenido in remove_comments(split_blocks(body)):
        if tipo == "prose":
            contenido = clean_prose(contenido)
        resultado.append(contenido)
    return "".join(resultado).strip()
