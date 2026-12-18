#!/usr/bin/env python3
"""Manage selected local project replicas with Unison on macOS."""

from __future__ import annotations

import argparse
import curses
import fcntl
import datetime as dt
import json
import os
import plistlib
import shutil
import sqlite3
import stat
import subprocess
import sys
import tempfile
import time
import tomllib
from contextlib import contextmanager
from pathlib import Path
from typing import Any


APP_NAME = "rafex-project-sync"
APP_SUPPORT = Path.home() / "Library" / "Application Support" / APP_NAME
CONFIG_DIR = APP_SUPPORT
CONFIG_PATH = CONFIG_DIR / "config.toml"
DATABASE_PATH = CONFIG_DIR / "state.sqlite3"
LOG_DIR = CONFIG_DIR / "logs"
INSTALLED_SCRIPT = APP_SUPPORT / "project_sync_macos.py"
LAUNCH_AGENT_LABEL = "com.rafex.project-sync"
LAUNCH_AGENT_PATH = Path.home() / "Library" / "LaunchAgents" / f"{LAUNCH_AGENT_LABEL}.plist"
CLI_PATH = Path.home() / ".local" / "bin" / "project-sync"
SCHEMA_VERSION = 1
MAX_PROJECT_BYTES = 60_000_000_000  # GB decimales
SPACE_MARGIN = 64 * 1024 * 1024


class SyncError(RuntimeError):
    """An expected operational error that should be shown without a traceback."""


def now_iso() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def expand_path(raw: str) -> Path:
    return Path(raw).expanduser().absolute()


def require_macos() -> None:
    if sys.platform != "darwin":
        raise SyncError("Este gestor requiere macOS y diskutil.")


def run_diskutil_info(path: Path) -> dict[str, Any]:
    try:
        result = subprocess.run(
            ["/usr/sbin/diskutil", "info", "-plist", str(path)],
            check=False,
            capture_output=True,
            timeout=15,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        raise SyncError(f"No se pudo consultar diskutil para {path}: {exc}") from exc
    if result.returncode != 0:
        detail = result.stderr.decode(errors="replace").strip()
        raise SyncError(f"diskutil no reconoce el volumen en {path}: {detail}")
    try:
        data = plistlib.loads(result.stdout)
    except plistlib.InvalidFileException as exc:
        raise SyncError(f"diskutil devolvió información inválida para {path}.") from exc
    if not isinstance(data, dict):
        raise SyncError(f"diskutil devolvió información inválida para {path}.")
    return data


def volume_details(external_root: Path) -> tuple[Path, str]:
    for candidate in (external_root, *external_root.parents):
        try:
            info = run_diskutil_info(candidate)
        except SyncError:
            continue
        mount = info.get("MountPoint")
        volume_uuid = info.get("VolumeUUID") or info.get("APFSVolumeUUID")
        if not mount or not volume_uuid:
            continue
        mount_path = Path(str(mount))
        try:
            external_root.resolve(strict=True).relative_to(mount_path.resolve(strict=True))
        except (OSError, ValueError):
            continue
        return mount_path, str(volume_uuid).lower()
    raise SyncError("No pude obtener MountPoint y VolumeUUID para la raíz externa configurada.")


def write_config(path: Path, data: dict[str, Any]) -> None:
    lines = [f"schema_version = {SCHEMA_VERSION}", "", "[paths]"]
    for key in ("external_root", "local_root", "repository_link", "volume_mount", "volume_uuid"):
        lines.append(f"{key} = {json.dumps(data[key], ensure_ascii=False)}")
    lines.extend(["", "[unison]"])
    lines.append(f"command = {json.dumps(data['unison_command'])}")
    lines.extend(["", "[limits]", f"max_local_bytes = {MAX_PROJECT_BYTES}"])
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".toml.tmp")
    temporary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    os.replace(temporary, path)
    path.chmod(0o600)


def load_config() -> dict[str, Any]:
    if not CONFIG_PATH.is_file():
        raise SyncError(f"No existe la configuración: {CONFIG_PATH}. Ejecuta `project-sync init`.")
    try:
        with CONFIG_PATH.open("rb") as stream:
            config = tomllib.load(stream)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise SyncError(f"No se pudo leer {CONFIG_PATH}: {exc}") from exc
    if config.get("schema_version") != SCHEMA_VERSION:
        raise SyncError("La versión de config.toml no es compatible con este script.")
    paths = config.get("paths", {})
    unison = config.get("unison", {})
    limit = config.get("limits", {}).get("max_local_bytes", MAX_PROJECT_BYTES)
    if type(limit) is not int or not 0 < limit <= MAX_PROJECT_BYTES:
        raise SyncError("limits.max_local_bytes debe ser un entero entre 1 y 60000000000.")
    required = ("external_root", "local_root", "repository_link", "volume_mount", "volume_uuid")
    missing = [key for key in required if not paths.get(key)]
    if missing:
        raise SyncError(f"Faltan ajustes en config.toml: {', '.join(missing)}")
    return {
        "external_root": expand_path(paths["external_root"]),
        "local_root": expand_path(paths["local_root"]),
        "repository_link": expand_path(paths["repository_link"]),
        "volume_mount": expand_path(paths["volume_mount"]),
        "volume_uuid": str(paths["volume_uuid"]).lower(),
        "unison_command": str(unison.get("command", "unison")),
        "max_local_bytes": limit,
    }


