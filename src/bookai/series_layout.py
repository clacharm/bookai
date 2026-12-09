"""Rangement des séries sur disque : un dossier par série (specification_series.md § 11).

Toute série a son dossier, dans le dossier de regroupement de ses projets (``Mes_Livres/`` ou
``Pedagogie/<niveau>/<diplôme>/``) : projets séparés (un dépôt par tome), projet multi-volume
(un dépôt) ou les deux. Le nom du dossier vient de ``[library] series_dir`` (déclaré par un
volume, il vaut pour toute la série), sinon du nom de la série.

Un dossier de série porte un marqueur (``.bookai-serie``, nom de la série) écrit au rangement :
il reste reconnu après un changement de nom de la série.
"""

from __future__ import annotations

import logging
import os
import re
import shutil
import subprocess
import unicodedata
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from bookai import gitops
from bookai.config import BookaiConfig, load_book_toml
from bookai.errors import BookaiError
from bookai.titles import series_name

logger = logging.getLogger(__name__)

MARKER = ".bookai-serie"
_SKIPPED_DIRS = {".git", "node_modules"}


@dataclass(frozen=True)
class LayoutIssue:
    level: str  # « erreur » ou « avertissement »
    series: str
    message: str


@dataclass(frozen=True)
class Move:
    series: str
    source: Path
    target: Path


@dataclass
class Plan:
    root: Path
    moves: list[Move] = field(default_factory=list)
    issues: list[LayoutIssue] = field(default_factory=list)
    folders: set[str] = field(default_factory=set)  # noms des dossiers de série


@dataclass(frozen=True)
class MoveResult:
    move: Move
    success: bool
    message: str


def default_series_dir(name: str) -> str:
    """« Penser l'IA en matériel » → ``penser_l_ia_en_materiel``."""
    ascii_name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "_", ascii_name.lower()).strip("_") or "serie"


def project_series(cfg: BookaiConfig) -> str | None:
    """Série du projet : celle de ses tomes (multi-volume) ou ``[library] collection``."""
    if cfg.structure.mode == "multi-volume" and cfg.structure.volumes:
        return series_name(cfg)
    return cfg.library.collection


def is_series_folder(directory: Path, names: set[str] | frozenset[str] = frozenset()) -> bool:
    return (directory / MARKER).is_file() or directory.name in names


def series_folder_of(project_dir: Path, cfg: BookaiConfig) -> str | None:
    """Nom du dossier de série qui contient le projet, s'il y est rangé (marqueur ou nom attendu)."""
    series = project_series(cfg)
    if series is None:
        return None
    parent = project_dir.parent
    own = cfg.library.series_dir or default_series_dir(series)
    return parent.name if is_series_folder(parent, {own}) else None


def _members(root: Path) -> list[tuple[Path, str, str | None]]:
    from bookai.web.scanner import find_project_dirs

    out: list[tuple[Path, str, str | None]] = []
    for project_dir in find_project_dirs(root):
        try:
            cfg = load_book_toml(project_dir / "book.toml")
        except BookaiError:
            continue
        series = project_series(cfg)
        if series is not None:
            out.append((project_dir, series, cfg.library.series_dir))
    return out


def plan(root: Path) -> Plan:
    """Projets de série à déplacer dans leur dossier de série ; erreurs de ``series_dir``."""
    root = root.resolve()
    result = Plan(root)
    by_series: dict[str, list[tuple[Path, str | None]]] = defaultdict(list)
    for project_dir, series, declared in _members(root):
        by_series[series].append((project_dir, declared))
    dirs: dict[str, str] = {}
    for series, members in sorted(by_series.items()):
        declared_dirs = sorted({d for _, d in members if d is not None})
        if len(declared_dirs) > 1:
            result.issues.append(
                LayoutIssue("erreur", series, f"series_dir différents dans la série : {', '.join(declared_dirs)}")
            )
            result.folders.update(declared_dirs)
            continue
        dirs[series] = declared_dirs[0] if declared_dirs else default_series_dir(series)
    result.folders.update(dirs.values())
    for series, folder in dirs.items():
        for project_dir, _ in by_series[series]:
            parent = project_dir.parent
            group = parent.parent if parent != root and is_series_folder(parent, result.folders) else parent
            target = group / folder / project_dir.name
            if target != project_dir:
                result.moves.append(Move(series, project_dir, target))
    result.moves.sort(key=lambda m: m.source.as_posix())
    return result


def misplaced(root: Path) -> list[LayoutIssue]:
    """Contrôle pour ``bookai series check`` : projets mal rangés et ``series_dir`` en conflit."""
    p = plan(root)
    rel = p.root
    return [
        *p.issues,
        *(
            LayoutIssue(
                "avertissement",
                m.series,
                f"{m.source.relative_to(rel).as_posix()} : à ranger dans {m.target.relative_to(rel).as_posix()}",
            )
            for m in p.moves
        ),
    ]


# --- déplacement ----------------------------------------------------------------------------


