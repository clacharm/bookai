"""Bibliothèque : liste des livres avec livrables, couvertures, mots-clés, lecture."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel

from bookai import apple_books, library
from bookai.compile_runner import title_to_filename
from bookai.config import load_book_toml
from bookai.errors import ConfigError
from bookai.series_layout import group_of
from bookai.titles import resolve_title
from bookai.web.scanner import find_project_dirs, resolve_project_dir, slug_for
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/library", tags=["library"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


class TranslationCard(BaseModel):
    lang: str
    title: str
    pdf: str | None = None
    epub: str | None = None
    translated: int = 0
    total: int = 0


class BookCard(BaseModel):
    id: str  # slug, ou « slug#dossier-du-tome » pour un tome d'un projet multi-volume
    slug: str
    volume_dir: str | None = None
    collection: str | None = None
    parent_collection: str | None = None  # collection mère d'une sous-collection
    collection_rank: int | None = None  # rang de la sous-collection dans sa collection mère
    volume: int | None = None  # rang de tri dans la collection
    volume_label: str | None = None  # « Tome 3 »
    group: str | None
    kind: str  # livre | fascicule | article | autre
    title: str
    subtitle: str | None
    author: str | None
    keywords: list[str]
    color: str
    has_cover: bool
    formats: dict[str, str | None]  # pdf | liseuse | epub -> chemin relatif au projet
    translations: list[TranslationCard] = []  # une pastille par langue
    student_pdf: str | None = None  # version étudiant du volume relié


class KeywordsRequest(BaseModel):
    keywords: list[str]


@router.get("", response_model=list[BookCard])
def list_books(settings: WebSettings = Depends(_get_settings)) -> list[BookCard]:
    """Tous les livres avec leurs livrables ; les recueils de documents sans tomes sont exclus."""
    cards: list[BookCard] = []
    root = settings.books_root.resolve()
    for project_dir in find_project_dirs(settings.books_root):
        try:
            cfg = load_book_toml(project_dir / "book.toml")
            if not library.in_library(cfg):
                continue
            books = library.describe_all(project_dir)
        except ConfigError:
            continue
        group = group_of(root, project_dir, cfg)
        slug = slug_for(settings.books_root, project_dir)
        for book in books:
            cards.append(
                BookCard(
                    id=f"{slug}#{book.volume_dir}" if book.volume_dir else slug,
                    slug=slug,
                    volume_dir=book.volume_dir,
                    collection=book.collection,
                    volume=book.volume,
                    volume_label=book.volume_label,
                    group=group,
                    parent_collection=book.parent_collection,
                    collection_rank=book.collection_rank,
                    kind=book.kind,
                    title=book.title,
                    subtitle=book.subtitle,
                    author=book.author,
                    keywords=book.keywords,
                    color=book.color,
                    has_cover=book.has_cover,
                    formats=book.deliverables.as_dict(),
                    translations=[TranslationCard.model_validate(t) for t in book.translations],
                    student_pdf=book.student_pdf,
                )
            )

    # Les tomes d'une collection se suivent (ordre des tomes) ; un livre isolé se classe par son titre.
    # Dans une collection mère, les sous-collections suivent leur rang, puis l'ordre alphabétique.
    def key(c: BookCard) -> tuple[str, int, int, str, int, str]:
        ranked = c.parent_collection is not None and c.collection_rank is not None
        return (
            (c.parent_collection or c.collection or c.title).casefold(),
            0 if ranked or not c.parent_collection else 1,
            c.collection_rank if ranked and c.collection_rank is not None else 0,
            (c.collection or "").casefold() if c.parent_collection else "",
            c.volume if c.volume is not None else 0,
            c.title.casefold(),
        )

    return sorted(cards, key=key)


def split_id(book_id: str) -> tuple[str, str | None]:
    """« slug#tome » -> (slug, tome) ; « slug » -> (slug, None)."""
    slug, _, volume = book_id.partition("#")
    return slug, volume or None


def _project(slug: str, settings: WebSettings):  # type: ignore[no-untyped-def]
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    return project_dir, load_book_toml(project_dir / "book.toml")


