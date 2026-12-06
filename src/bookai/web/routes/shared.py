"""Endpoints pour la bibliotheque _shared/ (configs et modeles partages)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from bookai.web.models import TexFileInfo, TexFilesResponse
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/shared", tags=["shared"])

# Extensions textuelles supportees pour read/write
_TEXT_EXTS = {".sty", ".bib", ".md", ".txt", ".tex", ".cls", ".cfg", ".toml", ".yaml", ".yml"}


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


def _shared_root(settings: WebSettings) -> Path:
    """Resolve _shared/ path next to books_root."""
    root = settings.books_root / "_shared"
    return root.resolve()


def _resolve_file(path: str, settings: WebSettings) -> Path:
    """Resolve un chemin dans _shared/ avec garde-fou path traversal."""
    root = _shared_root(settings)
    if not root.is_dir():
        raise HTTPException(status_code=404, detail=f"Bibliotheque _shared/ introuvable : {root}")
    target = (root / path).resolve()
    try:
        target.relative_to(root)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Chemin invalide") from exc
    return target


@router.get("/files", response_model=TexFilesResponse)
def list_files(
    settings: WebSettings = Depends(_get_settings),
) -> TexFilesResponse:
    """Liste tous les fichiers textuels supportes dans _shared/."""
    root = _shared_root(settings)
    if not root.is_dir():
        return TexFilesResponse(files=[])
    files: list[TexFileInfo] = []
    for f in sorted(root.rglob("*")):
        if not f.is_file():
            continue
        if f.suffix.lower() not in _TEXT_EXTS:
            continue
        rel = f.relative_to(root)
        if any(p.startswith(".") for p in rel.parts):
            continue
        try:
            size = f.stat().st_size
            lines = f.read_bytes().count(b"\n") + 1
        except OSError:
            continue
        files.append(TexFileInfo(path=str(rel), size=size, lines=lines))
    return TexFilesResponse(files=files)


@router.get("/files/{path:path}/raw")
def get_file_raw(
    path: str,
    settings: WebSettings = Depends(_get_settings),
) -> PlainTextResponse:
    """Retourne le contenu UTF-8 d'un fichier de _shared/."""
    target = _resolve_file(path, settings)
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"Fichier introuvable : {path}")
    return PlainTextResponse(target.read_text(encoding="utf-8"))


class WriteFileRequest(BaseModel):
    """Corps de requete pour l'ecriture d'un fichier texte."""

    content: str


@router.put("/files/{path:path}/raw")
def put_file_raw(
    path: str,
    req: WriteFileRequest,
    settings: WebSettings = Depends(_get_settings),
) -> dict[str, int | str]:
    """Ecrit le contenu d'un fichier de _shared/ (edition manuelle).

    Refuse les extensions hors _TEXT_EXTS. Ecriture atomique.
    """
    target = _resolve_file(path, settings)
    if target.suffix.lower() not in _TEXT_EXTS:
        raise HTTPException(status_code=400, detail=f"Extension non autorisee : {target.suffix}")
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"Fichier introuvable : {path}")
    tmp = target.with_suffix(target.suffix + ".tmp")
    tmp.write_text(req.content, encoding="utf-8")
    tmp.replace(target)
    return {"path": path, "bytes": len(req.content.encode("utf-8"))}


class CreateFileRequest(BaseModel):
    """Corps de requete pour la creation d'un nouveau fichier."""

    path: str  # chemin relatif a _shared/
    content: str = ""


@router.post("/files", status_code=201)
def create_file(
    req: CreateFileRequest,
    settings: WebSettings = Depends(_get_settings),
) -> dict[str, str | int]:
    """Cree un nouveau fichier dans _shared/."""
    if not req.path.strip():
        raise HTTPException(status_code=400, detail="path requis")
    target = _resolve_file(req.path, settings)
    if target.suffix.lower() not in _TEXT_EXTS:
        raise HTTPException(status_code=400, detail=f"Extension non autorisee : {target.suffix}")
    if target.exists():
        raise HTTPException(status_code=409, detail=f"Existe deja : {req.path}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(req.content, encoding="utf-8")
    return {"path": req.path, "bytes": len(req.content.encode("utf-8"))}


@router.delete("/files/{path:path}")
def delete_file(
    path: str,
    settings: WebSettings = Depends(_get_settings),
) -> dict[str, str]:
    """Supprime un fichier de _shared/. Pas de safety net : c'est definitif."""
    target = _resolve_file(path, settings)
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"Fichier introuvable : {path}")
    target.unlink()
    return {"status": "deleted", "path": path}
