"""Scanne `books_root` pour lister les projets bookai."""

from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path

from bookai import gitops, progress
from bookai.config import BookaiConfig, load_book_toml
from bookai.git import git_branch, git_has_commits, git_status_porcelain
from bookai.series_layout import group_of, project_series
from bookai.titles import project_title
from bookai.web.models import (
    CompileInfo,
    GitInfo,
    ProgressInfo,
    ProjectDetail,
    ProjectSummary,
    TomeProgressInfo,
    TranslationInfo,
    VersionInfo,
    VolumeInfo,
)

logger = logging.getLogger(__name__)


# Séparateur des segments d'un slug imbriqué : `Pedagogie~robotique_but2` désigne
# `<books_root>/Pedagogie/robotique_but2`. `~` est sûr dans une URL et ne peut pas
# apparaître dans un slug créé par bookai (format `[a-z0-9_-]+`).
SLUG_SEP = "~"

# Profondeur maximale d'un projet sous books_root (1 = directement à la racine).
# Le cas le plus profond, Pedagogie/<niveau>/<diplôme>/<série>/<projet>, en fait 5.
MAX_DEPTH = 6


def _is_ignored(name: str) -> bool:
    """Dossiers jamais scannés : `_shared`, `_ressources`, cachés..."""
    return name.startswith(("_", "."))


is_ignored_name = _is_ignored


def slug_for(books_root: Path, project_dir: Path) -> str:
    """Slug d'un projet : chemin relatif à books_root, segments joints par `~`."""
    rel = project_dir.resolve().relative_to(books_root.resolve())
    return SLUG_SEP.join(rel.parts)


def _group_for(books_root: Path, project_dir: Path, cfg: BookaiConfig) -> str | None:
    """Dossier de regroupement (`Pedagogie`, `Pedagogie/Cours`) ou None à la racine.

    Les dossiers de série et de collection mère (`maths/algebre/…`) ne sont pas des
    regroupements : la bibliothèque regroupe déjà les volumes par série.
    """
    return group_of(books_root, project_dir, cfg)


def resolve_project_dir(books_root: Path, slug: str) -> Path | None:
    """Dossier du projet désigné par `slug`, ou None s'il est invalide ou introuvable.

    Point d'entrée unique de la résolution slug → dossier : refuse les segments
    vides, `.`/`..`, les dossiers ignorés, toute sortie de books_root (y compris
    par lien symbolique) et les dossiers situés à l'intérieur d'un autre projet.
    """
    parts = slug.split(SLUG_SEP)
    if not slug or len(parts) > MAX_DEPTH:
        return None
    for part in parts:
        if not part or part in (".", "..") or _is_ignored(part) or "/" in part or "\\" in part:
            return None
    root = books_root.resolve()
    project_dir = root.joinpath(*parts).resolve()
    try:
        rel = project_dir.relative_to(root)
    except ValueError:
        return None
    if not (project_dir / "book.toml").is_file():
        return None
    # Un book.toml dans un projet (tome, brouillon) n'est pas un projet distinct.
    for i in range(1, len(rel.parts)):
        if (root.joinpath(*rel.parts[:i]) / "book.toml").is_file():
            return None
    return project_dir


def _find_project_dirs(directory: Path, depth: int) -> list[Path]:
    """Dossiers de projets sous `directory`, sans descendre dans un projet."""
    found: list[Path] = []
    try:
        children = sorted(directory.iterdir())
    except OSError as exc:
        logger.warning("Lecture impossible %s : %s", directory, exc)
        return found
    for d in children:
        if _is_ignored(d.name) or d.is_symlink() or not d.is_dir():
            continue
        if (d / "book.toml").is_file():
            found.append(d)
        elif depth < MAX_DEPTH:
            found.extend(_find_project_dirs(d, depth + 1))
    return found


def find_project_dirs(books_root: Path) -> list[Path]:
    """Dossiers de tous les projets bookai sous `books_root` (cf. :func:`list_projects`)."""
    return _find_project_dirs(books_root, 1) if books_root.is_dir() else []


def list_projects(books_root: Path) -> list[ProjectSummary]:
    """Liste tous les projets bookai (dossiers contenant book.toml).

    Descend dans les dossiers de regroupement (ex. `Pedagogie/BUT/GEII/`) jusqu'à
    MAX_DEPTH niveaux. Ignore les dossiers `_*` et `.*` et ne descend jamais
    dans un projet. Trié par slug, sans tenir compte de la casse.
    """
    if not books_root.is_dir():
        return []

    def build(d: Path) -> ProjectSummary | None:
        try:
            return _build_summary(books_root, d)
        except Exception as exc:  # noqa: BLE001
            logger.warning("Skip %s : %s", d, exc)
            return None

    # Chaque résumé lance plusieurs commandes git : en parallèle (attente d'E/S).
    with ThreadPoolExecutor(max_workers=8) as pool:
        summaries = list(pool.map(build, _find_project_dirs(books_root, 1)))
    return sorted((s for s in summaries if s is not None), key=lambda p: p.slug.lower())


