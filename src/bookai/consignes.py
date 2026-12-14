"""Consignes en cascade (specification_series.md § 13).

Chaque niveau a son dossier ``specs/`` et s'ajoute aux précédents :

1. commun : ``_shared/specification_*.md`` ;
2. collection mère : ``<collection>/specs/`` (dossier de série, versionné par le socle) ;
3. collection ou sous-collection : ``<série>/specs/`` ;
4. livre : ``<projet>/specs/`` ;
5. tome (projet multi-volume) : ``<projet>/<tome>/specs/``.

Les agents (Claude, Codex) trouvent la liste dans une section générée de ``AGENTS.md``
(``CLAUDE.md`` l'importe) ; ``bookai consignes`` la donne aussi, ou assemble le texte.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from bookai.config import BookaiConfig, load_book_toml
from bookai.errors import BookaiError
from bookai.series_layout import default_series_dir, is_series_folder, project_series, series_folder_of

SPECS = "specs"
AGENT_BEGIN = "<!-- bookai:consignes — section générée par `bookai consignes --agents`, ne pas modifier -->"
AGENT_END = "<!-- /bookai:consignes -->"


@dataclass(frozen=True)
class Level:
    kind: str  # commun | collection | sous-collection | livre | tome
    label: str
    directory: Path
    files: list[Path] = field(default_factory=list)


def _md_files(directory: Path) -> list[Path]:
    if not directory.is_dir():
        return []
    return sorted(
        (p for p in directory.rglob("*.md") if p.is_file() and not any(s.startswith(".") for s in p.parts)),
        key=lambda p: p.relative_to(directory).as_posix(),
    )


def shared_files(root: Path) -> list[Path]:
    """Spécifications communes (les modèles ``modele_*`` ne sont pas des consignes)."""
    shared = root / "_shared"
    return sorted(shared.glob("specification_*.md")) if shared.is_dir() else []


def collection_dirs(root: Path, project_dir: Path, cfg: BookaiConfig) -> list[tuple[str, str, Path]]:
    """(genre, nom, dossier) des collections qui contiennent le projet, de la plus large à la plus proche."""
    series = project_series(cfg)
    if series is None or series_folder_of(project_dir, cfg) is None:
        return []
    folder = project_dir.parent
    parent = cfg.library.parent_collection
    if parent:
        grand = folder.parent
        own = {cfg.library.parent_dir or default_series_dir(parent)}
        if grand != root and is_series_folder(grand, own):
            return [("collection", parent, grand), ("sous-collection", series, folder)]
    return [("collection", series, folder)]


def levels(root: Path, project_dir: Path, tome: str | None = None) -> list[Level]:
    """Niveaux de consignes d'un livre (et d'un de ses tomes), du plus général au plus particulier."""
    root, project_dir = root.resolve(), project_dir.resolve()
    cfg = load_book_toml(project_dir / "book.toml")
    out = [Level("commun", "Commun (_shared)", root / "_shared", shared_files(root))]
    for kind, name, folder in collection_dirs(root, project_dir, cfg):
        out.append(Level(kind, f"{kind.capitalize()} {name}", folder / SPECS, _md_files(folder / SPECS)))
    out.append(Level("livre", "Livre", project_dir / SPECS, _md_files(project_dir / SPECS)))
    if tome:
        out.append(Level("tome", f"Tome {tome}", project_dir / tome / SPECS, _md_files(project_dir / tome / SPECS)))
    return out


def _books_root(start: Path) -> Path:
    for ancestor in [start, *start.parents]:
        if (ancestor / "_shared").is_dir():
            return ancestor
    raise BookaiError(f"aucune racine des livres (dossier _shared) au-dessus de {start}")


def locate(path: Path) -> tuple[Path, Path, str | None]:
    """(racine des livres, projet, tome ou None) pour un dossier quelconque d'un livre."""
    path = path.resolve()
    root = _books_root(path)
    candidates = [d for d in [path, *path.parents] if d != root and d.is_relative_to(root)]
    projects = [d for d in candidates if (d / "book.toml").is_file()]
    if not projects:
        raise BookaiError(f"{path} n'est dans aucun livre (book.toml)")
    project_dir = projects[-1]  # le plus haut : un book.toml de tome n'est pas un projet
    cfg = load_book_toml(project_dir / "book.toml")
    tome = None
    if path != project_dir and cfg.structure.mode == "multi-volume":
        first = path.relative_to(project_dir).parts[0]
        tome = first if first in cfg.structure.volume_dirs else None
    return root, project_dir, tome


def assemble(root: Path, lvls: list[Level]) -> str:
    """Texte de toutes les consignes, niveau par niveau (chaque niveau s'ajoute aux précédents)."""
    root = root.resolve()
    parts = ["# Consignes applicables", "", "Assemblées par `bookai consignes --contenu` ; chaque niveau s'ajoute aux"]
    parts += ["précédents (du plus général au plus particulier).", ""]
    for lv in lvls:
        if not lv.files:
            continue
        parts += [f"## {lv.label}", ""]
        for f in lv.files:
            parts += [f"### {f.resolve().relative_to(root).as_posix()}", ""]
            parts += [f.read_text(encoding="utf-8", errors="replace").rstrip(), ""]
    return "\n".join(parts).rstrip() + "\n"


# --- fichiers d'agent -----------------------------------------------------------------------


def _rel(target: Path, start: Path) -> str:
    return os.path.relpath(target, start).replace(os.sep, "/")


