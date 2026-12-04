"""Descarga la documentación oficial indicada en config/fuentes.yaml.

Uso:
    python ingestion/descargar_docs.py react          # una fuente
    python ingestion/descargar_docs.py react nodejs   # varias
    python ingestion/descargar_docs.py --all          # todas
"""

import argparse
import json
import logging
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

import yaml

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "fuentes.yaml"
DEFAULT_DATA_DIR = PROJECT_ROOT / "data" / "docs"
MANIFEST_NAME = "manifiesto.json"
GIT_TIMEOUT_SECONDS = 900

REQUIRED_FIELDS = (
    "technology", "repo", "ref", "version", "paths",
    "extensions", "base_url", "url_rule", "license",
)

# technology se usa como nombre de carpeta: solo minúsculas, números, "-" y "_"
TECHNOLOGY_PATTERN = re.compile(r"[a-z0-9_-]+")

log = logging.getLogger("descargar_docs")


class ConfigError(Exception):
    """La configuración de fuentes no es válida."""


class DownloadError(Exception):
    """No se pudo descargar o copiar una fuente."""


# --- Configuración ---------------------------------------------------------

def load_sources(config_path: Path) -> list[dict]:
    """Lee el YAML y devuelve la lista de fuentes ya validada."""
    if not config_path.is_file():
        raise ConfigError(f"No existe el archivo de configuración: {config_path}")

    try:
        config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as error:
        raise ConfigError(f"YAML mal formado en {config_path}:\n{error}") from error

    sources = config.get("sources") if isinstance(config, dict) else None
    if not isinstance(sources, list) or not sources:
        raise ConfigError("'sources' debe existir y ser una lista no vacía")

    seen = set()
    for number, source in enumerate(sources, start=1):
        _validate_source(source, number)
        technology = source["technology"]
        if technology in seen:
            raise ConfigError(f"technology repetida: '{technology}'")
        seen.add(technology)

    return sources


def _validate_source(source: object, number: int) -> None:
    """Lanza ConfigError si una fuente está incompleta o tiene datos inválidos."""
    label = f"Fuente {number}"
    if not isinstance(source, dict):
        raise ConfigError(f"{label}: debe ser un bloque de campos 'clave: valor'")

    missing = [field for field in REQUIRED_FIELDS if not source.get(field)]
    if missing:
        name = source.get("technology", "sin nombre")
        raise ConfigError(f"{label} ({name}): faltan campos: {', '.join(missing)}")

    technology = source["technology"]
    if not isinstance(technology, str) or not TECHNOLOGY_PATTERN.fullmatch(technology):
        raise ConfigError(f"{label}: technology no válida: {technology!r}")
    label = f"{label} ({technology})"

    if not isinstance(source["extensions"], list):
        raise ConfigError(f"{label}: 'extensions' debe ser una lista")

    if not isinstance(source["paths"], list):
        raise ConfigError(f"{label}: 'paths' debe ser una lista")

    for entry in source["paths"]:
        if not isinstance(entry, dict) or not entry.get("path") or not entry.get("document_type"):
            raise ConfigError(f"{label}: cada elemento de 'paths' necesita path y document_type")
        path = str(entry["path"])
        # Evita que una ruta apunte fuera del repositorio clonado
        if path.startswith(("/", "\\")) or ":" in path or ".." in Path(path).parts:
            raise ConfigError(f"{label}: la ruta debe ser relativa al repo: {path}")


# --- Git -------------------------------------------------------------------

def run_git(*args: str, cwd: Path | None = None) -> str:
    """Ejecuta un comando de Git y devuelve su salida; si falla, lanza DownloadError."""
    command = ["git", "-c", "core.autocrlf=false", "-c", "core.longpaths=true", *args]
    log.debug("Ejecutando: %s", " ".join(command))
    # GIT_TERMINAL_PROMPT=0 evita que Git se quede esperando usuario y contraseña
    environment = {**os.environ, "GIT_TERMINAL_PROMPT": "0"}
    try:
        result = subprocess.run(
            command, cwd=cwd, env=environment, capture_output=True,
            text=True, encoding="utf-8", errors="replace",
            timeout=GIT_TIMEOUT_SECONDS,
        )
    except FileNotFoundError as error:
        raise DownloadError("Git no está instalado o no está en el PATH") from error
    except subprocess.TimeoutExpired as error:
        raise DownloadError(f"Git tardó más de {GIT_TIMEOUT_SECONDS} s; revisa tu red") from error

    if result.returncode != 0:
        raise DownloadError(f"Falló 'git {args[0]}':\n{result.stderr.strip()}")
    return result.stdout.strip()


