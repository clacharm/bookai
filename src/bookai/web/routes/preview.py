"""Aperçu compilé d'une figure TikZ / circuitikz (I8d, v0.16)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from bookai import documents, preview
from bookai.config import load_book_toml
from bookai.errors import LatexCompileError
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}", tags=["preview"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


class TikzPreviewRequest(BaseModel):
    path: str = Field(
        description="Fichier .tex édité (relatif au projet) : choisit le main/tome dont on prend le préambule"
    )
    code: str = Field(description="Environnement tikzpicture ou circuitikz complet")


class TikzPreviewResponse(BaseModel):
    success: bool
    svg: str | None = None
    png_base64: str | None = None
    cached: bool = False
    duration_ms: int = 0
    log_tail: str = ""
    key: str = ""
    engine: str = ""


@router.post("/preview-tikz", response_model=TikzPreviewResponse)
def preview_tikz(
    slug: str,
    req: TikzPreviewRequest,
    settings: WebSettings = Depends(_get_settings),
) -> TikzPreviewResponse:
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    try:
        (project_dir / req.path).resolve().relative_to(project_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Chemin invalide") from exc
    if Path(req.path).suffix.lower() not in {".tex", ".sty"}:
        raise HTTPException(status_code=400, detail="Aperçu réservé aux fichiers .tex")
    cfg = load_book_toml(project_dir / "book.toml")
    try:
        res = preview.render_tikz(project_dir, cfg, req.path, req.code, env=documents.project_env(project_dir, cfg))
    except LatexCompileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return TikzPreviewResponse(**vars(res))