def agent_section(root: Path, project_dir: Path) -> str | None:
    """Section des consignes héritées et des fichiers de reprise ; None si le livre n'a ni l'un ni l'autre."""
    root, project_dir = root.resolve(), project_dir.resolve()
    lvls = levels(root, project_dir)
    cfg = load_book_toml(project_dir / "book.toml")
    resume = _resume_files(project_dir, cfg)
    style_lines = _style_lines(root, project_dir, cfg)
    if not any(lv.kind in ("collection", "sous-collection") and lv.files for lv in lvls):
        if not resume and not style_lines:
            return None
        body = [*style_lines, *([""] if style_lines and resume else []), *(_resume_lines(resume) if resume else [])]
        return "\n".join([AGENT_BEGIN, *body, AGENT_END]) + "\n"
    lines = [AGENT_BEGIN, "## Consignes héritées", ""]
    lines += ["Avant d'écrire, lire ces consignes dans l'ordre : chaque niveau s'ajoute aux précédents et le"]
    lines += ["plus particulier précise le plus général. `bookai consignes --contenu` les assemble.", ""]
    for lv in lvls:
        if lv.kind == "livre":
            break
        lines.append(f"- **{lv.label}** :")
        lines += [f"  - `{_rel(f, project_dir)}`" for f in lv.files] or ["  - (aucune)"]
    lines.append("- **Livre** : `specs/`")
    if cfg.structure.mode == "multi-volume" and cfg.structure.volume_dirs:
        lines.append("- **Tome** : `<dossier du tome>/specs/` (" + ", ".join(cfg.structure.volume_dirs) + ")")
    if style_lines:
        lines += ["", *style_lines]
    if resume:
        lines += ["", *_resume_lines(resume)]
    lines.append(AGENT_END)
    return "\n".join(lines) + "\n"


def _style_lines(root: Path, project_dir: Path, cfg: BookaiConfig) -> list[str]:
    """Styles LaTeX hérités des collections (liens posés par bookai, specification_series.md § 14)."""
    from bookai.styles import collection_styles

    found = collection_styles(root, project_dir, cfg)
    if not found:
        return []
    where = "dans chaque dossier de tome" if cfg.structure.mode == "multi-volume" else "à la racine du livre"
    lines = ["## Styles hérités", ""]
    lines += [f"Fichiers LaTeX communs de la collection, liés {where} (`bookai consignes --maj` pose les liens) :"]
    lines += [""]
    lines += [f"- `{s.path.name}` → `{_rel(s.path, project_dir)}` ({s.level} {s.collection})" for s in found]
    lines += ["", "Les modifier dans le `styles/` de la collection (versionné par le socle), jamais par le lien."]
    lines += ["Un `.sty` de collection se charge après `livre-commun.sty`."]
    return lines


RESUME_FILES = ("suivi-redaction.md", "journal-sessions.md")


@dataclass(frozen=True)
class Resume:
    book: list[str]  # fichiers de suivi du livre, relatifs au projet
    tomes: list[str]  # dossiers des tomes qui ont un fichier de suivi


def _resume_files(project_dir: Path, cfg: BookaiConfig) -> Resume | None:
    """Fichiers de suivi du livre (``specs/``) et tomes qui en ont ; None s'il n'y en a aucun."""
    book = [f"{SPECS}/{name}" for name in RESUME_FILES if (project_dir / SPECS / name).is_file()]
    tomes = []
    if cfg.structure.mode == "multi-volume":
        tomes = [
            d for d in cfg.structure.volume_dirs if any((project_dir / d / SPECS / n).is_file() for n in RESUME_FILES)
        ]
    return Resume(book, tomes) if book or tomes else None


def _resume_lines(resume: Resume) -> list[str]:
    lines = [
        "## Reprise",
        "",
        "Au début d'une session, lire le point de reprise du suivi et la fin du journal ; les mettre à jour",
        "en fin de session. Si `.apmp/HANDOVER.md` existe (mémoire APMP locale, non versionnée), le lire d'abord.",
        "",
    ]
    lines += [f"- **Livre** : `{f}`" for f in resume.book]
    if resume.tomes:
        names = " et ".join(f"`{n}`" for n in RESUME_FILES)
        lines.append(f"- **Tome en cours** : {names} dans `<dossier du tome>/specs/` (" + ", ".join(resume.tomes) + ")")
    return lines


def _upsert(path: Path, section: str | None) -> bool:
    current = path.read_text(encoding="utf-8") if path.is_file() else ""
    start, end = current.find(AGENT_BEGIN), current.find(AGENT_END)
    if start != -1 and end != -1:
        before, after = current[:start], current[end + len(AGENT_END) :].lstrip("\n")
    else:
        before, after = current, ""
    if section is None:
        if start == -1:
            return False
        new = (before.rstrip("\n") + "\n" + after).lstrip("\n") if after else before.rstrip("\n") + "\n"
    else:
        sep = "\n" if before and not before.endswith("\n\n") else ""
        new = before + sep + section + (("\n" + after) if after else "")
    if new == current:
        return False
    path.write_text(new, encoding="utf-8")
    return True


def write_agent_files(root: Path, project_dir: Path) -> list[Path]:
    """Écrit (ou retire) la section des consignes héritées dans ``AGENTS.md`` et ``CLAUDE.md``.

    ``CLAUDE.md`` absent : créé avec ``@AGENTS.md`` (Claude Code importe alors AGENTS.md).
    Le texte écrit à la main hors de la section n'est jamais touché. Renvoie les fichiers modifiés.
    """
    section = agent_section(root, project_dir)
    agents, claude = project_dir / "AGENTS.md", project_dir / "CLAUDE.md"
    changed: list[Path] = []
    if _upsert(agents, section):
        changed.append(agents)
    if section is not None and not claude.exists():
        claude.write_text("@AGENTS.md\n", encoding="utf-8")
        changed.append(claude)
    elif claude.is_file() and "@AGENTS.md" not in claude.read_text(encoding="utf-8") and _upsert(claude, section):
        changed.append(claude)
    return changed