def connect_db() -> sqlite3.Connection:
    CONFIG_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    CONFIG_DIR.chmod(0o700)
    connection = sqlite3.connect(DATABASE_PATH, timeout=15)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    connection.executescript(
        """
        CREATE TABLE IF NOT EXISTS projects (
            relative_path TEXT PRIMARY KEY,
            state TEXT NOT NULL CHECK(state IN ('inactive','activating','active','evicting')),
            added_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            last_sync TEXT,
            last_error TEXT
        );
        CREATE TABLE IF NOT EXISTS metadata (
            key TEXT PRIMARY KEY,
            value TEXT
        );
        """
    )
    return connection


def validate_relative_path(raw: str) -> str:
    candidate = Path(raw)
    if candidate.is_absolute() or not candidate.parts or any(part in (".", "..") for part in candidate.parts):
        raise SyncError("La ruta del proyecto debe ser relativa a repository y no puede contener '..'.")
    return candidate.as_posix()


def safe_project_path(root: Path, relative: str, *, must_exist: bool) -> Path:
    path = root / relative
    resolved_root = root.resolve(strict=False)
    resolved = path.resolve(strict=must_exist)
    try:
        resolved.relative_to(resolved_root)
    except ValueError as exc:
        raise SyncError(f"La ruta del proyecto sale de su raíz permitida: {path}") from exc
    if path.is_symlink():
        raise SyncError(f"No se aceptan enlaces simbólicos como raíz de proyecto: {path}")
    return path


def current_volume_matches(config: dict[str, Any]) -> bool:
    mount = config["volume_mount"]
    if not mount.exists():
        return False
    try:
        info = run_diskutil_info(mount)
    except SyncError:
        return False
    found = str(info.get("VolumeUUID") or info.get("APFSVolumeUUID") or "").lower()
    return found == config["volume_uuid"]


def require_external_mounted(config: dict[str, Any]) -> None:
    if not current_volume_matches(config):
        raise SyncError(
            f"No está montado el volumen esperado ({config['volume_uuid']}) en {config['volume_mount']}."
        )
    if not config["external_root"].is_dir():
        raise SyncError(f"No existe el directorio externo configurado: {config['external_root']}")


def project_rows(connection: sqlite3.Connection, state: str | None = None) -> list[sqlite3.Row]:
    if state:
        return list(connection.execute("SELECT * FROM projects WHERE state=? ORDER BY relative_path", (state,)))
    return list(connection.execute("SELECT * FROM projects ORDER BY relative_path"))


def get_project(connection: sqlite3.Connection, relative: str) -> sqlite3.Row:
    row = connection.execute("SELECT * FROM projects WHERE relative_path=?", (relative,)).fetchone()
    if row is None:
        raise SyncError(f"El proyecto no está registrado: {relative}. Ejecuta `project-sync add {relative}`.")
    return row


def set_project_state(
    connection: sqlite3.Connection,
    relative: str,
    state: str,
    *,
    error: str | None = None,
    synced: bool = False,
) -> None:
    timestamp = now_iso()
    connection.execute(
        "UPDATE projects SET state=?, updated_at=?, last_error=?, last_sync=CASE WHEN ? THEN ? ELSE last_sync END WHERE relative_path=?",
        (state, timestamp, error, int(synced), timestamp, relative),
    )
    connection.commit()


@contextmanager
def sync_lock():
    CONFIG_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock_path = CONFIG_DIR / "sync.lock"
    with lock_path.open("a", encoding="utf-8") as stream:
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise SyncError("Ya hay otra operación de project-sync en curso.") from exc
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def git_lockfiles(project: Path) -> list[Path]:
    git_dir = project / ".git"
    if not git_dir.is_dir():
        return []
    return [path for path in git_dir.rglob("*.lock") if path.is_file()]


def tree_entries(root: Path, *, include_dirs: bool = False):
    """Enumerar archivos y enlaces sin seguir enlaces simbólicos."""
    if not root.exists():
        return
    pending = [root]
    try:
        while pending:
            directory = pending.pop()
            with os.scandir(directory) as entries:
                for entry in entries:
                    if entry.is_dir(follow_symlinks=False):
                        if include_dirs:
                            yield Path(entry.path).relative_to(root), entry.stat(follow_symlinks=False)
                        pending.append(Path(entry.path))
                    else:
                        yield Path(entry.path).relative_to(root), entry.stat(follow_symlinks=False)
    except OSError as exc:
        raise SyncError(f"No pude medir {root}: {exc}") from exc


