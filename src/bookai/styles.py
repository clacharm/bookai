"""Styles LaTeX en cascade (specification_series.md § 14).

Une collection range ses fichiers LaTeX communs (``.sty``, ``.cls``, ``.tex``, ``.bib``…) dans
``<collection>/styles/``, versionné par le socle comme ``specs/``. Chaque livre de la collection
y accède par un lien symbolique relatif, posé à côté de son document principal : à la racine
d'un projet séparé, dans chaque dossier de tome d'un projet multi-volume (latexmk s'y exécute).
Les liens sont versionnés dans le dépôt du livre, comme ``livre-commun.sty`` : une compilation
sans bookai trouve les mêmes fichiers.

Niveaux : collection mère, puis collection ou sous-collection ; à nom égal, le niveau le plus
proche du livre l'emporte (le plus particulier précise le plus général). bookai ne charge
rien : le ``\\usepackage`` reste écrit dans le ``.tex`` du livre.

Palette : une collection qui a ``styles/livre-couleur.sty`` donne la même palette à tous ses
tomes. Un fichier du livre identique, octet pour octet, au style de la collection est remplacé
par le lien (rien n'est perdu) ; à la création d'un tome, la palette copiée par le gabarit l'est
aussi. Un fichier propre au livre qui diffère n'est jamais remplacé : il est signalé
(``bookai series check``).
"""

from __future__ import annotations

import contextlib
import os
from dataclasses import dataclass
from pathlib import Path

from bookai.config import BookaiConfig, load_book_toml
from bookai.errors import BookaiError

STYLES = "styles"

# États d'un lien attendu
OK = "ok"
ABSENT = "absent"  # aucun fichier de ce nom : lien à poser
STALE = "périmé"  # lien cassé ou vers un autre styles/ de collection : à refaire
SAME = "identique"  # copie identique au style de la collection : remplacée par le lien
LOCAL = "local"  # fichier (ou lien valide hors des styles de collection) propre au livre : on n'y touche pas


@dataclass(frozen=True)
class StyleFile:
    level: str  # collection | sous-collection
    collection: str
    path: Path  # fichier dans <collection>/styles/


@dataclass(frozen=True)
class StyleLink:
    directory: Path  # dossier où le lien doit se trouver (projet ou tome)
    style: StyleFile
    state: str

    @property
    def link(self) -> Path:
        return self.directory / self.style.path.name


def _style_files(directory: Path) -> list[Path]:
    """Fichiers d'un dossier ``styles/`` (sans sous-dossiers, fichiers cachés ni documentation)."""
    if not directory.is_dir():
        return []
    return sorted(
        p for p in directory.iterdir() if p.is_file() and not p.name.startswith(".") and p.suffix.lower() != ".md"
    )


def collection_styles(root: Path, project_dir: Path, cfg: BookaiConfig | None = None) -> list[StyleFile]:
    """Styles des collections du projet ; à nom égal, celui de la collection la plus proche."""
    from bookai.consignes import collection_dirs

    cfg = cfg or load_book_toml(project_dir / "book.toml")
    by_name: dict[str, StyleFile] = {}
    for kind, name, folder in collection_dirs(root.resolve(), project_dir.resolve(), cfg):
        for f in _style_files(folder / STYLES):
            by_name[f.name] = StyleFile(kind, name, f)
    return sorted(by_name.values(), key=lambda s: s.path.name)


def link_dirs(project_dir: Path, cfg: BookaiConfig) -> list[Path]:
    """Dossiers qui reçoivent les liens : le projet, ou chacun de ses tomes."""
    if cfg.structure.mode == "multi-volume" and cfg.structure.volume_dirs:
        return [project_dir / d for d in cfg.structure.volume_dirs if (project_dir / d).is_dir()]
    return [project_dir]


def _relative(target: Path, directory: Path) -> str:
    return os.path.relpath(target, directory)


def _state(link: Path, style: Path, style_dirs: set[Path]) -> str:
    if not link.is_symlink():
        if not link.exists():
            return ABSENT
        return SAME if link.is_file() and link.read_bytes() == style.read_bytes() else LOCAL
    target = Path(os.path.normpath(link.parent / os.readlink(link)))
    if target == Path(os.path.normpath(style)):
        return OK if link.exists() else STALE
    if not link.exists() or target.parent in style_dirs:
        return STALE
    return LOCAL


def _collection_style_dirs(root: Path, project_dir: Path, cfg: BookaiConfig) -> set[Path]:
    from bookai.consignes import collection_dirs

    return {Path(os.path.normpath(folder / STYLES)) for _, _, folder in collection_dirs(root, project_dir, cfg)}