class BulkKeywordsRequest(BaseModel):
    slugs: list[str]
    add: list[str] = []
    remove: list[str] = []


class BulkKeywordsResponse(BaseModel):
    updated: dict[str, list[str]]  # slug -> mots-clés après modification
    failed: dict[str, str] = {}  # slug -> raison


class SeriesIssueOut(BaseModel):
    level: str  # erreur | avertissement
    series: str
    message: str


@router.get("/series-issues", response_model=list[SeriesIssueOut])
def series_issues(settings: WebSettings = Depends(_get_settings)) -> list[SeriesIssueOut]:
    """Cohérence des séries (rangs en double ou manquants, mots de rang différents)."""
    from bookai.series import check_series

    return [
        SeriesIssueOut(level=i.level, series=i.series, message=i.message) for i in check_series(settings.books_root)
    ]


@router.post("/keywords", response_model=BulkKeywordsResponse)
def bulk_keywords(req: BulkKeywordsRequest, settings: WebSettings = Depends(_get_settings)) -> BulkKeywordsResponse:
    """Ajoute/retire des mots-clés à un ensemble de livres ; un échec n'interrompt pas les autres."""
    result = BulkKeywordsResponse(updated={})
    for slug in dict.fromkeys(split_id(i)[0] for i in req.slugs):  # les tomes partagent les mots-clés du projet
        project_dir = resolve_project_dir(settings.books_root, slug)
        if project_dir is None:
            result.failed[slug] = "projet introuvable"
            continue
        try:
            result.updated[slug] = library.update_keywords(project_dir, req.add, req.remove)
        except (ConfigError, OSError) as exc:
            result.failed[slug] = str(exc)
    return result


class ExportBooksRequest(BaseModel):
    slugs: list[str]
    format: str = "pdf"  # pdf | liseuse | epub


class ExportBooksResponse(BaseModel):
    exported: list[str]  # titres envoyés à Livres
    skipped: dict[str, str] = {}  # slug -> raison
    stale: list[str] = []  # titres dont le fichier envoyé est plus ancien que le PDF normal ou les sources
    previous: dict[str, list[str]] = {}  # titre -> copies déjà dans Livres (à supprimer à la main)


def _open_in_books(paths: list[Path]) -> None:
    """Importe les fichiers dans l'app Livres (macOS) ; iCloud les synchronise ensuite vers l'iPad."""
    subprocess.run(["open", "-a", "Books", *map(str, paths)], check=True, timeout=60)


@router.post("/export-books", response_model=ExportBooksResponse)
def export_to_books(req: ExportBooksRequest, settings: WebSettings = Depends(_get_settings)) -> ExportBooksResponse:
    """Envoie les PDF/EPUB des livres choisis dans Livres (macOS), nommés d'après le titre du livre."""
    if req.format not in ("pdf", "liseuse", "epub"):
        raise HTTPException(status_code=422, detail=f"Format inconnu : {req.format}")
    if sys.platform != "darwin":
        raise HTTPException(status_code=501, detail="L'export vers Livres n'existe que sous macOS")
    staging = Path(tempfile.gettempdir()) / "bookai-export-books"
    shutil.rmtree(staging, ignore_errors=True)
    staging.mkdir(parents=True)
    result = ExportBooksResponse(exported=[])
    files: list[Path] = []
    in_books = apple_books.index(apple_books.read_library())
    for book_id in dict.fromkeys(req.slugs):
        slug, volume = split_id(book_id)
        project_dir = resolve_project_dir(settings.books_root, slug)
        if project_dir is None:
            result.skipped[book_id] = "projet introuvable"
            continue
        try:
            cfg = load_book_toml(project_dir / "book.toml")
            volume_dir = None
            if volume is not None:
                found = library.volume_cfg(cfg, project_dir, volume)
                if found is None:
                    result.skipped[book_id] = "tome introuvable"
                    continue
                cfg, volume_dir = found
            deliverables = library.find_deliverables(project_dir, cfg, is_volume=volume is not None).as_dict()
            # Repli : la liseuse retombe sur le PDF, l'EPUB n'a pas de repli.
            rel = deliverables[req.format] or (deliverables["pdf"] if req.format == "liseuse" else None)
            if rel is None:
                result.skipped[book_id] = f"pas de {req.format} compilé"
                continue
            source = project_dir / rel
            pdf_rel = deliverables["pdf"]
            title = resolve_title(project_dir, cfg)[0]
            older_than_pdf = (
                req.format != "pdf" and pdf_rel and (project_dir / pdf_rel).stat().st_mtime > source.stat().st_mtime
            )
            if older_than_pdf or library.pdf_outdated(project_dir, source, volume_dir=volume_dir):
                result.stale.append(title)
        except ConfigError as exc:
            result.skipped[book_id] = str(exc)
            continue
        target = staging / f"{title_to_filename(title)}{source.suffix}"
        shutil.copyfile(source, target)
        files.append(target)
        result.exported.append(title)
        previous = [
            c.path.name
            for c in apple_books.copies_of(in_books, title, target.stem)
            if c.path.suffix.lower() == source.suffix.lower()
        ]
        if previous:
            result.previous[title] = previous
    if files:
        try:
            _open_in_books(files)
        except (OSError, subprocess.SubprocessError) as exc:
            raise HTTPException(status_code=502, detail=f"Ouverture de Livres impossible : {exc}") from exc
    return result


