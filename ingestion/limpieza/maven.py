"""Limpieza de las guías oficiales de Apache Maven (Markdown)."""
import re
from pathlib import Path

from ingestion.limpieza.comun import get_document_type, split_blocks, split_front_matter, tidy_blank_lines


def clean_text(body: str) -> str:
    """Elimina comentarios de publicación sin modificar ejemplos XML o comandos."""
    return ''.join(
        tidy_blank_lines(re.sub(r'<!--.*?-->', '', part, flags=re.S)) if kind == 'prose' else part
        for kind, part in split_blocks(body)
    ).strip()


def read_document(file: Path, source: dict, source_dir: Path) -> dict | None:
    if file.suffix.lower() != '.md':
        return None
    relative = file.relative_to(source_dir)
    header, body = split_front_matter(file.read_text(encoding='utf-8-sig'))
    text = clean_text(body)
    if len(text) < 100:
        return None
    heading = re.search(r'^#\s+(.+)$', text, re.M)
    title = str(header.get('title') or (heading.group(1) if heading else file.stem))
    page = relative.relative_to('content/markdown').with_suffix('.html')
    return {
        'technology': source['technology'], 'version': source['version'],
        'document_type': get_document_type(source, relative), 'title': title,
        'source_url': source['base_url'].rstrip('/') + '/' + page.as_posix(),
        'source_path': relative.as_posix(), 'text': text,
    }
