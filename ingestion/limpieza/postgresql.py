"""Limpieza de DocBook SGML de PostgreSQL. Cada sección citada usa su ID."""
import re
from html import unescape
from pathlib import Path
from ingestion.limpieza.comun import get_document_type, tidy_blank_lines

# PostgreSQL publica capítulos, secciones de primer nivel y refentry como páginas.
PAGE = re.compile(r'<(chapter|appendix|preface|sect1|refentry)\b[^>]*\bid\s*=\s*["\']([^"\']+)["\'][^>]*>', re.I)
TITLE = re.compile(r'<(?:title|refentrytitle)\b[^>]*>(.*?)</(?:title|refentrytitle)>', re.S | re.I)
CODE = re.compile(r'<(programlisting|screen|literallayout|synopsis)\b[^>]*>(.*?)</\1>', re.S | re.I)


def clean_text(raw: str) -> str:
    """Conserva consultas, nombres de funciones y contenido de tablas."""
    blocks = []
    def keep_code(match: re.Match) -> str:
        content = match.group(2)
        content = re.sub(r'</?(?:replaceable|emphasis|command|literal|userinput|computeroutput|prompt|optional)\b[^>]*>', '', content)
        content = unescape(content).strip('\n')
        blocks.append('\n\n```\n' + content + '\n```\n\n')
        return f'\n@@BLOCK{len(blocks)-1}@@\n'
    raw = re.sub(r'<!--.*?-->', '', raw, flags=re.S)
    raw = re.sub(r'<indexterm\b[^>]*>.*?</indexterm>', '', raw, flags=re.S | re.I)
    raw = CODE.sub(keep_code, raw)
    raw = re.sub(r'<(?:xref|link)\b[^>]*\blinkend=["\']([^"\']+)["\'][^>]*/>', r' [\1] ', raw, flags=re.I)
    raw = TITLE.sub(lambda m: '\n\n## ' + m.group(1) + '\n\n', raw)
    raw = re.sub(r'<(?:literal|command|function|type|filename|option|parameter|structname)\b[^>]*>(.*?)</(?:literal|command|function|type|filename|option|parameter|structname)>', r'`\1`', raw, flags=re.S | re.I)
    raw = re.sub(r'<listitem\b[^>]*>', '\n- ', raw, flags=re.I)
    raw = re.sub(r'</?(?:para|simpara|row|entry|varlistentry|term|note|warning|tip|refpurpose|refname|sect[1-5])\b[^>]*>', '\n', raw, flags=re.I)
    raw = re.sub(r'<[^>]*>', '', raw)
    # Las entidades de DocBook no resueltas (por ejemplo, &version;) quedan visibles.
    raw = unescape(raw)
    raw = re.sub(r'\n[ \t]+', '\n', raw)
    raw = tidy_blank_lines(raw)
    for i, block in enumerate(blocks):
        raw = raw.replace(f'@@BLOCK{i}@@', block)
    return raw.strip()


def read_document(file: Path, source: dict, source_dir: Path) -> list[dict] | None:
    if file.suffix != '.sgml':
        return None
    relative = file.relative_to(source_dir)
    raw = file.read_text(encoding='utf-8-sig', errors='replace')
    raw = re.sub(r'<!--.*?-->', '', raw, flags=re.S)
    pages = list(PAGE.finditer(raw))
    documents = []
    for i, match in enumerate(pages):
        end = pages[i+1].start() if i+1 < len(pages) else len(raw)
        fragment = raw[match.end():end]
        title_match = TITLE.search(fragment)
        if not title_match:
            continue
        title = unescape(re.sub(r'<[^>]+>', '', title_match.group(1))).strip()
        body = clean_text(fragment)
        if body.startswith("## " + title):
            body = body[len("## " + title):].strip()
        if len(body) < 100:
            continue
        documents.append({
            'technology': source['technology'], 'version': source['version'],
            'document_type': get_document_type(source, relative), 'title': title,
            'source_url': source['base_url'].rstrip('/') + '/' + match.group(2).lower() + '.html',
            'source_path': relative.as_posix(), 'text': '# ' + title + '\n\n' + body,
        })
    return documents or None