class BooksStateModel(BaseModel):
    state: str  # absent | a_jour | perime
    copies: list[str] = []  # fichiers dans Livres, du plus ancien au plus récent
    sent: float | None = None  # dernier envoi (epoch)


class BooksStatusResponse(BaseModel):
    available: bool  # app Livres présente (backend sous macOS)
    books: dict[str, BooksStateModel] = {}  # id de la carte -> état dans Livres


@router.get("/books-status", response_model=BooksStatusResponse)
def books_status(settings: WebSettings = Depends(_get_settings)) -> BooksStatusResponse:
    """État de chaque livre dans l'app Livres : absent, à jour, ou PDF recompilé depuis l'envoi."""
    if sys.platform != "darwin":
        return BooksStatusResponse(available=False)
    found = apple_books.index(apple_books.read_library())
    result = BooksStatusResponse(available=True)
    for card in list_books(settings):
        project_dir = resolve_project_dir(settings.books_root, card.slug)
        pdf_rel = card.formats.get("pdf")
        pdf = project_dir / pdf_rel if project_dir is not None and pdf_rel else None
        copies = [
            c
            for c in apple_books.copies_of(found, card.title, title_to_filename(card.title))
            if c.path.suffix.lower() == ".pdf"
        ]
        st = apple_books.state(pdf, copies)
        result.books[card.id] = BooksStateModel(state=st.state, copies=st.copies, sent=st.sent)
    return result


@router.get("/{slug}/cover")
def get_cover(slug: str, volume: str | None = None, settings: WebSettings = Depends(_get_settings)) -> FileResponse:
    """Couverture : image explicite, sinon vignette de la page 1 du PDF (``volume`` : dossier du tome)."""
    project_dir, cfg = _project(slug, settings)
    volume_dir = None
    if volume is not None:
        found = library.volume_cfg(cfg, project_dir, volume)
        if found is None:
            raise HTTPException(status_code=404, detail=f"Tome introuvable : {volume}")
        cfg, volume_dir = found
    path = library.cover_path(project_dir, cfg, volume_dir=volume_dir)
    if path is None:
        raise HTTPException(status_code=404, detail="Pas de couverture")
    return FileResponse(path, headers={"Cache-Control": "no-cache"})


@router.put("/{slug}/keywords", response_model=KeywordsRequest)
def put_keywords(slug: str, req: KeywordsRequest, settings: WebSettings = Depends(_get_settings)) -> KeywordsRequest:
    """Remplace les mots-clés du livre ([library].keywords du book.toml)."""
    project_dir, _ = _project(slug, settings)
    return KeywordsRequest(keywords=library.set_keywords(project_dir, req.keywords))