def orphan_links(root: Path, project_dir: Path) -> list[Path]:
    """Liens vers un ``styles/`` de collection dont le fichier n'existe plus (style retiré)."""
    root, project_dir = root.resolve(), project_dir.resolve()
    cfg = load_book_toml(project_dir / "book.toml")
    style_dirs = _collection_style_dirs(root, project_dir, cfg)
    found: list[Path] = []
    for d in link_dirs(project_dir, cfg):
        for link in sorted(d.iterdir()):
            if not link.is_symlink() or link.exists():
                continue
            target = Path(os.path.normpath(link.parent / os.readlink(link)))
            if target.parent in style_dirs:
                found.append(link)
    return found


def inspect(root: Path, project_dir: Path) -> list[StyleLink]:
    """État de chaque lien attendu du projet."""
    root, project_dir = root.resolve(), project_dir.resolve()
    cfg = load_book_toml(project_dir / "book.toml")
    styles = collection_styles(root, project_dir, cfg)
    if not styles:
        return []
    style_dirs = _collection_style_dirs(root, project_dir, cfg)
    dirs = link_dirs(project_dir, cfg)
    return [StyleLink(d, s, _state(d / s.path.name, s.path, style_dirs)) for d in dirs for s in styles]


def ensure_links(root: Path, project_dir: Path, *, fresh: frozenset[Path] = frozenset()) -> list[str]:
    """Pose les liens absents, refait les périmés, remplace les copies identiques, retire les orphelins.

    Renvoie les chemins changés, relatifs au projet. Un fichier propre au livre (état ``local``)
    n'est touché que dans un dossier de ``fresh`` : un tome qui vient d'être créé, dont les
    fichiers viennent du gabarit (palette par défaut).
    """
    project_dir = project_dir.resolve()
    fresh = frozenset(p.resolve() for p in fresh)
    changed: list[str] = []
    for link in orphan_links(root, project_dir):
        link.unlink()
        changed.append(link.relative_to(project_dir).as_posix())
    for item in inspect(root, project_dir):
        replace_local = item.state == LOCAL and item.directory in fresh and not item.link.is_dir()
        if item.state not in (ABSENT, STALE, SAME) and not replace_local:
            continue
        link = item.link
        if link.is_symlink() or link.is_file():
            link.unlink()
        link.symlink_to(_relative(item.style.path, link.parent))
        changed.append(link.relative_to(project_dir).as_posix())
    return changed


def ensure_links_quietly(project_dir: Path, *, fresh: frozenset[Path] = frozenset()) -> list[str]:
    """``ensure_links`` depuis la racine des livres trouvée au-dessus du projet ; [] hors d'une racine."""
    from bookai.consignes import _books_root

    with contextlib.suppress(BookaiError, OSError):
        return ensure_links(_books_root(project_dir.resolve()), project_dir, fresh=fresh)
    return []


def commit_links(project_dir: Path, paths: list[str], message: str) -> str:
    """Commite les seuls liens ``paths`` ; renvoie le hash court, ou "" hors dépôt ou sans changement."""
    from bookai import gitops

    if not paths or not gitops.is_repo(project_dir):
        return ""
    gitops._git(project_dir, "add", "-A", "--", *paths)  # noqa: SLF001
    staged = gitops._git(project_dir, "diff", "--cached", "--name-only", "--", *paths).stdout.strip()  # noqa: SLF001
    if not staged:
        return ""
    gitops._git(project_dir, "commit", "-q", "-m", message, "--", *paths)  # noqa: SLF001
    return gitops._git(project_dir, "rev-parse", "--short", "HEAD").stdout.strip()  # noqa: SLF001


@dataclass(frozen=True)
class StyleIssue:
    level: str  # « erreur » ou « avertissement »
    series: str
    message: str


def check(root: Path) -> list[StyleIssue]:
    """Contrôle pour ``bookai series check`` : liens manquants, périmés, fichiers locaux qui masquent."""
    from bookai.web.scanner import find_project_dirs

    root = root.resolve()
    issues: list[StyleIssue] = []
    for project_dir in find_project_dirs(root):
        try:
            items = inspect(root, project_dir)
            orphans = orphan_links(root, project_dir)
        except (BookaiError, OSError):
            continue
        for link in orphans:
            msg = f"{link.relative_to(root).as_posix()} : lien vers un style retiré de la collection"
            issues.append(StyleIssue("avertissement", project_dir.name, msg + " (bookai consignes --maj)"))
        for item in items:
            if item.state == OK:
                continue
            where = item.link.relative_to(root).as_posix()
            if item.state == LOCAL:
                msg = f"{where} : fichier propre au livre, masque le style de la collection {item.style.collection}"
            elif item.state == SAME:
                msg = f"{where} : copie identique au style de la collection, à remplacer par le lien"
                msg += " (bookai consignes --maj)"
            else:
                what = "lien manquant" if item.state == ABSENT else "lien cassé ou périmé"
                msg = f"{where} : {what} vers styles/{item.style.path.name} (bookai consignes --maj)"
            issues.append(StyleIssue("avertissement", item.style.collection, msg))
    return issues
