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
    parent: str | None = None  # collection mère (sous-collection)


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


def _own_folders(cfg: BookaiConfig) -> set[str]:
    """Noms attendus du dossier de série et du dossier de la collection mère du projet."""
    series = project_series(cfg)
    if series is None:
        return set()
    names = {cfg.library.series_dir or default_series_dir(series)}
    if cfg.library.parent_collection:
        names.add(cfg.library.parent_dir or default_series_dir(cfg.library.parent_collection))
    return names


def _climb(project_dir: Path, root: Path, names: set[str] | frozenset[str]) -> Path:
    """Dossier de regroupement : on remonte au-dessus des dossiers de série (deux au plus)."""
    group = project_dir.parent
    for _ in range(2):
        if group == root or not is_series_folder(group, names):
            break
        group = group.parent
    return group


def series_folder_of(project_dir: Path, cfg: BookaiConfig) -> str | None:
    """Nom du dossier de série qui contient le projet, s'il y est rangé (marqueur ou nom attendu)."""
    if project_series(cfg) is None:
        return None
    parent = project_dir.parent
    return parent.name if is_series_folder(parent, _own_folders(cfg)) else None


def group_of(root: Path, project_dir: Path, cfg: BookaiConfig) -> str | None:
    """Dossier de regroupement du projet (``Pedagogie/BUT/GEII``), dossiers de série exclus ; None à la racine."""
    root, project_dir = root.resolve(), project_dir.resolve()
    names = _own_folders(cfg) if project_series(cfg) is not None else set()
    group = _climb(project_dir, root, names) if names else project_dir.parent
    rel = group.relative_to(root)
    return rel.as_posix() if rel.parts else None


@dataclass(frozen=True)
class Member:
    project_dir: Path
    series: str
    series_dir: str | None
    parent: str | None
    parent_dir: str | None
    collection_rank: int | None = None


def _members(root: Path) -> list[Member]:
    from bookai.web.scanner import find_project_dirs

    out: list[Member] = []
    for project_dir in find_project_dirs(root):
        try:
            cfg = load_book_toml(project_dir / "book.toml")
        except BookaiError:
            continue
        series = project_series(cfg)
        if series is not None:
            lib = cfg.library
            out.append(
                Member(
                    project_dir,
                    series,
                    lib.series_dir,
                    lib.parent_collection or None,
                    lib.parent_dir,
                    lib.collection_rank,
                )
            )
    return out


def _single(values: set[str], what: str, owner: str, issues: list[LayoutIssue]) -> tuple[bool, str | None]:
    """(True, valeur commune ou None) ; (False, None) et une erreur (« what : a, b ») si elles diffèrent."""
    if len(values) > 1:
        issues.append(LayoutIssue("erreur", owner, f"{what} : {', '.join(sorted(values))}"))
        return False, None
    return True, next(iter(values), None)


def folder_names(members: list[Member]) -> tuple[dict[str, str], dict[str, str], list[LayoutIssue]]:
    """Dossier de chaque série, dossier de chaque collection mère, erreurs de déclaration."""
    issues: list[LayoutIssue] = []
    by_series: dict[str, list[Member]] = defaultdict(list)
    by_parent: dict[str, list[Member]] = defaultdict(list)
    for m in members:
        by_series[m.series].append(m)
        if m.parent:
            by_parent[m.parent].append(m)
    parent_dirs: dict[str, str] = {}
    for parent, ms in sorted(by_parent.items()):
        dirs = {m.parent_dir for m in ms if m.parent_dir}
        ok, found = _single(dirs, "parent_dir différents dans la collection", parent, issues)
        if ok:
            parent_dirs[parent] = found or default_series_dir(parent)
    series_dirs: dict[str, str] = {}
    for series, ms in sorted(by_series.items()):
        dirs = {m.series_dir for m in ms if m.series_dir}
        ok, found = _single(dirs, "series_dir différents dans la série", series, issues)
        same_parent, _ = _single({m.parent for m in ms if m.parent}, "collections mères différentes", series, issues)
        ranks = {str(m.collection_rank) for m in ms if m.collection_rank is not None}
        _single(
            ranks, "collection_rank différents dans la sous-collection", series, issues
        )  # ne bloque pas le rangement
        if not (ok and same_parent):
            continue
        series_dirs[series] = found or default_series_dir(series)
    return series_dirs, parent_dirs, issues


def plan(root: Path) -> Plan:
    """Projets de série à déplacer dans leur dossier de série ; erreurs de déclaration."""
    root = root.resolve()
    result = Plan(root)
    members = _members(root)
    series_dirs, parent_dirs, result.issues = folder_names(members)
    result.folders.update(series_dirs.values(), parent_dirs.values())
    result.folders.update(m.series_dir for m in members if m.series_dir)
    result.folders.update(m.parent_dir for m in members if m.parent_dir)
    for m in members:
        folder = series_dirs.get(m.series)
        if folder is None or (m.parent and m.parent not in parent_dirs):
            continue
        group = _climb(m.project_dir, root, result.folders)
        base = group / parent_dirs[m.parent] if m.parent else group
        target = base / folder / m.project_dir.name
        if target != m.project_dir:
            result.moves.append(Move(m.series, m.project_dir, target, m.parent))
    result.moves.sort(key=lambda mv: mv.source.as_posix())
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


def _is_style_link(path: Path) -> bool:
    return path.is_symlink() and "/styles/" in os.readlink(path).replace(os.sep, "/")


def _commit_links(project_dir: Path, paths: list[str], folder: str) -> str:
    """Commite les seuls liens recalculés (les autres modifications restent en l'état)."""
    if not paths or not gitops.is_repo(project_dir):
        return ""
    tracked = gitops._git(project_dir, "ls-files", "--", *paths).stdout.split()  # noqa: SLF001
    tracked += [p for p in paths if p not in tracked and _is_style_link(project_dir / p)]  # nouveaux liens de style
    if not tracked:
        return ""
    gitops._git(project_dir, "add", "-A", "--", *tracked)  # noqa: SLF001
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


def move_project(
    source: Path, target: Path, series: str, *, busy: Callable[[Path], list[str]], parent: str | None = None
) -> str:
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
    if parent:
        mark(target.parent.parent, parent)
    source.rename(target)
    changed = relink(target, links)
    from bookai.styles import ensure_links_quietly

    changed += [p for p in ensure_links_quietly(target) if p not in changed]  # styles de la nouvelle collection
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
            note = move_project(m.source, m.target, m.series, busy=busy, parent=m.parent)
        except (BookaiError, OSError) as exc:
            if remove_if_empty(m.target.parent, p.root, p.folders):
                remove_if_empty(m.target.parent.parent, p.root, p.folders)
            results.append(MoveResult(m, False, str(exc)))
            continue
        if remove_if_empty(m.source.parent, p.root, p.folders):
            remove_if_empty(m.source.parent.parent, p.root, p.folders)
        results.append(MoveResult(m, True, note))
    return results
