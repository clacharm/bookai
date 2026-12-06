"""Endpoint audit document via TeXtidote.

Analyse structure/style document-level (par opposition à la correction par
paragraphe). Si le binaire TeXtidote n'est pas installé, on renvoie une
réponse ``available=False`` (200) plutôt qu'une erreur, pour un affichage
propre côté GUI.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from bookai.config import load_book_toml
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}", tags=["audit"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


class AuditWarningModel(BaseModel):
    """Un avertissement TeXtidote localisé."""

    line: int
    column: int
    end_line: int
    end_column: int
    message: str
    suggestions: list[str] = Field(default_factory=list)


class AuditResponse(BaseModel):
    """Résultat d'un audit TeXtidote sur un fichier."""

    available: bool
    file: str
    n_warnings: int = 0
    warnings: list[AuditWarningModel] = Field(default_factory=list)
    message: str | None = None


@router.get("/audit", response_model=AuditResponse)
def audit_file(
    slug: str,
    file: str = Query("", description="Chemin relatif du .tex (vide = main du book.toml)"),
    lang: str = Query("", description="Langue (vide = celle du book.toml, sinon 'fr')"),
    settings: WebSettings = Depends(_get_settings),
) -> AuditResponse:
    """Lance TeXtidote sur un fichier ``.tex`` du projet."""
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")

    cfg = load_book_toml(project_dir / "book.toml")
    rel = file or cfg.latex.main
    target = (project_dir / rel).resolve()
    try:
        target.relative_to(project_dir)
    except ValueError:
        raise HTTPException(status_code=400, detail="Chemin invalide") from None
    if not target.is_file():
        raise HTTPException(status_code=404, detail=f"Fichier introuvable : {rel}")

    language = lang or cfg.project.language or "fr"

    # Import lazy : latex-correct peut être absent en théorie.
    try:
        from latex_correct.audit import (
            TextidoteNotAvailable,
            run_textidote_audit,
        )
    except ImportError as exc:
        raise HTTPException(status_code=500, detail=f"latex-correct indisponible : {exc}") from exc

    try:
        result = run_textidote_audit(target, language=language)
    except TextidoteNotAvailable as exc:
        return AuditResponse(available=False, file=rel, message=str(exc))
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"Audit échec : {exc}") from exc

    return AuditResponse(
        available=True,
        file=rel,
        n_warnings=result.n_warnings,
        warnings=[
            AuditWarningModel(
                line=w.line,
                column=w.column,
                end_line=w.end_line,
                end_column=w.end_column,
                message=w.message,
                suggestions=list(w.suggestions),
            )
            for w in result.warnings
        ],
    )
