"""Création d'une série (``bookai series new``) et ajout d'un tome (``bookai series ajouter``).

Une série naît rangée (specification_series.md § 11) : dossier de série marqué, un dépôt par
tome (livre standard) ou un seul dépôt multi-volume, ``[library] collection``, rang et
``series_dir`` écrits dans chaque book.toml. Le dépôt distant et l'inventaire du socle sont
l'affaire de l'appelant (réseau).
"""

from __future__ import annotations

import contextlib
import shutil
from pathlib import Path

import tomlkit

from bookai.errors import BookaiError
from bookai.series_layout import _members, default_series_dir, is_series_folder, mark
from bookai.styles import ensure_links_quietly
from bookai.templates.livre_standard import generate_livre_standard

PLACEHOLDER_TITLE = "Titre à définir"
_TOME_CLUTTER = ("book.toml", ".gitignore", "README.md")


def _folder_names(series_dir: str, titles: list[str | None]) -> list[str]:
    """Dossier de chaque tome : titre en minuscules sans accents, sinon ``<série>_tome01``…"""
    width = 2 if len(titles) > 9 else 1
    names = [default_series_dir(t) if t else f"{series_dir}_tome{i:0{width}d}" for i, t in enumerate(titles, 1)]
    if len(set(names)) != len(names):
        raise BookaiError(f"deux tomes auraient le même dossier : {', '.join(names)}")
    return names


ParentInfo = tuple[str, str, int | None]  # collection mère, son dossier, rang de la sous-collection


def _set_library(
    book_toml: Path, series: str, volume: int | None, series_dir: str, parent: ParentInfo | None = None
) -> None:
    doc = tomlkit.parse(book_toml.read_text(encoding="utf-8"))
    library = doc.get("library")
    if library is None:
        library = tomlkit.table()
        doc["library"] = library
    library["collection"] = series
    if volume is not None:
        library["volume"] = volume
    library["series_dir"] = series_dir
    if parent is not None:
        library["parent_collection"], library["parent_dir"] = parent[0], parent[1]
        if parent[2] is not None:
            library["collection_rank"] = parent[2]
    book_toml.write_text(tomlkit.dumps(doc), encoding="utf-8")


SPECS_TEMPLATE = "modele_consignes_collection.md"
FALLBACK_SPECS = """# Consignes de la {kind} « {name} »

> Consignes communes à tous les tomes de la {kind}. Elles s'ajoutent aux spécifications de
> `_shared/` et aux consignes des niveaux au-dessus ; les `specs/` des livres et des tomes les
> précisent. Ne pas les recopier plus bas.

## Public et niveau

## Ligne éditoriale et ton

## Notations et conventions

## Structure d'un tome (chapitres, exercices, encadrés)

## Figures, schémas et code

## Vocabulaire imposé

## Couverture
"""


def create_specs(folder: Path, name: str, kind: str) -> Path | None:
    """``<dossier de collection>/specs/consignes.md`` depuis le modèle de ``_shared`` (s'il manque)."""
    target = folder / "specs" / "consignes.md"
    if (folder / "specs").is_dir():
        return None
    from bookai.consignes import _books_root

    try:
        template = _books_root(folder) / "_shared" / SPECS_TEMPLATE
    except BookaiError:
        template = Path("/nonexistent")
    text = template.read_text(encoding="utf-8") if template.is_file() else FALLBACK_SPECS
    target.parent.mkdir(parents=True)
    target.write_text(text.replace("{kind}", kind).replace("{name}", name), encoding="utf-8")
    return target


def _agent_files(project_dir: Path) -> None:
    from bookai.consignes import _books_root, write_agent_files

    with contextlib.suppress(BookaiError):
        write_agent_files(_books_root(project_dir), project_dir)


def _git_init(project_dir: Path, message: str) -> None:
    from bookai import gitops

    gitops.init_with_commit(project_dir, message)


def _new_book(
    target: Path,
    title: str,
    series: str,
    rank: int,
    series_dir: str,
    *,
    git: bool,
    parent: ParentInfo | None = None,
) -> Path:
    target.mkdir(parents=True)
    generate_livre_standard(target, {"name": title, "git_init": False})
    _set_library(target / "book.toml", series, rank, series_dir, parent)
    ensure_links_quietly(target, fresh=frozenset({target}))  # palette du gabarit → celle de la collection
    _agent_files(target)
    if git:
        _git_init(target, f"Création de « {title} », {series} – tome {rank} (bookai)")
    return target