def remote_commit(repo: str, ref: str) -> str:
    """Consulta el commit actual de la rama sin descargar nada."""
    output = run_git("ls-remote", repo, f"refs/heads/{ref}")
    if not output:
        raise DownloadError(f"No existe la rama '{ref}' en {repo}")
    return output.split()[0]


def clone_sparse(source: dict, destination: Path) -> str:
    """Clona solo las carpetas configuradas y devuelve el commit obtenido."""
    run_git(
        "clone", "--depth", "1", "--filter=blob:none", "--sparse",
        "--branch", source["ref"], source["repo"], str(destination),
    )
    folders = [entry["path"] for entry in source["paths"]]
    run_git("sparse-checkout", "set", "--cone", *folders, cwd=destination)
    return run_git("rev-parse", "HEAD", cwd=destination)


# --- Archivos --------------------------------------------------------------

def find_files(source: dict, clone_dir: Path) -> list[Path]:
    """Devuelve los archivos a copiar; falla si una ruta o patrón no da resultados."""
    extensions = {extension.lower() for extension in source["extensions"]}
    files: set[Path] = set()

    for entry in source["paths"]:
        folder = clone_dir / entry["path"]
        if not folder.is_dir():
            raise DownloadError(f"La ruta '{entry['path']}' no existe en el repositorio")
        found = [
            path for path in folder.rglob("*")
            if path.suffix.lower() in extensions and path.is_file() and not path.is_symlink()
        ]
        if not found:
            raise DownloadError(f"La ruta '{entry['path']}' no tiene archivos {sorted(extensions)}")
        files.update(found)

    for pattern in source.get("root_files", []):
        found = [path for path in clone_dir.glob(pattern) if path.is_file()]
        if not found:
            raise DownloadError(f"Ningún archivo de la raíz coincide con '{pattern}'")
        files.update(found)

    return sorted(files)


def _make_writable_and_retry(function, path, _error) -> None:
    """Git deja archivos de solo lectura, y Windows no permite borrarlos así."""
    os.chmod(path, stat.S_IWRITE)
    function(path)


def remove_tree(path: Path) -> None:
    """Borra una carpeta completa si existe."""
    if not path.exists():
        return
    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_make_writable_and_retry)
    else:
        shutil.rmtree(path, onerror=_make_writable_and_retry)


def rename_with_retry(source: Path, destination: Path, attempts: int = 6) -> None:
    """Renombra, reintentando si Windows bloquea la carpeta por un momento."""
    for attempt in range(1, attempts + 1):
        try:
            source.rename(destination)
            return
        except PermissionError:
            if attempt == attempts:
                raise
            log.warning("Carpeta ocupada; reintento %d de %d", attempt, attempts - 1)
            time.sleep(attempt)  # espera 1, 2, 3... segundos


def replace_folder(files: list[Path], clone_dir: Path, target: Path) -> None:
    """Copia a una carpeta provisional y solo al terminar sustituye la anterior."""
    staging = target.with_name(f".nuevo-{target.name}")
    backup = target.with_name(f".anterior-{target.name}")
    remove_tree(staging)
    remove_tree(backup)

    try:
        for file in files:
            copy_to = staging / file.relative_to(clone_dir)
            copy_to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(file, copy_to)

        if target.exists():
            rename_with_retry(target, backup)
        try:
            rename_with_retry(staging, target)
        except OSError:
            if backup.exists():
                rename_with_retry(backup, target)  # se recupera la copia anterior
            raise
    finally:
        remove_tree(staging)

    remove_tree(backup)


# --- Manifiesto ------------------------------------------------------------

def load_manifest(path: Path) -> dict[str, dict]:
    """Lee el manifiesto como diccionario indexado por technology."""
    if not path.is_file():
        return {}
    try:
        entries = json.loads(path.read_text(encoding="utf-8"))
        return {entry["technology"]: entry for entry in entries}
    except (ValueError, KeyError, TypeError) as error:
        raise ConfigError(f"El manifiesto está dañado: {path}. Corrígelo o bórralo.") from error


