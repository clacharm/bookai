"""Recherche plein texte dans les fichiers d'un projet (I4, v0.16)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from bookai import search as search_mod
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}", tags=["search"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


class SearchHitInfo(BaseModel):
    line: int
    col: int
    end_col: int
    text: str


class FileHitsInfo(BaseModel):
    path: str
    hits: list[SearchHitInfo]


class SearchResponse(BaseModel):
    query: str
    files: list[FileHitsInfo] = Field(default_factory=list)
    n_hits: int = 0
    n_files: int = 0
    n_scanned: int = 0
    truncated: bool = False
    duration_ms: int = 0


@router.get("/search", response_model=SearchResponse)
def search_project(
    slug: str,
    q: str = Query(..., min_length=1, description="Texte ou expression régulière"),
    regex: bool = Query(False, description="Interpréter q comme une regex Python"),
    case: bool = Query(False, description="Sensible à la casse"),
    word: bool = Query(False, description="Mot entier"),
    ext: str = Query("tex", description="Extensions séparées par des virgules : tex,md,bib,sty,cls,toml,txt"),
    dir: str = Query("", description="Sous-répertoire (vide = tout le projet)"),
    max: int = Query(search_mod.MAX_HITS, ge=1, le=search_mod.MAX_HITS),
    settings: WebSettings = Depends(_get_settings),
) -> SearchResponse:
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    if dir:
        base = (project_dir / dir).resolve()
        try:
            base.relative_to(project_dir)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="Chemin invalide") from exc
    exts = tuple(e.strip().lower() for e in ext.split(",") if e.strip())
    unknown = [e for e in exts if e not in search_mod.SEARCHABLE_EXTENSIONS]
    if unknown:
        raise HTTPException(status_code=400, detail=f"Extension inconnue : {', '.join(unknown)}")
    try:
        res = search_mod.search_project(
            project_dir,
            q,
            regex=regex,
            case=case,
            word=word,
            exts=exts or search_mod.DEFAULT_EXTENSIONS,
            subdir=dir,
            max_hits=max,
        )
    except search_mod.SearchError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return SearchResponse(
        query=res.query,
        files=[FileHitsInfo(path=f.path, hits=[SearchHitInfo(**vars(h)) for h in f.hits]) for f in res.files],
        n_hits=res.n_hits,
        n_files=res.n_files,
        n_scanned=res.n_scanned,
        truncated=res.truncated,
        duration_ms=res.duration_ms,
    )
