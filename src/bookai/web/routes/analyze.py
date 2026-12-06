"""Endpoints d'analyse statique : références croisées, TODO, terminologie.

Spec fonctionnelle §26 (analyses) et §33 (TODO). Toutes ces analyses sont
locales et sans compilation : elles remontent des problèmes localisés
(fichier:ligne) exploitables par la GUI pour ouvrir la vue correction au
bon endroit.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from bookai.analyze import analyze_terminology, collect_text_from_project
from bookai.analyze_refs import analyze_references, scan_todos
from bookai.analyze_style import analyze_style
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}/analyze", tags=["analyze"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


def _project_dir(slug: str, settings: WebSettings) -> Path:
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    return project_dir


# --- M5 : cache invalide sur l'empreinte des sources --------------------------
# Re-scanner 700+ labels ou re-parser tout le livre a chaque visite est
# inutile si rien n'a change. Empreinte = (nb fichiers, somme des mtime_ns)
# des .tex/.bib : detecte modifications, ajouts et suppressions.

_refs_cache: dict[str, tuple[tuple[int, int], ReferencesResponse]] = {}
# cle : (slug, min_count, top) — les parametres font partie du resultat.
_term_cache: dict[tuple[str, int, int], tuple[tuple[int, int], TerminologyResponse]] = {}


def _sources_fingerprint(root: Path) -> tuple[int, int]:
    files = [p for p in root.rglob("*.tex") if "build" not in p.parts]
    files += [p for p in root.rglob("*.bib") if "build" not in p.parts]
    total_mtime = 0
    for p in files:
        try:
            total_mtime += p.stat().st_mtime_ns
        except OSError:
            continue
    return (len(files), total_mtime)


# --- Références croisées ------------------------------------------------------


class RefIssueModel(BaseModel):
    kind: str
    file: str
    line: int
    name: str
    message: str
    severity: str = "error"  # M6 : error | info


class ReferencesResponse(BaseModel):
    n_labels: int
    n_refs: int
    n_citations: int
    n_bib_entries: int
    n_graphics: int
    n_issues: int
    n_errors: int = 0  # M6 : seuls les 'error' comptent dans le badge rouge
    issues: list[RefIssueModel] = Field(default_factory=list)


@router.get("/references", response_model=ReferencesResponse)
def references(
    slug: str,
    settings: WebSettings = Depends(_get_settings),
) -> ReferencesResponse:
    """Refs cassées, labels orphelins, citations/figures manquantes."""
    project_dir = _project_dir(slug, settings)
    fp = _sources_fingerprint(project_dir)
    cached = _refs_cache.get(slug)
    if cached is not None and cached[0] == fp:
        return cached[1]
    report = analyze_references(project_dir)
    issues = [
        RefIssueModel(
            kind=i.kind,
            file=i.file,
            line=i.line,
            name=i.name,
            message=i.message,
            severity=i.severity,
        )
        for i in report.issues
    ]
    response = ReferencesResponse(
        n_labels=report.n_labels,
        n_refs=report.n_refs,
        n_citations=report.n_citations,
        n_bib_entries=report.n_bib_entries,
        n_graphics=report.n_graphics,
        n_issues=len(report.issues),
        n_errors=sum(1 for i in issues if i.severity == "error"),
        issues=issues,
    )
    _refs_cache[slug] = (fp, response)
    return response


# --- TODO / FIXME -------------------------------------------------------------


class TodoModel(BaseModel):
    file: str
    line: int
    tag: str
    text: str


class TodosResponse(BaseModel):
    n_todos: int
    todos: list[TodoModel] = Field(default_factory=list)


@router.get("/todos", response_model=TodosResponse)
def todos(
    slug: str,
    settings: WebSettings = Depends(_get_settings),
) -> TodosResponse:
    """Scan des ``% TODO`` / ``% FIXME`` dans les sources."""
    items = scan_todos(_project_dir(slug, settings))
    return TodosResponse(n_todos=len(items), todos=[TodoModel(**vars(t)) for t in items])


# --- Terminologie -------------------------------------------------------------


class CaseVariantModel(BaseModel):
    canonical: str
    variants: list[tuple[str, int]]


class TerminologyResponse(BaseModel):
    total_words: int
    top_terms: list[tuple[str, int]] = Field(default_factory=list)
    top_acronyms: list[tuple[str, int]] = Field(default_factory=list)
    case_variants: list[CaseVariantModel] = Field(default_factory=list)
    undefined_acronyms: list[str] = Field(default_factory=list)


@router.get("/terminology", response_model=TerminologyResponse)
def terminology(
    slug: str,
    min_count: int = Query(2, ge=1),
    top: int = Query(30, ge=1, le=200),
    settings: WebSettings = Depends(_get_settings),
) -> TerminologyResponse:
    """Cohérence terminologique plein-livre (casse, acronymes non définis)."""
    project_dir = _project_dir(slug, settings)
    fp = _sources_fingerprint(project_dir)
    cache_key = (slug, min_count, top)
    cached = _term_cache.get(cache_key)
    if cached is not None and cached[0] == fp:
        return cached[1]
    text = collect_text_from_project(project_dir)
    report = analyze_terminology(text, min_count=min_count)
    response = TerminologyResponse(
        total_words=report.total_words,
        top_terms=report.term_counts.most_common(top),
        top_acronyms=report.acronym_counts.most_common(top),
        case_variants=[CaseVariantModel(canonical=k, variants=v) for k, v in report.case_variants.items()],
        undefined_acronyms=report.undefined_acronyms,
    )
    _term_cache[cache_key] = (fp, response)
    return response


# --- C6 : repetitions & lisibilite --------------------------------------------


class OverusedModel(BaseModel):
    word: str
    count: int
    per_1000: float


class RepetitionModel(BaseModel):
    word: str
    file: str
    line: int
    distance: int


class FileStyleModel(BaseModel):
    file: str
    n_words: int
    n_sentences: int
    avg_sentence_words: float
    pct_long_sentences: float
    readability: float | None = None
    overused: list[OverusedModel] = Field(default_factory=list)
    repetitions: list[RepetitionModel] = Field(default_factory=list)


class StyleResponse(BaseModel):
    n_files: int
    n_repetitions_total: int
    files: list[FileStyleModel] = Field(default_factory=list)


_style_cache: dict[str, tuple[tuple[int, int], StyleResponse]] = {}


@router.get("/style", response_model=StyleResponse)
def style(
    slug: str,
    settings: WebSettings = Depends(_get_settings),
) -> StyleResponse:
    """C6 : repetitions rapprochees, mots surutilises, lisibilite par chapitre."""
    project_dir = _project_dir(slug, settings)
    fp = _sources_fingerprint(project_dir)
    cached = _style_cache.get(slug)
    if cached is not None and cached[0] == fp:
        return cached[1]
    report = analyze_style(project_dir)
    response = StyleResponse(
        n_files=len(report.files),
        n_repetitions_total=report.n_repetitions_total,
        files=[
            FileStyleModel(
                file=f.file,
                n_words=f.n_words,
                n_sentences=f.n_sentences,
                avg_sentence_words=f.avg_sentence_words,
                pct_long_sentences=f.pct_long_sentences,
                readability=f.readability,
                overused=[OverusedModel(**vars(o)) for o in f.overused],
                repetitions=[RepetitionModel(**vars(r)) for r in f.repetitions],
            )
            for f in report.files
        ],
    )
    _style_cache[slug] = (fp, response)
    return response
