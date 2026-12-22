"""Sert les fichiers d'un projet en lecture seule."""

from __future__ import annotations

import mimetypes
import shutil
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, PlainTextResponse, Response
from pydantic import BaseModel

from bookai.errors import ViewerError
from bookai.viewer import open_folder, open_pdf
from bookai.web.models import TexFileInfo, TexFilesResponse
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}", tags=["files"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


def _resolve(slug: str, path: str, settings: WebSettings) -> Path:
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    target = (project_dir / path).resolve()
    # Sécurité : interdire path traversal hors du projet
    try:
        target.relative_to(project_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Chemin invalide") from exc
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"Fichier introuvable : {path}")
    return target


# Extensions servies comme texte UTF-8 ; tout le reste part en binaire
# (FileResponse, mime deviné) — notamment les PDF compilés, que le
# frontend ouvre via cette URL. Avant ce garde-fou, read_text() sur un
# PDF levait UnicodeDecodeError → 500 « impossible d'ouvrir le PDF ».
_TEXT_SUFFIXES = {
    ".tex",
    ".md",
    ".txt",
    ".bib",
    ".sty",
    ".cls",
    ".cfg",
    ".toml",
    ".yaml",
    ".yml",
    ".log",
    ".json",
    ".csv",
}


@router.get("/files/{path:path}/raw")
def get_file_raw(
    slug: str,
    path: str,
    settings: WebSettings = Depends(_get_settings),
) -> Response:
    """Retourne le contenu d'un fichier du projet (texte UTF-8 ou binaire)."""
    target = _resolve(slug, path, settings)
    if target.suffix.lower() in _TEXT_SUFFIXES:
        # errors="replace" : certains logs LaTeX sortent en latin-1
        return PlainTextResponse(target.read_text(encoding="utf-8", errors="replace"))
    media_type, _ = mimetypes.guess_type(target.name)
    # filename= : sans lui le navigateur enregistre « raw » (dernier segment de l'URL).
    # inline : les PDF restent affichables dans un iframe / un lecteur intégré.
    return FileResponse(
        target,
        media_type=media_type or "application/octet-stream",
        filename=target.name,
        content_disposition_type="inline",
    )


class WriteFileRequest(BaseModel):
    """Corps de requête pour l'écriture d'un fichier texte."""

    content: str


@router.put("/files/{path:path}/raw")
def put_file_raw(
    slug: str,
    path: str,
    req: WriteFileRequest,
    settings: WebSettings = Depends(_get_settings),
) -> dict[str, int | str]:
    """Écrit le contenu UTF-8 d'un fichier texte du projet (édition manuelle).

    Refuse :
    - les chemins hors du projet (path traversal) ;
    - les fichiers non .tex/.md/.txt/.bib (sécurité minimale).

    Écriture atomique : écrit dans .tmp puis rename.
    """
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")

    # I8 (v0.16) : un style en lien symbolique vers _shared (livre-commun.sty
    # des livres standard) ne s'édite pas d'ici — l'écriture atomique
    # remplacerait le lien par une copie, et le livre décrocherait du style
    # partagé sans que rien ne le signale.
    if (project_dir / path).is_symlink():
        raise HTTPException(
            status_code=409,
            detail=(
                f"{path} est un lien vers un fichier partagé : modifiez-le depuis la "
                "bibliothèque _shared (page « Bibliothèque _shared »)."
            ),
        )

    target = (project_dir / path).resolve()
    try:
        target.relative_to(project_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Chemin invalide") from exc

    # L2 (v0.13) : .sty/.cls ajoutes pour l'edition du style du livre.
    if target.suffix not in (".tex", ".md", ".txt", ".bib", ".sty", ".cls"):
        raise HTTPException(status_code=400, detail=f"Extension non autorisée : {target.suffix}")

    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"Fichier introuvable : {path}")

    # Écriture atomique : .tmp puis rename
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(req.content, encoding="utf-8")
    tmp.replace(target)

    return {"path": path, "bytes": len(req.content.encode("utf-8"))}


@router.api_route("/pdf", methods=["GET", "HEAD"])
def get_pdf(
    slug: str,
    path: str = Query(..., description="Chemin relatif du PDF dans le projet"),
    settings: WebSettings = Depends(_get_settings),
) -> FileResponse:
    """Retourne un PDF compilé du projet (GET et HEAD pour preflight existence)."""
    target = _resolve(slug, path, settings)
    if target.suffix != ".pdf":
        raise HTTPException(status_code=400, detail="Doit être un .pdf")
    return FileResponse(target, media_type="application/pdf")