def allocation_size(info: os.stat_result, block_size: int) -> int:
    """Redondear al bloque local; contar también bloques ya asignados."""
    rounded = ((info.st_size + block_size - 1) // block_size) * block_size
    return max(rounded, getattr(info, "st_blocks", 0) * 512)


def local_block_size(config: dict[str, Any]) -> int:
    return os.statvfs(config["local_root"]).f_frsize or 4096


def local_usage(config: dict[str, Any]) -> int:
    block_size = local_block_size(config)
    return sum(allocation_size(info, block_size) for _, info in tree_entries(config["local_root"], include_dirs=True))


def transfer_estimate(external: Path, local: Path, block_size: int) -> tuple[int, int]:
    """Estimar crecimiento y archivo temporal mayor de una copia entrante."""
    growth = largest = 0
    for relative, source in tree_entries(external, include_dirs=True):
        try:
            target = (local / relative).lstat()
        except (FileNotFoundError, NotADirectoryError):
            target = None
        except OSError as exc:
            raise SyncError(f"No pude medir {local / relative}: {exc}") from exc
        size = allocation_size(source, block_size)
        if target is None or stat.S_IFMT(source.st_mode) != stat.S_IFMT(target.st_mode):
            growth += size
            if target is not None and not stat.S_ISDIR(source.st_mode):
                largest = max(largest, size)
        else:
            growth += max(0, size - allocation_size(target, block_size))
            if not stat.S_ISDIR(source.st_mode) and (
                source.st_size != target.st_size or source.st_mtime_ns != target.st_mtime_ns
            ):
                largest = max(largest, size)
    return growth, largest


def check_capacity(config: dict[str, Any], pairs: list[tuple[Path, Path]], *, releasing: bool = False) -> None:
    used = local_usage(config)
    block_size = local_block_size(config)
    estimates = [transfer_estimate(external, local, block_size) for external, local in pairs]
    growth = sum(item[0] for item in estimates)
    temporary = max((item[1] for item in estimates), default=0)
    limit = config["max_local_bytes"]
    # Permitir liberar una copia si el uso ya excede el límite y no habrá crecimiento.
    if used + growth + temporary + SPACE_MARGIN > limit and not (releasing and growth == 0):
        raise SyncError(
            f"La operación supera el límite local de {format_bytes(limit)} "
            f"(uso {format_bytes(used)}, crecimiento estimado {format_bytes(growth)}, "
            f"{format_bytes(temporary)} temporales). Libera proyectos con deactivate."
        )
    free = shutil.disk_usage(config["local_root"]).free
    if growth + temporary + SPACE_MARGIN > free:
        raise SyncError(f"Espacio libre insuficiente: {format_bytes(free)} disponibles.")


def format_bytes(size: int) -> str:
    return f"{size / 1_000_000_000:.2f} GB"


def validate_git_project(path: Path) -> None:
    git_path = path / ".git"
    if not path.is_dir():
        raise SyncError(f"No existe la carpeta del proyecto en el disco externo: {path}")
    if git_path.is_file():
        raise SyncError(
            f"{path} parece ser un worktree Git enlazado (.git es archivo). Esta versión requiere un clon/repositorio con .git como directorio."
        )
    if not git_path.is_dir():
        raise SyncError(f"El proyecto no parece ser un repositorio Git: {path}")


def unison_log_path(relative: str) -> Path:
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    safe_name = "-".join(Path(relative).parts).replace(" ", "_")
    return LOG_DIR / f"{safe_name}.log"


def run_unison(
    config: dict[str, Any],
    relative: str,
    external: Path,
    local: Path,
    *,
    first_sync: bool = False,
) -> int:
    locks = git_lockfiles(external) + git_lockfiles(local)
    if locks:
        raise SyncError(
            "Hay una operación Git activa o un lock pendiente; no sincronizo: "
            + ", ".join(str(item) for item in locks[:5])
        )
    # Una transferencia a la vez mantiene acotado el espacio temporal estimado.
    command = [config["unison_command"], "-ui", "text", "-batch", "-auto", "-confirmbigdel", "-maxthreads", "1"]
    if first_sync:
        command.append("-ignorearchives")
    command.extend(["-logfile", str(unison_log_path(relative)), str(external), str(local)])
    env = os.environ.copy()
    env["UNISON"] = str(CONFIG_DIR / "unison")
    env["UNISONLOCALHOSTNAME"] = "rafex-project-sync-macos"
    Path(env["UNISON"]).mkdir(parents=True, exist_ok=True)
    print(f"Unison: {external} <-> {local}")
    try:
        result = subprocess.run(command, env=env, check=False)
    except FileNotFoundError as exc:
        raise SyncError(f"No encontré Unison ({config['unison_command']}). Instálalo y verifica PATH.") from exc
    if result.returncode == 1:
        print(f"Conflictos o archivos omitidos en {relative}; revisa la salida y {unison_log_path(relative)}.", file=sys.stderr)
    elif result.returncode not in (0, 1):
        print(f"Unison terminó con código {result.returncode} para {relative}.", file=sys.stderr)
    return result.returncode


def sync_one(
    connection: sqlite3.Connection,
    config: dict[str, Any],
    relative: str,
    *,
    activation: bool = False,
    releasing: bool = False,
) -> bool:
    require_external_mounted(config)
    row = get_project(connection, relative)
    external = safe_project_path(config["external_root"], relative, must_exist=True)
    validate_git_project(external)
    local = safe_project_path(config["local_root"], relative, must_exist=False)
    if local.exists() and local.is_symlink():
        raise SyncError(f"La copia local no puede ser un enlace simbólico: {local}")

    first_sync = False
    if activation and row["state"] == "inactive":
        if local.exists() and any(local.iterdir()):
            raise SyncError(f"La ruta local ya existe y contiene archivos; no la sobreescribo: {local}")
        check_capacity(config, [(external, local)])
        local.mkdir(parents=True, exist_ok=True)
        first_sync = True
        set_project_state(connection, relative, "activating")
    elif activation and row["state"] == "evicting":
        raise SyncError(f"El proyecto {relative} está en proceso de liberación; ejecuta deactivate para completar.")
    elif activation and row["state"] == "active":
        if not local.is_dir():
            raise SyncError(f"El proyecto figura activo pero falta su copia local: {local}")
    elif not activation and row["state"] != "active":
        return False

    if not local.exists():
        raise SyncError(f"No existe la copia local del proyecto: {local}")
    if not local.is_dir():
        raise SyncError(f"La ruta local no es un directorio: {local}")
    if not first_sync:
        check_capacity(config, [(external, local)], releasing=releasing)
    code = run_unison(config, relative, external, local, first_sync=first_sync)
    if code == 0:
        set_project_state(connection, relative, "active", synced=True)
        print(f"Sincronizado: {relative}")
        return True
    failure_state = "activating" if activation and row["state"] in ("inactive", "activating") else row["state"]
    set_project_state(connection, relative, failure_state, error=f"Unison exit {code}")
    return False


def cmd_init(args: argparse.Namespace) -> int:
    require_macos()
    if CONFIG_PATH.exists():
        raise SyncError(f"Ya existe {CONFIG_PATH}; no la sobrescribo.")
    external = expand_path(args.external_root)
    local = expand_path(args.local_root)
    link = expand_path(args.repository_link)
    if not external.is_dir():
        raise SyncError(f"El directorio externo no está montado o no existe: {external}")
    mount, volume_uuid = volume_details(external)
    unison = shutil.which(args.unison)
    if not unison:
        raise SyncError(f"No encontré Unison ({args.unison}); instálalo o pasa --unison con la ruta completa.")
    local.mkdir(parents=True, exist_ok=True)
    data = {
        "external_root": str(external),
        "local_root": str(local),
        "repository_link": str(link),
        "volume_mount": str(mount),
        "volume_uuid": volume_uuid,
        "unison_command": unison,
    }
    write_config(CONFIG_PATH, data)
    connect_db().close()
    print(f"Configuración creada: {CONFIG_PATH}")
    print(f"Volumen {volume_uuid} en {mount}; proyectos locales en {local}.")
    if args.link_local:
        switch_repository_link(link, local, external)
    else:
        print(f"Enlace actual sin cambios. Para apuntar {link} a la copia local: project-sync link-local")
    return 0


def switch_repository_link(link: Path, local: Path, external: Path) -> None:
    if link.is_symlink():
        target = link.resolve(strict=False)
        if target == local.resolve(strict=False):
            print(f"El enlace ya apunta a {local}.")
            return
        if target != external.resolve(strict=False):
            raise SyncError(f"No reemplazo un enlace inesperado: {link} -> {target}")
        link.unlink()
    elif link.exists():
        raise SyncError(f"No reemplazo una ruta existente que no es symlink: {link}")
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to(local, target_is_directory=True)
    print(f"Enlace configurado: {link} -> {local}")


def cmd_link_local(_: argparse.Namespace) -> int:
    config = load_config()
    switch_repository_link(config["repository_link"], config["local_root"], config["external_root"])
    return 0


def cmd_add(args: argparse.Namespace) -> int:
    require_macos()
    config = load_config()
    require_external_mounted(config)
    relative = validate_relative_path(args.project)
    external = safe_project_path(config["external_root"], relative, must_exist=True)
    validate_git_project(external)
    local = safe_project_path(config["local_root"], relative, must_exist=False)
    if local.exists():
        raise SyncError(f"Ya existe una ruta local para este proyecto; revísala antes de registrarlo: {local}")
    connection = connect_db()
    try:
        connection.execute(
            "INSERT INTO projects(relative_path,state,added_at,updated_at) VALUES(?,?,?,?)",
            (relative, "inactive", now_iso(), now_iso()),
        )
        connection.commit()
    except sqlite3.IntegrityError as exc:
        raise SyncError(f"El proyecto ya está registrado: {relative}") from exc
    finally:
        connection.close()
    print(f"Registrado (aún no copiado): {relative}")
    return 0


def cmd_activate(args: argparse.Namespace) -> int:
    require_macos()
    config = load_config()
    relative = validate_relative_path(args.project)
    connection = connect_db()
    try:
        with sync_lock():
            if sync_one(connection, config, relative, activation=True):
                return 0
            return 1
    finally:
        connection.close()


def finish_eviction(connection: sqlite3.Connection, config: dict[str, Any], relative: str) -> None:
    local = safe_project_path(config["local_root"], relative, must_exist=False)
    if local.is_symlink():
        raise SyncError(f"No borro una copia local que sea symlink: {local}")
    if local.exists():
        try:
            local.resolve(strict=True).relative_to(config["local_root"].resolve(strict=True))
        except ValueError as exc:
            raise SyncError(f"La copia sale de la raíz local permitida: {local}") from exc
        shutil.rmtree(local)
    set_project_state(connection, relative, "inactive", synced=True)
    print(f"Copia local liberada; la copia externa se conserva: {relative}")


def cmd_deactivate(args: argparse.Namespace) -> int:
    require_macos()
    config = load_config()
    relative = validate_relative_path(args.project)
    connection = connect_db()
    try:
        row = get_project(connection, relative)
        if row["state"] == "inactive":
            print(f"Ya está inactivo: {relative}")
            return 0
        if row["state"] == "evicting":
            require_external_mounted(config)
            with sync_lock():
                finish_eviction(connection, config, relative)
            return 0
        with sync_lock():
            if not sync_one(connection, config, relative, activation=True, releasing=True):
                return 1
            set_project_state(connection, relative, "evicting", synced=True)
            finish_eviction(connection, config, relative)
            return 0
    finally:
        connection.close()


def sync_active(connection: sqlite3.Connection, config: dict[str, Any], one: str | None = None) -> tuple[int, int]:
    require_external_mounted(config)
    rows = [get_project(connection, one)] if one else project_rows(connection, "active")
    if one and rows[0]["state"] != "active":
        raise SyncError(f"El proyecto no está activo ({rows[0]['state']}): {one}")
    successful = 0
    failed = 0
    for row in rows:
        if row["state"] != "active":
            print(f"Omitido ({row['state']}): {row['relative_path']}")
            continue
        try:
            if sync_one(connection, config, row["relative_path"]):
                successful += 1
            else:
                failed += 1
        except SyncError as exc:
            set_project_state(connection, row["relative_path"], row["state"], error=str(exc))
            print(f"Error en {row['relative_path']}: {exc}", file=sys.stderr)
            failed += 1
    print(f"Conciliación terminada: {successful} correcto(s), {failed} con error.")
    return successful, failed


def cmd_sync(args: argparse.Namespace) -> int:
    require_macos()
    config = load_config()
    connection = connect_db()
    try:
        with sync_lock():
            _, failed = sync_active(connection, config, validate_relative_path(args.project) if args.project else None)
            return 1 if failed else 0
    finally:
        connection.close()


def cmd_list(_: argparse.Namespace) -> int:
    connection = connect_db()
    try:
        rows = project_rows(connection)
        if not rows:
            print("No hay proyectos registrados.")
            return 0
        for row in rows:
            last_sync = row["last_sync"] or "nunca"
            suffix = f" — {row['last_error']}" if row["last_error"] else ""
            print(f"{row['state']:10} {row['relative_path']} (última sync: {last_sync}){suffix}")
        return 0
    finally:
        connection.close()


def discover_projects(root: Path) -> list[str]:
    """Buscar clones Git sin entrar en ellos ni seguir symlinks."""
    projects = []
    errors = []
    for directory, dirs, files in os.walk(root, followlinks=False, onerror=errors.append):
        current = Path(directory)
        if ".git" in dirs:
            if current != root:
                projects.append(current.relative_to(root).as_posix())
            dirs[:] = []
            continue
        # Los worktrees enlazados tienen .git como archivo y no son compatibles.
        if ".git" in files:
            dirs[:] = []
            continue
        dirs[:] = sorted(
            name for name in dirs
            if not name.startswith(".") and name not in {"node_modules", "__pycache__"}
            and not (current / name).is_symlink()
        )
    if errors:
        raise SyncError(f"No pude explorar todo el disco externo: {errors[0]}")
    return sorted(projects, key=str.casefold)


def select_projects(
    screen: Any, projects: list[str], states: dict[str, str], config: dict[str, Any], used: int
) -> list[str]:
    selected: set[str] = set()
    estimates: dict[str, tuple[int, int]] = {}
    query = ""
    cursor = offset = 0
    message = "Espacio: seleccionar · /: buscar · Enter: copiar · q: salir"
    body = heading = selected_attr = active_attr = notice = 0
    if curses.has_colors():
        try:
            curses.start_color()
            white = 15 if curses.COLORS >= 16 else curses.COLOR_WHITE
            cyan = 14 if curses.COLORS >= 16 else curses.COLOR_CYAN
            yellow = 11 if curses.COLORS >= 16 else curses.COLOR_YELLOW
            green = 10 if curses.COLORS >= 16 else curses.COLOR_GREEN
            curses.init_pair(1, white, curses.COLOR_BLACK)
            curses.init_pair(2, cyan, curses.COLOR_BLACK)
            curses.init_pair(3, curses.COLOR_BLACK, yellow)
            curses.init_pair(4, green, curses.COLOR_BLACK)
            curses.init_pair(5, yellow, curses.COLOR_BLACK)
            body = curses.color_pair(1)
            heading = curses.color_pair(2)
            selected_attr = curses.color_pair(3)
            active_attr = curses.color_pair(4)
            notice = curses.color_pair(5)
            screen.bkgd(" ", body)
        except curses.error:
            body = heading = selected_attr = active_attr = notice = 0
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    screen.keypad(True)

    def put(y: int, x: int, text: str, attr: int = 0) -> None:
        height, width = screen.getmaxyx()
        if 0 <= y < height and 0 <= x < width - 1:
            try:
                screen.addnstr(y, x, text, width - x - 1, attr or body)
            except curses.error:
                pass

    while True:
        screen.erase()
        height, width = screen.getmaxyx()
        if height < 9 or width < 30:
            put(0, 0, "Amplía la terminal o pulsa q.")
            screen.refresh()
            if screen.get_wch() == "q":
                return []
            continue
        visible = [p for p in projects if query.casefold() in p.casefold()]
        cursor = min(cursor, max(0, len(visible) - 1))
        page = height - 6
        offset = min(offset, cursor)
        if cursor >= offset + page:
            offset = cursor - page + 1
        growth = sum(estimates[p][0] for p in selected)
        temporary = max((estimates[p][1] for p in selected), default=0)
        put(0, 0, "Project Sync | seleccionar proyectos", heading | curses.A_BOLD)
        put(1, 0, f"Uso: {format_bytes(used)} / {format_bytes(config['max_local_bytes'])}  + {format_bytes(growth)} seleccionados")
        put(2, 0, f"Búsqueda: {query or '(todos)'}  |  {len(selected)} seleccionado(s)")
        for index, project in enumerate(visible[offset:offset + page]):
            absolute_index = offset + index
            state = states.get(project, "nuevo")
            mark = "x" if project in selected else " "
            size = f" {format_bytes(estimates[project][0])}" if project in estimates else ""
            attr = (selected_attr or curses.A_REVERSE) | curses.A_BOLD if absolute_index == cursor else (
                active_attr if state == "active" else body
            )
            if project in selected and absolute_index != cursor:
                attr |= curses.A_BOLD
            put(index + 3, 0, f"[{mark}] {project} ({state}){size}", attr)
        if not visible:
            put(3, 0, "No hay proyectos que coincidan.")
        put(height - 2, 0, message, notice or curses.A_BOLD)
        put(height - 1, 0, f"Temporal estimado: {format_bytes(temporary)}")
        screen.refresh()
        key = screen.get_wch()
        if key == "q" or key == "\x1b":
            return []
        if key in (curses.KEY_UP, "k"):
            cursor = max(0, cursor - 1)
        elif key in (curses.KEY_DOWN, "j"):
            cursor = min(max(0, len(visible) - 1), cursor + 1)
        elif key == "/":
            curses.echo()
            try:
                screen.move(height - 2, 0)
                screen.clrtoeol()
                put(height - 2, 0, "Buscar: ")
                query = screen.getstr(height - 2, 8, max(1, width - 10)).decode(errors="replace")
            finally:
                curses.noecho()
            cursor = offset = 0
        elif key == " " and visible:
            project = visible[cursor]
            if states.get(project) in ("active", "evicting"):
                message = "El proyecto ya está activo o liberándose."
                continue
            if project in selected:
                selected.remove(project)
                message = "Selección retirada."
                continue
            if project not in estimates:
                put(height - 2, 0, "Calculando tamaño…")
                screen.refresh()
                try:
                    estimates[project] = transfer_estimate(
                        config["external_root"] / project, config["local_root"] / project, local_block_size(config)
                    )
                except SyncError as exc:
                    message = str(exc)
                    continue
            proposed = selected | {project}
            growth = sum(estimates[p][0] for p in proposed)
            temporary = max(estimates[p][1] for p in proposed)
            free = shutil.disk_usage(config["local_root"]).free
            if used + growth + temporary + SPACE_MARGIN > config["max_local_bytes"] or growth + temporary + SPACE_MARGIN > free:
                message = "No cabe dentro del límite de 60 GB o del espacio libre."
            else:
                selected.add(project)
                message = "Seleccionado. Enter para confirmar la copia."
        elif key in ("\n", "\r", curses.KEY_ENTER) and selected:
            put(height - 2, 0, f"¿Copiar {len(selected)} proyecto(s)? [y/N] ", curses.A_BOLD)
            screen.refresh()
            if screen.get_wch() in ("y", "Y", "s", "S"):
                return sorted(selected)
            message = "Copia cancelada; puedes ajustar la selección."


def cmd_tui(_: argparse.Namespace) -> int:
    require_macos()
    config = load_config()
    require_external_mounted(config)
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SyncError("La TUI requiere una terminal interactiva.")
    print("Explorando repositorios del disco externo…", flush=True)
    projects = discover_projects(config["external_root"])
    if not projects:
        raise SyncError("No encontré repositorios Git con .git como directorio.")
    connection = connect_db()
    try:
        states = {row["relative_path"]: row["state"] for row in project_rows(connection)}
        selected = curses.wrapper(select_projects, projects, states, config, local_usage(config))
        if not selected:
            print("Sin cambios.")
            return 0
        with sync_lock():
            require_external_mounted(config)
            pairs = [(config["external_root"] / p, config["local_root"] / p) for p in selected]
            check_capacity(config, pairs)
            failed = 0
            for project in selected:
                try:
                    external = safe_project_path(config["external_root"], project, must_exist=True)
                    validate_git_project(external)
                    connection.execute(
                        "INSERT OR IGNORE INTO projects(relative_path,state,added_at,updated_at) VALUES(?,?,?,?)",
                        (project, "inactive", now_iso(), now_iso()),
                    )
                    connection.commit()
                    if not sync_one(connection, config, project, activation=True):
                        failed += 1
                except SyncError as exc:
                    print(f"Error en {project}: {exc}", file=sys.stderr)
                    failed += 1
            return 1 if failed else 0
    finally:
        connection.close()


def cmd_status(_: argparse.Namespace) -> int:
    config = load_config()
    print(f"Configuración: {CONFIG_PATH}")
    print(f"Disco esperado: {config['volume_mount']} ({config['volume_uuid']})")
    print(f"Disco montado: {'sí' if current_volume_matches(config) else 'no'}")
    print(f"Proyectos locales: {config['local_root']}")
    print(f"Enlace: {config['repository_link']}")
    return cmd_list(argparse.Namespace())


def cmd_watch_once(_: argparse.Namespace) -> int:
    require_macos()
    time.sleep(2)
    config = load_config()
    connection = connect_db()
    try:
        if not current_volume_matches(config):
            return 0
        with sync_lock():
            _, failed = sync_active(connection, config)
        if failed == 0:
            print("Sincronización automática al montar completada.")
            return 0
        print("La sincronización automática tuvo errores; revisa el log y ejecuta project-sync sync tras resolverlos.", file=sys.stderr)
        return 1
    finally:
        connection.close()


def install_agent() -> None:
    if not CONFIG_PATH.is_file():
        raise SyncError("Inicializa primero el gestor con `project-sync init`.")
    if not INSTALLED_SCRIPT.is_file():
        raise SyncError(f"Primero instala el ejecutable local: {INSTALLED_SCRIPT}")
    launchd_dir = LAUNCH_AGENT_PATH.parent
    launchd_dir.mkdir(parents=True, exist_ok=True)
    plist = {
        "Label": LAUNCH_AGENT_LABEL,
        "ProgramArguments": [sys.executable, str(INSTALLED_SCRIPT), "watch-once"],
        "RunAtLoad": True,
        "WatchPaths": ["/Volumes"],
        "StandardOutPath": str(LOG_DIR / "launch-agent.log"),
        "StandardErrorPath": str(LOG_DIR / "launch-agent-error.log"),
    }
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=launchd_dir, delete=False) as tmp:
        plistlib.dump(plist, tmp)
        temporary = Path(tmp.name)
    os.replace(temporary, LAUNCH_AGENT_PATH)
    uid = os.getuid()
    subprocess.run(["/bin/launchctl", "bootout", f"gui/{uid}", str(LAUNCH_AGENT_PATH)], check=False, capture_output=True)
    result = subprocess.run(
        ["/bin/launchctl", "bootstrap", f"gui/{uid}", str(LAUNCH_AGENT_PATH)], check=False, capture_output=True, text=True
    )
    if result.returncode != 0 and "already bootstrapped" not in result.stderr.lower():
        raise SyncError(f"No se pudo iniciar LaunchAgent: {result.stderr.strip()}")
    subprocess.run(["/bin/launchctl", "kickstart", "-k", f"gui/{uid}/{LAUNCH_AGENT_LABEL}"], check=False, capture_output=True)
    print(f"LaunchAgent instalado: {LAUNCH_AGENT_PATH}")