def _series_exists(root: Path, series: str) -> bool:
    return any(m.series == series for m in _members(root))


def create_series(
    root: Path,
    series: str,
    *,
    titles: list[str] | None = None,
    count: int | None = None,
    series_dir: str | None = None,
    group: str = "",
    one_repo: bool = False,
    git: bool = True,
    parent: str | None = None,
    parent_dir: str | None = None,
    collection_rank: int | None = None,
) -> list[Path]:
    """Crée la série ``series`` et ses tomes ; renvoie les dossiers des projets créés.

    ``parent`` : collection mère (sous-collection rangée dans ``<parent_dir>/<series_dir>/``) ;
    le dossier de la collection mère déjà déclaré par une autre sous-collection est repris.
    """
    root = root.resolve()
    parent_info: ParentInfo | None = None
    if parent:
        known = {m.parent_dir for m in _members(root) if m.parent == parent and m.parent_dir}
        if parent_dir and known and parent_dir not in known:
            raise BookaiError(f"la collection « {parent} » est déjà rangée dans {', '.join(sorted(known))}")
        parent_info = (
            parent,
            parent_dir or next(iter(sorted(known)), None) or default_series_dir(parent),
            collection_rank,
        )
    if _series_exists(root, series):
        raise BookaiError(f"la série « {series} » existe déjà : bookai series ajouter pour un nouveau tome")
    wanted: list[str | None] = list(titles) if titles else [None] * (count or 1)
    folder_name = series_dir or default_series_dir(series)
    group_dir = root.joinpath(*[p for p in group.split("/") if p])
    if not group_dir.resolve().is_relative_to(root) or any(p in ("..", ".") for p in group.split("/")):
        raise BookaiError(f"dossier de regroupement invalide : {group!r}")
    folder = group_dir / parent_info[1] / folder_name if parent_info else group_dir / folder_name
    if one_repo:
        if len(wanted) < 2:
            raise BookaiError("un dépôt multi-volume demande au moins 2 tomes")
        targets = [folder / folder_name]
    else:
        targets = [folder / name for name in _folder_names(folder_name, wanted)]
    existing = [t for t in targets if t.exists()]
    if existing:
        raise BookaiError(f"le dossier existe déjà : {existing[0]}")
    folder.mkdir(parents=True, exist_ok=True)
    mark(folder, series)
    if parent_info:
        mark(folder.parent, parent_info[0])
        create_specs(folder.parent, parent_info[0], "collection")
    create_specs(folder, series, "sous-collection" if parent_info else "collection")
    if one_repo:
        return [_new_multi_volume(targets[0], series, wanted, folder_name, git=git, parent=parent_info)]
    return [
        _new_book(t, title or PLACEHOLDER_TITLE, series, rank, folder_name, git=git, parent=parent_info)
        for rank, (t, title) in enumerate(zip(targets, wanted, strict=True), start=1)
    ]


