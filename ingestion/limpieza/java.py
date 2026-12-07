"""Extrae la documentación Javadoc del código de OpenJDK, no su implementación."""
import re
from html import unescape
from pathlib import Path

from ingestion.limpieza.comun import get_document_type, tidy_blank_lines

JAVADOC = re.compile(r'/\*\*(.*?)\*/', re.S)
PACKAGE = re.compile(r'^\s*package\s+([\w.]+)\s*;', re.M)


def clean_javadoc(body: str) -> str:
    """Convierte comentarios de API en texto y conserva los ejemplos preformateados."""
    text = re.sub(r'^[ \t]*\* ?', '', body, flags=re.M).strip()
    # Guardar el código antes de quitar las etiquetas de presentación.
    saved = []
    def keep_code(match: re.Match) -> str:
        value = match.group(1).strip('\n')
        value = re.sub(r'^\s*\{@code\s*\n?', '', value)
        value = re.sub(r'\}\s*$', '', value) if '{@code' in match.group(1) else value
        saved.append('\n```java\n' + unescape(value) + '\n```\n')
        return f'\n@@CODE{len(saved)-1}@@\n'
    text = re.sub(r'<pre\b[^>]*>(.*?)</pre>', keep_code, text, flags=re.S | re.I)
    text = re.sub(r'\{@(?:code|literal)\s+([^{}]*)\}', r'`\1`', text)
    text = re.sub(r'\{@(?:link|linkplain)\s+(\S+?)(?:\s+([^{}]+))?\}', lambda m: '`' + (m.group(2) or m.group(1)) + '`', text)
    text = re.sub(r'\{@(?:inheritDoc|docRoot)\}', '', text)
    text = re.sub(r'</?(?:p|br|div|ul|ol|dl|table|tr|blockquote)\b[^>]*>', '\n', text, flags=re.I)
    text = re.sub(r'<li\b[^>]*>', '\n- ', text, flags=re.I)
    text = re.sub(r'</?(?:li|dt|dd|td|th|a|b|i|em|strong|code|span|h[1-6]|sup|sub|caption)\b[^>]*>', '', text, flags=re.I)
    text = re.sub(r'^\s*@(param|return|throws|exception|since|deprecated|see|apiNote|implSpec|implNote)\b\s*', lambda m: '\n' + m.group(1) + ': ', text, flags=re.M)
    text = re.sub(r'^\s*@(author|version|serial|serialData|serialField)\b[^\n]*', '', text, flags=re.M)
    text = tidy_blank_lines(unescape(text))
    for i, value in enumerate(saved):
        text = text.replace(f'@@CODE{i}@@', value)
    return text.strip()


def read_document(file: Path, source: dict, source_dir: Path) -> dict | None:
    if file.suffix != '.java' or file.name == 'module-info.java':
        return None
    relative = file.relative_to(source_dir)
    raw = file.read_text(encoding='utf-8-sig', errors='replace')
    package = PACKAGE.search(raw)
    if not package:
        return None
    package = package.group(1)
    module = relative.parts[1]
    name = file.stem
    # Solo paquetes con API pública; las clases internas no tienen una página propia.
    package_info = name == 'package-info'
    type_re = re.compile(r'\bpublic\s+(?:(?:abstract|final|sealed|non-sealed|strictfp|static)\s+)*(?:class|interface|enum|record|@interface)\s+' + re.escape(name) + r'\b')
    if not package_info and not type_re.search(raw):
        return None
    title = package if package_info else package + '.' + name
    parts = [f'# {title}']
    for match in JAVADOC.finditer(raw):
        body = clean_javadoc(match.group(1))
        if not body:
            continue
        after = raw[match.end():].lstrip()
        # Anotaciones antes de una declaración pública/protegida.
        after = re.sub(r'^(?:@[\w.]+(?:\([^\n]*\))?\s*)+', '', after)
        declaration = re.split(r'[;{]', after, maxsplit=1)[0].strip()
        signature = ' '.join(declaration.split())
        if package_info and after.startswith('package '):
            parts.append(body)
            break
        if signature.startswith(('public ', 'protected ')) or (type_re.search(raw) and re.match(r'(?:default |static )?[\w<\[\]?,. ]+\s+\w+\s*\([^;{}]*\)$', signature) and re.search(r'\bpublic\s+interface\s+' + re.escape(name) + r'\b', raw) and not signature.startswith(('private ', 'class '))):
            parts.extend(['## `' + signature + '`', body])
    if len(parts) == 1:
        return None
    page = 'package-summary.html' if package_info else name + '.html'
    url = source['base_url'].rstrip('/') + '/' + module + '/' + package.replace('.', '/') + '/' + page
    return {
        'technology': source['technology'], 'version': source['version'],
        'document_type': get_document_type(source, relative), 'title': title,
        'source_url': url, 'source_path': relative.as_posix(), 'text': '\n\n'.join(parts),
    }