def cmd_install(args: argparse.Namespace) -> int:
    require_macos()
    APP_SUPPORT.mkdir(parents=True, exist_ok=True)
    if CONFIG_PATH.is_file():
        try:
            contents = CONFIG_PATH.read_text(encoding="utf-8")
            parsed = tomllib.loads(contents)
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise SyncError(f"No pude actualizar {CONFIG_PATH}: {exc}") from exc
        if "limits" not in parsed:
            temporary = CONFIG_PATH.with_suffix(".toml.tmp")
            temporary.write_text(contents.rstrip() + f"\n\n[limits]\nmax_local_bytes = {MAX_PROJECT_BYTES}\n", encoding="utf-8")
            temporary.chmod(0o600)
            os.replace(temporary, CONFIG_PATH)
    source = Path(__file__).resolve()
    if source != INSTALLED_SCRIPT.resolve(strict=False):
        with tempfile.NamedTemporaryFile(dir=APP_SUPPORT, delete=False) as tmp:
            temporary = Path(tmp.name)
        try:
            shutil.copy2(source, temporary)
            temporary.chmod(0o755)
            os.replace(temporary, INSTALLED_SCRIPT)
        finally:
            temporary.unlink(missing_ok=True)
    INSTALLED_SCRIPT.chmod(0o755)
    CLI_PATH.parent.mkdir(parents=True, exist_ok=True)
    if CLI_PATH.is_symlink() and CLI_PATH.resolve(strict=False) == INSTALLED_SCRIPT.resolve(strict=False):
        pass
    elif CLI_PATH.exists() or CLI_PATH.is_symlink():
        raise SyncError(f"No reemplazo un comando existente: {CLI_PATH}")
    else:
        CLI_PATH.symlink_to(INSTALLED_SCRIPT)
    print(f"Script instalado: {INSTALLED_SCRIPT}")
    print(f"Comando: {CLI_PATH} (agrega ~/.local/bin a PATH si hace falta)")
    if args.agent:
        install_agent()
    return 0