def busy_processes(directory: Path) -> list[str]:
    """Processus dont le dossier courant est dans ``directory`` (« pid commande ») ; [] sans lsof."""
    lsof = shutil.which("lsof")
    if lsof is None:
        return []
    proc = subprocess.run(  # noqa: S603
        [lsof, "-a", "-d", "cwd", "-F", "pcn"], capture_output=True, text=True, timeout=60, check=False
    )
    base = str(directory.resolve())
    found: list[str] = []
    pid = cmd = ""
    for line in proc.stdout.splitlines():
        tag, value = line[:1], line[1:]
        if tag == "p":
            pid, cmd = value, ""
        elif tag == "c":
            cmd = value
        elif tag == "n" and (value == base or value.startswith(base + os.sep)) and pid != str(os.getpid()):
            found.append(f"{pid} {cmd}".strip())
    return found


def outgoing_links(project_dir: Path) -> list[tuple[str, str]]:
    """Liens symboliques relatifs qui sortent du projet : (chemin dans le projet, cible absolue)."""
    base = os.path.normpath(str(project_dir.resolve()))
    out: list[tuple[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = [d for d in dirnames if d not in _SKIPPED_DIRS]
        for name in [*dirnames, *filenames]:
            path = os.path.join(dirpath, name)
            if not os.path.islink(path):
                continue
            target = os.readlink(path)
            if os.path.isabs(target):
                continue
            absolute = os.path.normpath(os.path.join(dirpath, target))
            if os.path.commonpath([absolute, base]) != base:
                out.append((os.path.relpath(path, base), absolute))
    return sorted(out)


def relink(project_dir: Path, links: list[tuple[str, str]]) -> list[str]:
    """Recalcule les liens ``links`` (relevés avant déplacement) depuis le nouvel emplacement."""
    changed: list[str] = []
    for rel, absolute in links:
        link = project_dir / rel
        new = os.path.relpath(absolute, link.parent)
        if os.readlink(link) != new:
            link.unlink()
            link.symlink_to(new)
            changed.append(rel)
    return changed


def _commit_links(project_dir: Path, paths: list[str], folder: str) -> str:
    """Commite les seuls liens recalculés (les autres modifications restent en l'état)."""
    if not paths or not gitops.is_repo(project_dir):
        return ""
    tracked = gitops._git(project_dir, "ls-files", "--", *paths).stdout.split()  # noqa: SLF001
    if not tracked:
        return ""
    gitops._git(project_dir, "add", "--", *tracked)  # noqa: SLF001
    message = f"chore(series) : liens relatifs recalculés (rangement dans {folder}/)"
    gitops._git(project_dir, "commit", "-q", "-m", message, "--", *tracked)  # noqa: SLF001
    return gitops._git(project_dir, "rev-parse", "--short", "HEAD").stdout.strip()  # noqa: SLF001


def mark(folder: Path, series: str) -> None:
    marker = folder / MARKER
    if not marker.is_file() or marker.read_text(encoding="utf-8").strip() != series:
        marker.write_text(series + "\n", encoding="utf-8")


def remove_if_empty(folder: Path, root: Path, names: set[str] | frozenset[str] = frozenset()) -> bool:
    """Supprime un dossier de série vidé (il ne reste que son marqueur)."""
    if folder == root or not folder.is_dir() or not is_series_folder(folder, names):
        return False
    if any(child.name != MARKER for child in folder.iterdir()):
        return False
    (folder / MARKER).unlink(missing_ok=True)
    folder.rmdir()
    return True


def move_project(source: Path, target: Path, series: str, *, busy: Callable[[Path], list[str]]) -> str:
    """Déplace un projet, recalcule ses liens et les commite ; renvoie le compte rendu.

    Lève ``BookaiError`` si le déplacement est refusé (cible existante, projet occupé).
    """
    if target.exists():
        raise BookaiError(f"la cible existe déjà : {target}")
    users = busy(source)
    if users:
        raise BookaiError(f"dossier en cours d'utilisation par : {', '.join(users)}")
    links = outgoing_links(source)
    target.parent.mkdir(parents=True, exist_ok=True)
    mark(target.parent, series)
    source.rename(target)
    changed = relink(target, links)
    note = f"déplacé vers {target.parent.name}/{target.name}"
    if changed:
        note += f", {len(changed)} lien(s) recalculé(s)"
        try:
            sha = _commit_links(target, changed, target.parent.name)
            if sha:
                note += f", commit {sha}"
        except gitops.GitOpsError as exc:
            note += f" (commit impossible : {exc})"
    return note


def apply(p: Plan, *, busy: Callable[[Path], list[str]] = busy_processes) -> list[MoveResult]:
    """Exécute le plan, projet par projet (un refus n'arrête pas les autres)."""
    results: list[MoveResult] = []
    for m in p.moves:
        try:
            note = move_project(m.source, m.target, m.series, busy=busy)
        except (BookaiError, OSError) as exc:
            remove_if_empty(m.target.parent, p.root, p.folders)
            results.append(MoveResult(m, False, str(exc)))
            continue
        remove_if_empty(m.source.parent, p.root, p.folders)
        results.append(MoveResult(m, True, note))
    return results
