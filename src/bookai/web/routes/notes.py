"""Notes de lecture d'un livre : plusieurs documents Markdown pour l'auteur et les IA.

``specs/notes-lecture.md`` est le document par défaut ; les autres vivent dans
``specs/notes/<nom>.md``. Un document est créé à sa première écriture, avec un gabarit
qui explique son usage.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from bookai import reading
from bookai.config import load_book_toml
from bookai.titles import resolve_title
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}/notes", tags=["notes"])

DEFAULT_NAME = "notes-lecture"
DEFAULT_PATH = f"specs/{DEFAULT_NAME}.md"
NOTES_DIR = "specs/notes"
# Lettres (accents compris), chiffres, espace, tiret, souligné : pas de séparateur de chemin.
_NAME_RE = re.compile(r"^[\w][\w \-]{0,59}$")

TEMPLATE = """\
# {name} — {title}

> Document de travail : idées, corrections et améliorations notées en lisant le livre.
> Destiné à l'auteur et aux assistants IA : chaque point est à traiter ou à écarter,
> dans les chapitres concernés, sans réécrire le reste.

## À traiter

## Idées

## Traité
"""


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


class NoteInfo(BaseModel):
    name: str
    path: str
    exists: bool
    modified: datetime | None = None


class NotesResponse(BaseModel):
    name: str
    path: str
    exists: bool
    content: str
    version: str = ""  # empreinte du fichier lu ; vide : pas encore créé


class NotesWrite(BaseModel):
    content: str
    # Version lue avant modification ; absente : écriture sans contrôle.
    base_version: str | None = None


def _project(slug: str, settings: WebSettings) -> Path:
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    return project_dir


def _rel_path(name: str) -> str:
    if name == DEFAULT_NAME:
        return DEFAULT_PATH
    if not _NAME_RE.match(name):
        raise HTTPException(status_code=400, detail="Nom de note invalide (lettres, chiffres, espace, - et _)")
    return f"{NOTES_DIR}/{name}.md"


def _info(project_dir: Path, name: str) -> NoteInfo:
    rel = _rel_path(name)
    path = project_dir / rel
    modified = datetime.fromtimestamp(path.stat().st_mtime, UTC) if path.is_file() else None
    return NoteInfo(name=name, path=rel, exists=path.is_file(), modified=modified)


@router.get("", response_model=list[NoteInfo])
def list_notes(slug: str, settings: WebSettings = Depends(_get_settings)) -> list[NoteInfo]:
    """Documents de notes : le document par défaut d'abord (même s'il n'existe pas encore), puis les autres."""
    project_dir = _project(slug, settings)
    notes_dir = project_dir / NOTES_DIR
    names = sorted(
        (p.stem for p in notes_dir.glob("*.md") if _NAME_RE.match(p.stem)),
        key=str.casefold,
    )
    return [_info(project_dir, n) for n in (DEFAULT_NAME, *names)]


@router.get("/{name}", response_model=NotesResponse)
def read_note(slug: str, name: str, settings: WebSettings = Depends(_get_settings)) -> NotesResponse:
    """Contenu d'une note ; avant la première écriture, le gabarit (exists=False)."""
    project_dir = _project(slug, settings)
    rel = _rel_path(name)
    path = project_dir / rel
    content, version = reading.read_note(path)
    if version:
        return NotesResponse(name=name, path=rel, exists=True, content=content, version=version)
    title = resolve_title(project_dir, load_book_toml(project_dir / "book.toml"))[0]
    label = "Notes de lecture" if name == DEFAULT_NAME else name
    return NotesResponse(name=name, path=rel, exists=False, content=TEMPLATE.format(name=label, title=title))


@router.put("/{name}", response_model=NotesResponse)
def write_note(slug: str, name: str, req: NotesWrite, settings: WebSettings = Depends(_get_settings)) -> NotesResponse:
    """Écrit une note (création du dossier et du fichier si besoin), de façon atomique.

    409 si elle a changé depuis ``base_version`` : la réponse porte la version du disque."""
    project_dir = _project(slug, settings)
    rel = _rel_path(name)
    try:
        version = reading.save_note(project_dir / rel, req.content, req.base_version)
    except reading.NoteConflictError as exc:
        raise HTTPException(status_code=409, detail=exc.detail()) from exc
    return NotesResponse(name=name, path=rel, exists=True, content=req.content, version=version)


@router.delete("/{name}")
def delete_note(slug: str, name: str, settings: WebSettings = Depends(_get_settings)) -> dict[str, str]:
    """Supprime une note. Le document par défaut ne se supprime pas."""
    project_dir = _project(slug, settings)
    if name == DEFAULT_NAME:
        raise HTTPException(status_code=400, detail="Le document par défaut ne se supprime pas")
    path = project_dir / _rel_path(name)
    if not path.is_file():
        raise HTTPException(status_code=404, detail=f"Note introuvable : {name}")
    path.unlink()
    return {"status": "ok", "name": name}
