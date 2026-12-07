"""Limpieza de MongoDB Manual: reStructuredText y ejemplos locales."""
import re
import textwrap
from pathlib import Path
from ingestion.limpieza.comun import get_document_type
from ingestion.limpieza.rst_comun import extract_title, rst_to_markdown

ROOT = Path('content/manual/v8.0/source')
INCLUDE = re.compile(r'^(\s*)\.\.\s+(include|literalinclude|code-block|code|sourcecode|io-code-block)::\s*(.*?)\s*$')
LANGUAGES = {'.js': 'javascript', '.json': 'json', '.py': 'python', '.java': 'java', '.yaml': 'yaml', '.yml': 'yaml', '.sh': 'bash'}


def expand_includes(file: Path, root: Path, active: frozenset = frozenset()) -> str:
    """Expande includes locales y ejemplos completos; evita ciclos y rutas externas."""
    file = file.resolve()
    if file in active or not file.is_relative_to(root.resolve()):
        return ''
    active = active | {file}
    lines = file.read_text(encoding='utf-8-sig', errors='replace').expandtabs(4).splitlines()
    result = []
    i = 0
    while i < len(lines):
        line = lines[i]
        match = INCLUDE.match(line)
        if not match:
            result.append(line)
            i += 1
            continue
        indent, kind, target = match.groups()
        # Los bloques de código normales se mantienen intactos, incluso si contienen '.. include::'.
        if kind in ('code-block', 'code', 'sourcecode', 'io-code-block'):
            result.append(line)
            i += 1
            while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > len(indent)):
                result.append(lines[i]); i += 1
            continue
        j = i+1
        options = {}
        while j < len(lines) and lines[j].strip() and len(lines[j]) - len(lines[j].lstrip()) > len(indent):
            opt = re.fullmatch(r'\s*:([\w-]+):\s*(.*)', lines[j])
            if not opt:
                break
            options[opt.group(1)] = opt.group(2)
            j += 1
        included = (root / target.lstrip('/') if target.startswith('/') else file.parent / target).resolve()
        if included.is_relative_to(root.resolve()) and included.is_file() and included not in active:
            # No insertar un ejemplo completo cuando la fuente solicita solo una región.
            selection = {'start-after', 'end-before', 'start-line', 'end-line', 'lines', 'emphasize-lines', 'dedent'}
            if not selection.intersection(options):
                if kind == 'literalinclude' or included.suffix in LANGUAGES:
                    lang = options.get('language', LANGUAGES.get(included.suffix, 'text'))
                    code = included.read_text(encoding='utf-8-sig', errors='replace').strip('\n')
                    expanded = '.. code-block:: ' + lang + '\n\n' + textwrap.indent(code, '   ')
                else:
                    expanded = expand_includes(included, root, active)
                result.extend(['', textwrap.indent(expanded, indent), ''])
        i = j
    return '\n'.join(result)


def read_document(file: Path, source: dict, source_dir: Path) -> dict | None:
    if file.suffix not in ('.txt', '.rst'):
        return None
    relative = file.relative_to(source_dir)
    page = relative.relative_to(ROOT)
    if any(p in {'includes', 'images', 'assets', 'snippets', 'steps', 'code-examples', 'examples', 'extracts'} or p.startswith(('.', '_')) for p in page.parts[:-1]):
        return None
    if file.stem.startswith(('_', '.')):
        return None
    raw = expand_includes(file, source_dir / ROOT)
    # El conversor común conserva cuerpos de directivas y los bloques de código.
    text = rst_to_markdown(raw)
    if len(text) < 100:
        return None
    url_page = page.with_suffix('')
    if url_page.name == 'index':
        url_page = url_page.parent
    suffix = url_page.as_posix().strip('/')
    url = source['base_url'].rstrip('/') + '/' + (suffix + '/' if suffix != '.' else '')
    return {
        'technology': source['technology'], 'version': source['version'],
        'document_type': get_document_type(source, relative), 'title': extract_title(text, file.stem),
        'source_url': url, 'source_path': relative.as_posix(), 'text': text,
    }
