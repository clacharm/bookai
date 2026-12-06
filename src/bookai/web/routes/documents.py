"""Endpoints des projets « recueil de documents » (supports de cours multi-versions)."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException

from bookai import documents
from bookai.compile_runner import latexmk_available
from bookai.config import BookaiConfig, load_book_toml
from bookai.errors import LatexCompileError
from bookai.web.models import (
    CompileDocumentRequest,
    CompileResponse,
    DocumentModel,
    DocumentsResponse,
    DocumentVariantModel,
    TaskResponse,
)
from bookai.web.routes.compile import compile_guard
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}", tags=["documents"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


def _project(slug: str, settings: WebSettings) -> tuple[Path, BookaiConfig]:
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    return project_dir, load_book_toml(project_dir / "book.toml")


@router.get("/documents", response_model=DocumentsResponse)
def list_documents(slug: str, settings: WebSettings = Depends(_get_settings)) -> DocumentsResponse:
    """Documents autonomes du projet, avec l'état de chaque PDF par version."""
    project_dir, cfg = _project(slug, settings)
    if cfg.documents is None:
        return DocumentsResponse(enabled=False)
    return DocumentsResponse(
        enabled=True,
        variants=[DocumentVariantModel(name=v.name, label=v.label or v.name) for v in cfg.documents.variants],
        documents=[DocumentModel(**asdict(d)) for d in documents.discover_documents(project_dir, cfg)],
        tasks=sorted(cfg.tasks),
    )


@router.post("/documents/compile", response_model=CompileResponse)
def compile_document(
    slug: str, req: CompileDocumentRequest, settings: WebSettings = Depends(_get_settings)
) -> CompileResponse:
    """Compile un document dans une version (PDF nommé comme par le Makefile du projet)."""
    project_dir, cfg = _project(slug, settings)
    if not latexmk_available():
        raise HTTPException(status_code=500, detail="latexmk n'est pas installé")
    try:
        with compile_guard(project_dir):
            result = documents.compile_document(project_dir, cfg, req.path, req.variant)
    except documents.DocumentError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LatexCompileError as exc:
        raise HTTPException(status_code=504, detail=f"{exc} — compilation interrompue.") from exc
    pdf_path = None
    if result.pdf_name:
        pdf_path = (Path(req.path).parent / result.pdf_name).as_posix()
    return CompileResponse(
        success=result.success,
        duration_seconds=result.duration_seconds,
        return_code=result.return_code,
        log_tail=result.log_tail,
        pdf_path=pdf_path,
    )


@router.post("/tasks/{name}", response_model=TaskResponse)
def run_task(slug: str, name: str, settings: WebSettings = Depends(_get_settings)) -> TaskResponse:
    """Lance une tâche déclarée dans [tasks] du book.toml (à la racine du projet)."""
    project_dir, cfg = _project(slug, settings)
    if name not in cfg.tasks:
        raise HTTPException(status_code=404, detail=f"Tâche inconnue : {name}")
    try:
        result = documents.run_task(project_dir, cfg, name)
    except LatexCompileError as exc:
        raise HTTPException(status_code=504, detail=str(exc)) from exc
    return TaskResponse(**asdict(result))