def _new_multi_volume(
    repo: Path,
    series: str,
    titles: list[str | None],
    series_dir: str,
    *,
    git: bool,
    parent: ParentInfo | None = None,
) -> Path:
    """Un dépôt, un dossier ``tome-N`` par tome (livre standard), book.toml multi-volume."""
    width = 2 if len(titles) > 9 else 1
    dirs = [f"tome-{i:0{width}d}" for i in range(1, len(titles) + 1)]
    repo.mkdir(parents=True)
    for d, title in zip(dirs, titles, strict=True):
        generate_livre_standard(repo / d, {"name": title or PLACEHOLDER_TITLE, "git_init": False})
        template = (repo / d / "book.toml").read_text(encoding="utf-8")
        for name in _TOME_CLUTTER:
            (repo / d / name).unlink(missing_ok=True)
    shutil.move(str(repo / dirs[0] / "Makefile"), str(repo / "Makefile"))
    for d in dirs[1:]:
        (repo / d / "Makefile").unlink(missing_ok=True)
    doc = tomlkit.parse(template)
    doc["project"]["name"] = series
    doc["project"]["type"] = "collection"
    volumes = tomlkit.array()
    for rank, d in enumerate(dirs, start=1):
        entry = tomlkit.inline_table()
        entry.update({"dir": d, "volume": rank})
        volumes.append(entry)
    doc["structure"]["mode"] = "multi-volume"
    doc["structure"]["volumes"] = volumes
    doc["latex"]["main"] = f"{dirs[0]}/livre.tex"
    (repo / "book.toml").write_text(tomlkit.dumps(doc), encoding="utf-8")
    _set_library(repo / "book.toml", series, None, series_dir, parent)
    from bookai.templates.registry import GITIGNORE

    (repo / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    (repo / "README.md").write_text(f"# {series}\n\nSérie de {len(dirs)} tomes créée via bookai.\n", encoding="utf-8")
    ensure_links_quietly(repo, fresh=frozenset(repo / d for d in dirs))
    _agent_files(repo)
    if git:
        _git_init(repo, f"Création de la série « {series} », {len(dirs)} tomes (bookai)")
    return repo


def add_volume(root: Path, series: str, *, title: str | None = None, git: bool = True) -> Path:
    """Ajoute à ``series`` un tome (projet séparé) au rang suivant, dans le dossier de la série."""
    from bookai.config import load_book_toml
    from bookai.series_layout import plan

    root = root.resolve()
    found = [m for m in _members(root) if m.series == series]
    members = [(m.project_dir, m.series_dir) for m in found]
    if not members:
        raise BookaiError(f"série inconnue : « {series} »")
    ranks: list[int] = []
    for d, _ in members:
        cfg = load_book_toml(d / "book.toml")
        if cfg.structure.mode == "multi-volume":
            ranks += [v.volume for v in cfg.structure.volumes if v.volume is not None]
        elif cfg.library.volume is not None:
            ranks.append(cfg.library.volume)
    rank = max(ranks, default=0) + 1
    if len(members) == 1 and load_book_toml(members[0][0] / "book.toml").structure.mode == "multi-volume":
        return _add_tome(members[0][0], rank, title)
    declared = {x for _, x in members if x}
    series_dir = declared.pop() if len(declared) == 1 else default_series_dir(series)
    first = members[0][0]
    p = plan(root)
    folder = first.parent if is_series_folder(first.parent, p.folders) else first.parent / series_dir
    name = default_series_dir(title) if title else f"{series_dir}_tome{rank:0{2 if rank > 9 else 1}d}"
    target = folder / name
    if target.exists():
        raise BookaiError(f"le dossier existe déjà : {target}")
    folder.mkdir(parents=True, exist_ok=True)
    mark(folder, series)
    parent = next(
        ((m.parent, m.parent_dir or default_series_dir(m.parent), m.collection_rank) for m in found if m.parent), None
    )
    return _new_book(target, title or PLACEHOLDER_TITLE, series, rank, series_dir, git=git, parent=parent)


def _add_tome(repo: Path, rank: int, title: str | None) -> Path:
    """Nouveau dossier de tome dans un dépôt multi-volume, déclaré dans ``volumes`` (rien n'est commité :
    le dépôt peut être en cours de rédaction dans une autre session)."""
    directory = f"tome-{rank}-{default_series_dir(title)}" if title else f"tome-{rank}"
    target = repo / directory
    if target.exists():
        raise BookaiError(f"le dossier existe déjà : {target}")
    generate_livre_standard(target, {"name": title or PLACEHOLDER_TITLE, "git_init": False})
    for name in (*_TOME_CLUTTER, "Makefile"):
        (target / name).unlink(missing_ok=True)
    path = repo / "book.toml"
    doc = tomlkit.parse(path.read_text(encoding="utf-8"))
    entry = tomlkit.inline_table()
    entry.update({"dir": directory, "volume": rank})
    doc["structure"]["volumes"].append(entry)
    path.write_text(tomlkit.dumps(doc), encoding="utf-8")
    ensure_links_quietly(repo, fresh=frozenset({target}))  # styles de la collection dans le nouveau tome seul
    _agent_files(repo)  # la liste des tomes figure dans AGENTS.md
    return target
