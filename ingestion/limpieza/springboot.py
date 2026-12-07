"""Convierte las páginas AsciiDoc de Spring Boot a Markdown."""
import re
from functools import cache
from pathlib import Path

from ingestion.limpieza.comun import get_document_type, tidy_blank_lines


@cache
def example_files(module: Path) -> tuple[Path, ...]:
    """Los ejemplos Antora acompañan las páginas, pero no son páginas propias."""
    return tuple(sorted(p for p in (module / 'examples').rglob('*') if p.is_file()))


def resolve_example(module: Path, page: Path, name: str, options: str) -> str:
    """Inserta ejemplos locales identificables sin adivinar ejemplos ausentes."""
    target = name.removeprefix('example$').removeprefix('both/').strip('/')
    candidates = [p for p in example_files(module) if p.with_suffix('').as_posix().endswith('/' + target) or p.as_posix().endswith('/' + target)]
    # Cuando varias páginas usan MyConfiguration, preferimos la carpeta de la página.
    context = page.relative_to(module).with_suffix('').as_posix().split('/', 1)[-1].replace('-', '')
    scoped = [p for p in candidates if context in p.as_posix().replace('-', '')]
    candidates = scoped or candidates
    if len(candidates) != 1 or options.strip():
        # Las opciones de Antora pueden seleccionar regiones: no insertar otra región.
        return ''
    p = candidates[0]
    lang = {'.kt': 'kotlin', '.yml': 'yaml', '.properties': 'properties'}.get(p.suffix, p.suffix.lstrip('.'))
    return '\n```' + lang + '\n' + p.read_text(encoding='utf-8-sig', errors='replace').strip('\n') + '\n```\n'


def clean_text(file: Path, module: Path, active: frozenset = frozenset()) -> str:
    if file in active:
        return ''
    active = active | {file}
    result = []
    fence = ''
    language = ''
    comment = False
    for line in file.read_text(encoding='utf-8-sig').splitlines():
        stripped = line.strip()
        if fence:
            if stripped == fence:
                result.append('```')
                fence = ''
            else:
                result.append(line)
            continue
        if stripped == '////':
            comment = not comment
            continue
        if comment or stripped.startswith('//'):
            continue
        if stripped in ('----', '....'):
            fence = stripped
            result.append('```' + language)
            language = ''
            continue
        match = re.fullmatch(r'\[(?:source|configprops)(?:,([^,\]]+))?.*\]', stripped)
        if match:
            language = (match.group(1) or '').strip()
            continue
        match = re.fullmatch(r'include-code::([^\[]+)\[([^\]]*)\]', stripped)
        if match:
            result.append(resolve_example(module, file, *match.groups()))
            continue
        match = re.fullmatch(r'include::([^\[]+)\[([^\]]*)\]', stripped)
        if match:
            name, options = match.groups()
            if name.startswith('partial$'):
                included = module / 'partials' / name.removeprefix('partial$')
            elif name.startswith('example$'):
                included = module / 'examples' / name.removeprefix('example$')
            else:
                included = file.parent / name
            included = included.resolve()
            if included.is_relative_to(module.resolve()) and included.is_file() and not options.strip():
                if included.suffix == '.adoc':
                    result.append(clean_text(included, module, active))
                else:
                    result.append('```' + included.suffix.lstrip('.') + '\n' + included.read_text(encoding='utf-8-sig', errors='replace') + '\n```')
            continue
        if re.match(r'^:[\w-]+:', stripped) or re.fullmatch(r'\[\[.*\]\]|\[#.*\]', stripped):
            continue
        heading = re.match(r'^(={1,6})\s+(.+)', line)
        if heading:
            result.append('#' * len(heading.group(1)) + ' ' + heading.group(2))
            continue
        if stripped in ('====', '****', '--', '+') or stripped in ('[NOTE]', '[TIP]', '[WARNING]', '[IMPORTANT]', '[CAUTION]'):
            if stripped.startswith('['):
                result.append(stripped[1:-1] + ':')
            continue
        line = re.sub(r'\b(?:javadoc|configprop|configuration-properties):([^\s\[]+)\[([^\]]*)\]', lambda m: '`' + m.group(1) + '`', line)
        line = re.sub(r'\bxref:([^\s\[]+)\[([^\]]*)\]', lambda m: m.group(2) or m.group(1), line)
        result.append(line)
    if fence:
        result.append('```')
    return '\n'.join(result).strip()


def read_document(file: Path, source: dict, source_dir: Path) -> dict | None:
    relative = file.relative_to(source_dir)
    if file.suffix != '.adoc' or 'pages' not in relative.parts:
        return None
    idx = relative.parts.index('pages')
    module = source_dir.joinpath(*relative.parts[:idx])
    page = Path(*relative.parts[idx + 1:]).with_suffix('.html')
    text = clean_text(file, module)
    if len(text) < 100:
        return None
    heading = re.search(r'^#\s+(.+)$', text, re.M)
    return {
        'technology': source['technology'], 'version': source['version'],
        'document_type': get_document_type(source, relative),
        'title': heading.group(1) if heading else file.stem,
        'source_url': source['base_url'].rstrip('/') + '/' + page.as_posix(),
        'source_path': relative.as_posix(), 'text': text,
    }
