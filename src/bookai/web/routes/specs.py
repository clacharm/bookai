"""Endpoint « Specs du livre » : documents de pilotage ranges par type.

L3 (v0.13). Convention observee dans ~/Mes_Livres (cf.
``_shared/specification_suivi_editorial.md``) :

- noyau impose par projet, dans ``specs/`` : ``spec-livre.md``,
  ``table-des-matieres-detaillee.md``, ``suivi-redaction.md``,
  ``journal-sessions.md``, ``registre-coherence.md`` ;
- specifications partagees dans ``_shared`` : ``specification_*.md``
  (forme, fond, niveau, style_ecriture, images_schemas,
  decoupage_organisation, suivi_editorial) + modeles ``modele_*.md``.

La route fusionne les deux sources et les range par categories metier
(ligne editoriale/forme, style d'ecriture, theme/contenu, suivi), avec un
indicateur « manquant » pour le noyau impose.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}", tags=["specs"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


class SpecEntry(BaseModel):
    """Un document de spec, projet ou partage."""

    label: str
    file: str  # chemin relatif (au projet, ou a _shared/ si source=shared)
    source: str  # "project" | "shared"
    exists: bool
    required: bool = False  # fait partie du noyau impose par projet


class SpecCategory(BaseModel):
    id: str
    title: str
    entries: list[SpecEntry] = Field(default_factory=list)


class LevelFile(BaseModel):
    path: str  # relatif à la racine des livres
    project_file: str | None = None  # relatif au projet (tome : ouvrable dans l'éditeur)
    content: str | None = None  # consignes de collection (hors du projet) : texte joint


class SpecLevel(BaseModel):
    """Niveau de consignes hérité (collection, sous-collection) ou propre à un tome."""

    kind: str
    label: str
    directory: str
    files: list[LevelFile] = Field(default_factory=list)


class SpecsResponse(BaseModel):
    categories: list[SpecCategory] = Field(default_factory=list)
    missing_required: list[str] = Field(default_factory=list)
    levels: list[SpecLevel] = Field(default_factory=list)


_MAX_CONTENT = 200_000


def _levels(books_root: Path, project_dir: Path) -> list[SpecLevel]:
    """Collection, sous-collection, puis chaque tome (projet multi-volume)."""
    from bookai import consignes
    from bookai.config import load_book_toml

    root, project_dir = books_root.resolve(), project_dir.resolve()
    cfg = load_book_toml(project_dir / "book.toml")
    tomes = cfg.structure.volume_dirs if cfg.structure.mode == "multi-volume" else []
    found = [lv for lv in consignes.levels(root, project_dir) if lv.kind in ("collection", "sous-collection")]
    found += [consignes.levels(root, project_dir, t)[-1] for t in tomes]
    out: list[SpecLevel] = []
    for lv in found:
        files: list[LevelFile] = []
        for f in lv.files:
            f = f.resolve()
            inside = f.is_relative_to(project_dir)
            files.append(
                LevelFile(
                    path=f.relative_to(root).as_posix(),
                    project_file=f.relative_to(project_dir).as_posix() if inside else None,
                    content=None if inside else f.read_text(encoding="utf-8", errors="replace")[:_MAX_CONTENT],
                )
            )
        out.append(
            SpecLevel(kind=lv.kind, label=lv.label, directory=lv.directory.relative_to(root).as_posix(), files=files)
        )
    return out


# (label, nom de fichier dans specs/, requis)
_PROJECT_CORE = [
    ("Spécification du livre (thème, cadrage)", "spec-livre.md", True),
    ("Table des matières détaillée", "table-des-matieres-detaillee.md", True),
    ("Suivi de rédaction", "suivi-redaction.md", True),
    ("Journal des sessions", "journal-sessions.md", True),
    ("Registre de cohérence", "registre-coherence.md", True),
]

# Categories : (id, titre, [fichiers projet], [fichiers _shared])
_CATEGORIES: list[tuple[str, str, list[str], list[str]]] = [
    (
        "editorial",
        "📐 Ligne éditoriale & forme",
        [],
        [
            "specification_forme.md",
            "specification_decoupage_organisation.md",
            "specification_images_schemas.md",
        ],
    ),
    (
        "style",
        "✍️ Style d'écriture & orthographe",
        [],
        ["specification_style_ecriture.md"],
    ),
    (
        "theme",
        "🎯 Thème, niveau & contenu du livre",
        ["spec-livre.md", "table-des-matieres-detaillee.md"],
        ["specification_fond.md", "specification_niveau.md"],
    ),
    (
        "suivi",
        "📋 Suivi & rédaction",
        ["suivi-redaction.md", "journal-sessions.md", "registre-coherence.md"],
        [
            "specification_suivi_editorial.md",
            "modele_suivi_redaction.md",
            "modele_journal_sessions.md",
            "modele_registre_coherence.md",
        ],
    ),
]


def _shared_label(filename: str) -> str:
    """Libellé lisible d'un doc _shared (specification_x → Spécification x)."""
    stem = filename.removesuffix(".md").replace("_", " ")
    stem = stem.replace("specification", "Spécification").replace("modele", "Modèle")
    return stem


@router.get("/specs", response_model=SpecsResponse)
def list_specs(
    slug: str,
    settings: WebSettings = Depends(_get_settings),
) -> SpecsResponse:
    """Documents de pilotage du livre, rangés par type."""
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    shared_dir = settings.books_root / "_shared"
    core_labels = {f: (label, req) for label, f, req in _PROJECT_CORE}

    categories: list[SpecCategory] = []
    missing: list[str] = []
    seen_missing: set[str] = set()
    for cat_id, title, project_files, shared_files in _CATEGORIES:
        entries: list[SpecEntry] = []
        for f in project_files:
            label, required = core_labels.get(f, (f, False))
            rel = f"specs/{f}"
            exists = (project_dir / rel).is_file()
            if required and not exists and f not in seen_missing:
                missing.append(f)
                seen_missing.add(f)
            entries.append(SpecEntry(label=label, file=rel, source="project", exists=exists, required=required))
        for f in shared_files:
            entries.append(
                SpecEntry(
                    label=_shared_label(f),
                    file=f,
                    source="shared",
                    exists=(shared_dir / f).is_file(),
                )
            )
        categories.append(SpecCategory(id=cat_id, title=title, entries=entries))

    return SpecsResponse(
        categories=categories, missing_required=missing, levels=_levels(settings.books_root, project_dir)
    )