def cmd_uninstall_agent(_: argparse.Namespace) -> int:
    if not LAUNCH_AGENT_PATH.exists():
        print("LaunchAgent no instalado.")
        return 0
    uid = os.getuid()
    subprocess.run(["/bin/launchctl", "bootout", f"gui/{uid}", str(LAUNCH_AGENT_PATH)], check=False, capture_output=True)
    LAUNCH_AGENT_PATH.unlink(missing_ok=True)
    print("LaunchAgent eliminado.")
    return 0


def add_command(subparsers: Any, name: str, help_text: str, handler: Any) -> argparse.ArgumentParser:
    parser = subparsers.add_parser(name, help=help_text)
    parser.set_defaults(handler=handler)
    return parser


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Selecciona proyectos locales y concílialos con Unison en macOS.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init = add_command(subparsers, "init", "Crear configuración TOML y base SQLite.", cmd_init)
    init.add_argument("--external-root", default="/Volumes/apfs_ext_1tb/repository")
    init.add_argument("--local-root", default="~/Developer")
    init.add_argument("--repository-link", default="~/repository")
    init.add_argument("--unison", default="unison")
    init.add_argument("--link-local", action="store_true", help="Apuntar ~/repository a ~/Developer si hoy apunta al disco externo.")

    add = add_command(subparsers, "add", "Registrar un proyecto externo.", cmd_add)
    add.add_argument("project", help="Ruta relativa dentro de repository, por ejemplo github/rafex/proyecto")
    activate = add_command(subparsers, "activate", "Copiar/conciliar un proyecto en el disco local.", cmd_activate)
    activate.add_argument("project")
    deactivate = add_command(subparsers, "deactivate", "Conciliar y liberar la copia local.", cmd_deactivate)
    deactivate.add_argument("project")
    sync = add_command(subparsers, "sync", "Conciliar proyectos activos.", cmd_sync)
    sync.add_argument("project", nargs="?", help="Limitar a un proyecto activo")
    add_command(subparsers, "link-local", "Apuntar ~/repository al árbol local configurado.", cmd_link_local)
    add_command(subparsers, "list", "Listar proyectos y su estado.", cmd_list)
    add_command(subparsers, "tui", "Seleccionar proyectos del disco en una interfaz interactiva.", cmd_tui)
    add_command(subparsers, "status", "Mostrar configuración y estado.", cmd_status)
    add_command(subparsers, "watch-once", "Uso interno: conciliar al detectar montaje.", cmd_watch_once)
    install = add_command(subparsers, "install", "Instalar CLI local y opcionalmente el agente de montaje.", cmd_install)
    install.add_argument("--agent", action="store_true", help="Instalar LaunchAgent que observa los montajes en /Volumes.")
    add_command(subparsers, "uninstall-agent", "Desinstalar el LaunchAgent.", cmd_uninstall_agent)
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return int(args.handler(args))
    except SyncError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    except (OSError, sqlite3.Error) as exc:
        print(f"Error del sistema o de la base de datos: {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("Cancelado.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
