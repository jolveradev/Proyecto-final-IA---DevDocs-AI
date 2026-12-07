"""Limpieza de Redis: guías Markdown y referencia de comandos."""
import re
from pathlib import Path

from ingestion.limpieza.comun import get_document_type, split_blocks, split_front_matter, tidy_blank_lines


def clean_text(body: str) -> str:
    """Quita marcas de Hugo y HTML de presentación, dejando la prosa y el código."""
    parts = []
    for kind, part in split_blocks(body):
        if kind == 'prose':
            part = re.sub(r'<!--.*?-->', '', part, flags=re.S)
            part = re.sub(r'\{\{[<%]\s*/?(?:note|warning|tip|important|info|details|tabs|tab)\b.*?[>%]\}\}', '', part, flags=re.S)
            part = re.sub(r'</?(?:details|summary|div|span|p|br)\b[^>]*>', '\n', part, flags=re.I)
            part = re.sub(r'<code>(.*?)</code>', r'`\1`', part, flags=re.S)
            part = tidy_blank_lines(part)
        parts.append(part)
    return ''.join(parts).strip()


def redis_url(base_url: str, relative: Path, header: dict) -> str:
    page = relative.relative_to('content').with_suffix('')
    if page.name in ('_index', 'index'):
        page = page.parent
    return base_url.rstrip('/') + '/' + page.as_posix().strip('/') + '/'


def read_document(file: Path, source: dict, source_dir: Path) -> dict | None:
    if file.suffix.lower() != '.md':
        return None
    relative = file.relative_to(source_dir)
    header, body = split_front_matter(file.read_text(encoding='utf-8-sig'))
    if header.get('hidden') is True or header.get('draft') is True:
        return None
    command = relative.is_relative_to('content/commands') and file.stem not in ('index', '_index')
    title = str(header.get('title') or header.get('linkTitle') or (file.stem.upper() if command else file.parent.name if file.stem == '_index' else file.stem))
    text = clean_text(body)
    fields = [f'# {title}']
    if command:
        for key, label in [('summary', 'Summary'), ('syntax_fmt', 'Syntax'), ('complexity', 'Time complexity'), ('since', 'Available since'), ('group', 'Group')]:
            if header.get(key) is not None:
                fields.append(f'{label}: {header[key]}')
        history = header.get('history')
        if isinstance(history, list):
            fields.extend(f'History: {item[0]} — {item[1]}' for item in history if isinstance(item, list) and len(item) >= 2)
    fields.append(text)
    if len(text) < 60 and not (command and header.get('syntax_fmt')):
        return None
    return {
        'technology': source['technology'], 'version': source['version'],
        'document_type': get_document_type(source, relative), 'title': title,
        'source_url': redis_url(source['base_url'], relative, header),
        'source_path': relative.as_posix(), 'text': '\n\n'.join(fields).strip(),
    }
