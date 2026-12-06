"""Endpoint « Dashboard projet » (spec §28).

Agrège en un appel l'état complet d'un livre : Git, dernière compilation,
volumétrie (chapitres, mots), problèmes de références, TODO, décisions de
correction persistées. Réutilise les analyses M5 (déjà mises en cache sur
l'empreinte des sources) — l'appel est donc bon marché après la première
visite.
"""

from __future__ import annotations

import json

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from bookai.web.routes.analyze import references, style, todos
from bookai.web.scanner import get_project_detail, resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}", tags=["dashboard"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


class DashboardResponse(BaseModel):
    # Identité
    name: str
    type: str
    mode: str
    n_volumes: int
    # Volumétrie
    n_tex: int
    n_chapters: int
    n_words: int
    # Git
    git_branch: str | None
    git_n_modified: int
    # Compilation
    last_compile_log: str | None
    last_compile_at: str | None
    # Qualité (références)
    n_ref_errors: int
    n_broken_refs: int
    n_missing_figures: int
    n_orphan_labels: int
    # Travail restant
    n_todos: int
    n_repetitions: int
    # Décisions de correction persistées
    n_decisions_ignored: int
    n_accepted_terms: int


@router.get("/dashboard", response_model=DashboardResponse)
def dashboard(
    slug: str,
    settings: WebSettings = Depends(_get_settings),
) -> DashboardResponse:
    """État complet du livre en un appel (spec §28)."""
    detail = get_project_detail(settings.books_root, slug)
    if detail is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")

    # Analyses (servies par les caches M5 si les sources n'ont pas change).
    refs = references(slug, settings)
    todo_resp = todos(slug, settings)
    style_resp = style(slug, settings)

    by_kind = {"broken-ref": 0, "missing-figure": 0, "orphan-label": 0}
    for issue in refs.issues:
        if issue.kind in by_kind:
            by_kind[issue.kind] += 1

    n_chapters = sum(1 for f in style_resp.files if "/chapitre" in f"/{f.file}")
    n_words = sum(f.n_words for f in style_resp.files)

    # Decisions persistees (.latex-correct/decisions.json)
    n_ignored = 0
    n_terms = 0
    decisions_file = project_dir / ".latex-correct" / "decisions.json"
    if decisions_file.is_file():
        try:
            data = json.loads(decisions_file.read_text(encoding="utf-8"))
            n_ignored = len(data.get("ignored", []))
            n_terms = len(data.get("accepted_terms", []))
        except (OSError, json.JSONDecodeError):
            pass

    return DashboardResponse(
        name=detail.name,
        type=detail.type,
        mode=detail.mode,
        n_volumes=len(detail.volumes),
        n_tex=detail.n_tex,
        n_chapters=n_chapters,
        n_words=n_words,
        git_branch=detail.git.branch,
        git_n_modified=detail.git.n_modified,
        last_compile_log=detail.compile.last_log,
        last_compile_at=(detail.compile.last_modified.isoformat() if detail.compile.last_modified else None),
        n_ref_errors=refs.n_errors,
        n_broken_refs=by_kind["broken-ref"],
        n_missing_figures=by_kind["missing-figure"],
        n_orphan_labels=by_kind["orphan-label"],
        n_todos=todo_resp.n_todos,
        n_repetitions=style_resp.n_repetitions_total,
        n_decisions_ignored=n_ignored,
        n_accepted_terms=n_terms,
    )