def save_manifest(path: Path, manifest: dict[str, dict]) -> None:
    """Guarda el manifiesto sin dejarlo a medias si algo falla al escribir."""
    entries = [manifest[name] for name in sorted(manifest)]
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(entries, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary, path)


def selection_of(source: dict) -> dict:
    """Parte de la configuración que determina qué archivos se descargan."""
    return {
        "repo": source["repo"],
        "ref": source["ref"],
        "paths": [entry["path"] for entry in source["paths"]],
        "extensions": source["extensions"],
        "root_files": source.get("root_files", []),
    }


def is_up_to_date(source: dict, entry: dict | None, commit: str, target: Path) -> bool:
    """True si ya se tiene este commit, con esta selección y todos sus archivos."""
    if not entry or entry.get("commit") != commit:
        return False
    if any(entry.get(key) != value for key, value in selection_of(source).items()):
        return False
    if not target.is_dir():
        return False
    return sum(1 for path in target.rglob("*") if path.is_file()) == entry.get("files")


# --- Descarga --------------------------------------------------------------

def download_source(source: dict, data_dir: Path, force: bool) -> None:
    """Descarga una fuente y actualiza su entrada del manifiesto."""
    technology = source["technology"]
    target = data_dir / technology
    manifest_path = data_dir / MANIFEST_NAME
    manifest = load_manifest(manifest_path)

    commit = remote_commit(source["repo"], source["ref"])
    if not force and is_up_to_date(source, manifest.get(technology), commit, target):
        log.info("[%s] sin cambios (commit %s); se omite", technology, commit[:10])
        return

    log.info("[%s] descargando %s (rama %s)...", technology, source["repo"], source["ref"])
    temporary = Path(tempfile.mkdtemp(prefix=f"devdocs-{technology}-"))
    try:
        clone_dir = temporary / "repo"
        commit = clone_sparse(source, clone_dir)
        files = find_files(source, clone_dir)
        replace_folder(files, clone_dir, target)
    finally:
        try:
            remove_tree(temporary)
        except OSError as error:
            log.warning("No se pudo borrar el temporal %s: %s", temporary, error)

    manifest[technology] = {
        "technology": technology,
        **selection_of(source),
        "commit": commit,
        "downloaded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "license": source["license"],
        "files": len(files),
    }
    save_manifest(manifest_path, manifest)
    log.info("[%s] OK: %d archivos, commit %s", technology, len(files), commit[:10])


def parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Descarga documentación oficial.")
    parser.add_argument("technologies", nargs="*", help="fuentes a descargar, p. ej. react git")
    parser.add_argument("--all", action="store_true", help="descargar todas las fuentes")
    parser.add_argument("--force", action="store_true", help="descargar aunque no haya cambios")
    parser.add_argument("--verbose", action="store_true", help="mostrar los comandos de Git")
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    arguments = parser.parse_args()
    if bool(arguments.technologies) == arguments.all:
        parser.error("indica una o más fuentes, o --all (no ambas cosas)")
    return arguments


def main() -> int:
    """Devuelve 0 si todo salió bien, 1 si falló alguna fuente, 2 si la configuración."""
    arguments = parse_arguments()
    logging.basicConfig(
        level=logging.DEBUG if arguments.verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )

    try:
        sources = {s["technology"]: s for s in load_sources(arguments.config)}
        unknown = [name for name in arguments.technologies if name not in sources]
        if unknown:
            raise ConfigError(
                f"Fuente desconocida: {', '.join(unknown)}. Disponibles: {', '.join(sources)}"
            )
        data_dir = arguments.data_dir.resolve()
        data_dir.mkdir(parents=True, exist_ok=True)
        load_manifest(data_dir / MANIFEST_NAME)  # si está dañado, se detiene antes de descargar
    except ConfigError as error:
        log.error("%s", error)
        return 2

    selected = list(sources) if arguments.all else arguments.technologies
    failed = []
    for name in selected:
        try:
            download_source(sources[name], data_dir, arguments.force)
        except (DownloadError, ConfigError, OSError) as error:
            log.error("[%s] %s", name, error)
            failed.append(name)

    if failed:
        log.error("Terminó con fallos en: %s", ", ".join(failed))
        return 1
    log.info("Terminó correctamente: %s", ", ".join(selected))
    return 0


if __name__ == "__main__":
    sys.exit(main())