def _progress(project_dir: Path, cfg: BookaiConfig) -> ProgressInfo | None:
    """Avancement de la rédaction ; son échec ne masque pas le projet."""
    try:
        tomes = progress.project_progress(project_dir, cfg)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Avancement illisible %s : %s", project_dir, exc)
        return None
    shares = progress.shares(tomes)
    if not shares:
        return None
    infos = []
    for t in tomes:
        states = [c.statut for c in t.chapters]
        counts = {s: states.count(s) for s in progress.STATUSES}
        infos.append(TomeProgressInfo(tome=t.tome, declared=t.declared, problems=t.problems, **counts))
    return ProgressInfo(**shares, tomes=infos)


def _build_summary(books_root: Path, project_dir: Path) -> ProjectSummary:
    cfg = load_book_toml(project_dir / "book.toml")
    n_tex = sum(1 for _ in project_dir.rglob("*.tex"))
    git_dir = project_dir / ".git"
    branch = git_branch(project_dir) if git_dir.exists() else None
    dirty = 0
    if git_dir.exists():
        try:
            porcelain = git_status_porcelain(project_dir)
            dirty = sum(1 for line in porcelain.splitlines() if line.strip())
        except Exception:  # noqa: BLE001
            dirty = -1
    sync = gitops.sync_state(project_dir) if git_dir.exists() else gitops.SyncState()
    return ProjectSummary(
        slug=slug_for(books_root, project_dir),
        group=_group_for(books_root, project_dir, cfg),
        name=project_title(project_dir, cfg),
        type=cfg.project.type,
        language=cfg.project.language,
        n_tex=n_tex,
        n_volumes=len(cfg.structure.volumes),
        git_branch=branch,
        git_dirty=dirty,
        git_ahead=sync.ahead,
        git_behind=sync.behind,
        git_has_remote=sync.has_remote,
        collection=project_series(cfg),
        parent_collection=cfg.library.parent_collection or None,
        collection_rank=cfg.library.collection_rank,
        volume=cfg.library.volume,
        progress=_progress(project_dir, cfg),
    )


def get_project_detail(books_root: Path, slug: str) -> ProjectDetail | None:
    """Détail complet d'un projet. None si introuvable."""
    project_dir = resolve_project_dir(books_root, slug)
    if project_dir is None:
        return None
    cfg = load_book_toml(project_dir / "book.toml")
    # Volumes
    volumes: list[VolumeInfo] = []
    for vol_name in cfg.structure.volume_dirs:
        vol_path = project_dir / vol_name
        if vol_path.is_dir():
            n_v_tex = sum(1 for _ in vol_path.rglob("*.tex"))
            volumes.append(VolumeInfo(name=vol_name, tex_count=n_v_tex, present=True))
        else:
            volumes.append(VolumeInfo(name=vol_name, tex_count=0, present=False))

    # Git
    git_dir = project_dir / ".git"
    git_info = GitInfo(initialized=git_dir.exists())
    if git_dir.exists():
        git_info.branch = git_branch(project_dir)
        git_info.has_commits = git_has_commits(project_dir)
        sync = gitops.sync_state(project_dir)
        git_info.ahead, git_info.behind, git_info.has_remote = sync.ahead, sync.behind, sync.has_remote
        try:
            porcelain = git_status_porcelain(project_dir)
            git_info.n_modified = sum(1 for line in porcelain.splitlines() if line.strip())
        except Exception:  # noqa: BLE001
            pass

    # Compile info (dernier log dans reports/compilation/)
    compile_info = CompileInfo()
    compil_dir = project_dir / "reports" / "compilation"
    if compil_dir.is_dir():
        logs = sorted(compil_dir.glob("*.log"), key=lambda p: p.stat().st_mtime, reverse=True)
        if logs:
            compile_info.last_log = logs[0].name
            compile_info.last_modified = datetime.fromtimestamp(logs[0].stat().st_mtime, UTC)

    main_pdf = Path(cfg.latex.main).with_suffix(".pdf").as_posix()
    return ProjectDetail(
        slug=slug_for(books_root, project_dir),
        group=_group_for(books_root, project_dir, cfg),
        root=str(project_dir),
        name=project_title(project_dir, cfg),
        type=cfg.project.type,
        language=cfg.project.language,
        main=cfg.latex.main,
        mode=cfg.structure.mode,
        volumes=volumes,
        git=git_info,
        n_tex=sum(1 for _ in project_dir.rglob("*.tex")),
        compile=compile_info,
        book_toml_raw=(project_dir / "book.toml").read_text(encoding="utf-8"),
        documents_enabled=cfg.documents is not None,
        versions=[VersionInfo(name=v.name, label=v.label or v.name) for v in cfg.latex.versions],
        progress=_progress(project_dir, cfg),
        pdf=main_pdf if (project_dir / main_pdf).is_file() else None,
        translations=[
            TranslationInfo(
                lang=t.lang,
                main=t.main,
                pdf=t.pdf,
                pdf_exists=bool(t.pdf) and (project_dir / (t.pdf or "")).is_file(),
                models=t.models,
                updated=t.updated,
                translated=t.translated,
                total=t.total,
            )
            for t in cfg.translations
        ],
    )