@router.post("/open-pdf")
def open_pdf_in_viewer(
    slug: str,
    path: str = Query(..., description="Chemin relatif du PDF dans le projet"),
    settings: WebSettings = Depends(_get_settings),
) -> dict[str, str]:
    """Ouvre un PDF du projet dans le lecteur du système (Aperçu sur macOS).

    Sert à l'application de bureau, dont la fenêtre ne crée pas de nouvel onglet :
    le serveur tourne sur la machine de l'utilisateur, il lance `open` lui-même.
    """
    target = _resolve(slug, path, settings)
    if target.suffix.lower() != ".pdf":
        raise HTTPException(status_code=400, detail="Doit être un .pdf")
    try:
        open_pdf(target)
    except ViewerError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"opened": path}


@router.post("/open-folder")
def open_folder_in_file_manager(
    slug: str,
    path: str = Query("", description="Sous-dossier du projet, un tome par exemple (vide = racine)"),
    settings: WebSettings = Depends(_get_settings),
) -> dict[str, str]:
    """Ouvre le dossier du projet ou d'un tome dans le gestionnaire de fichiers (Finder sur macOS)."""
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    target = (project_dir / path).resolve()
    if not target.is_relative_to(project_dir):
        raise HTTPException(status_code=400, detail="Chemin invalide")
    if not target.is_dir():
        raise HTTPException(status_code=404, detail=f"Dossier introuvable : {path}")
    try:
        open_folder(target)
    except ViewerError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {"opened": str(target)}


def downloads_dir() -> Path:
    """Dossier Téléchargements de l'utilisateur."""
    return Path.home() / "Downloads"


def _free_name(directory: Path, name: str) -> Path:
    """`name` dans `directory`, ou `stem (n).ext` s'il est pris : rien n'est écrasé."""
    target = directory / name
    stem, suffix = Path(name).stem, Path(name).suffix
    n = 1
    while target.exists():
        target = directory / f"{stem} ({n}){suffix}"
        n += 1
    return target


@router.post("/save-download")
def save_download(
    slug: str,
    path: str = Query(..., description="Chemin relatif du fichier dans le projet"),
    settings: WebSettings = Depends(_get_settings),
) -> dict[str, str]:
    """Copie un livrable dans le dossier Téléchargements et renvoie son chemin.

    Sert à l'application de bureau : sa fenêtre enregistre un lien `download` sans
    rien afficher, l'utilisateur ne sait ni si le fichier est parti, ni où.
    """
    source = _resolve(slug, path, settings)
    directory = downloads_dir()
    directory.mkdir(parents=True, exist_ok=True)
    target = _free_name(directory, source.name)
    shutil.copyfile(source, target)
    return {"saved": str(target), "name": target.name}


@router.get("/tex-files", response_model=TexFilesResponse)
def list_tex_files(
    slug: str,
    dir: str = Query("", description="Sous-répertoire à explorer (vide = racine projet)"),
    settings: WebSettings = Depends(_get_settings),
) -> TexFilesResponse:
    """Liste les fichiers .tex sous `dir`, récursivement.

    Retourne les chemins relatifs au projet (pas au dir), triés.
    """
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")

    base = (project_dir / dir).resolve() if dir else project_dir
    try:
        base.relative_to(project_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Chemin invalide") from exc
    if not base.is_dir():
        raise HTTPException(status_code=404, detail=f"Répertoire introuvable : {dir}")

    files: list[TexFileInfo] = []
    for f in sorted(base.rglob("*.tex")):
        rel = f.relative_to(project_dir)
        parts = rel.parts
        if any(p.startswith(".") for p in parts):
            continue
        if "build" in parts:
            continue
        try:
            size = f.stat().st_size
            lines = f.read_bytes().count(b"\n") + 1
        except OSError:
            continue
        files.append(TexFileInfo(path=str(rel), size=size, lines=lines))
    return TexFilesResponse(files=files)


@router.get("/md-files", response_model=TexFilesResponse)
def list_md_files(
    slug: str,
    dir: str = Query("", description="Sous-répertoire à explorer (vide = racine projet)"),
    settings: WebSettings = Depends(_get_settings),
) -> TexFilesResponse:
    """Liste tous les fichiers .md sous `dir`, récursivement.

    Filtre :
    - les répertoires cachés (commençant par `.`) ;
    - build/, node_modules/, .git/, .venv/, .latex-correct/, dist/.
    """
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")

    base = (project_dir / dir).resolve() if dir else project_dir
    try:
        base.relative_to(project_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Chemin invalide") from exc
    if not base.is_dir():
        raise HTTPException(status_code=404, detail=f"Répertoire introuvable : {dir}")

    excluded_dirs = {"build", "node_modules", ".git", ".venv", ".latex-correct", "dist"}
    files: list[TexFileInfo] = []
    for f in sorted(base.rglob("*.md")):
        rel = f.relative_to(project_dir)
        if any(p.startswith(".") or p in excluded_dirs for p in rel.parts):
            continue
        try:
            size = f.stat().st_size
            lines = f.read_bytes().count(b"\n") + 1
        except OSError:
            continue
        files.append(TexFileInfo(path=str(rel), size=size, lines=lines))
    return TexFilesResponse(files=files)
