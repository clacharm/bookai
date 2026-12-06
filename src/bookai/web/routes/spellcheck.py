"""Endpoint de vérification orthographique en ligne pour l'éditeur (I8b, v0.16)."""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from bookai import spellcheck
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}", tags=["spellcheck"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


class SpellcheckRequest(BaseModel):
    """Contenu courant de l'éditeur (pas forcément enregistré)."""

    path: str = Field(description="Chemin du fichier .tex relatif au projet (config, décisions)")
    text: str
    picky: bool = False
    engine: str = Field("languagetool", description="languagetool (grammaire, ~2 s) ou hunspell (orthographe, rapide)")


class SpellIssueInfo(BaseModel):
    start: int
    end: int
    original: str
    replacements: list[str]
    message: str
    provider: str
    paragraph: int


class SpellcheckResponse(BaseModel):
    issues: list[SpellIssueInfo] = Field(default_factory=list)
    n_paragraphs: int = 0
    language: str = "fr"
    engine: str = "languagetool"
    duration_ms: int = 0
    pending: int = 0  # mots dont les suggestions arrivent (hunspell) : l'éditeur repasse


@router.post("/spellcheck", response_model=SpellcheckResponse)
def spellcheck_text(
    slug: str,
    req: SpellcheckRequest,
    settings: WebSettings = Depends(_get_settings),
) -> SpellcheckResponse:
    """Fautes probables (LanguageTool) dans le texte hors LaTeX, positions dans le source."""
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    target = (project_dir / req.path).resolve()
    try:
        target.relative_to(project_dir)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Chemin invalide") from exc
    if Path(req.path).suffix.lower() != ".tex":
        raise HTTPException(status_code=400, detail="Seuls les fichiers .tex sont vérifiés")
    if req.engine not in spellcheck.ENGINES:
        raise HTTPException(status_code=400, detail=f"Moteur inconnu : {req.engine}")
    try:
        result = spellcheck.check_source(req.text, target, engine=req.engine, picky=req.picky)
    except ValueError as exc:
        raise HTTPException(status_code=413, detail=str(exc)) from exc
    except spellcheck.SpellcheckUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    return SpellcheckResponse(
        issues=[SpellIssueInfo(**vars(i)) for i in result.issues],
        n_paragraphs=result.n_paragraphs,
        language=result.language,
        engine=result.engine,
        duration_ms=result.duration_ms,
        pending=result.pending,
    )
