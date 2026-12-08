"""Endpoint compilation."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException

from bookai import documents, epub
from bookai.chapter_compile import compile_chapter
from bookai.compile_lock import CompileBusy, compile_slot
from bookai.compile_runner import latexmk_available, run_latexmk_variant, run_prebuild, title_to_filename
from bookai.config import BookaiConfig, load_book_toml
from bookai.errors import LatexCompileError
from bookai.series import prepare_series_file
from bookai.titles import compilation_title
from bookai.web.models import (
    CompileChapterRequest,
    CompileChapterResponse,
    CompileRequest,
    CompileResponse,
    EpubCheckMessageModel,
    EpubCheckReportModel,
)
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}", tags=["compile"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


@contextmanager
def compile_guard(project_dir: Path) -> Iterator[None]:
    """Un seul latexmk à la fois par projet : la seconde demande reçoit un 409.

    Deux compilations simultanées dans le même dossier produisent des échecs
    fantômes (``.bcf`` tronqué, log et PDF écrits par deux processus).
    """
    try:
        with compile_slot(project_dir):
            yield
    except CompileBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/compile", response_model=CompileResponse)
def compile_project(
    slug: str,
    req: CompileRequest,
    settings: WebSettings = Depends(_get_settings),
) -> CompileResponse:
    """Compile un projet (ou un tome précis si multi-volume)."""
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    with compile_guard(project_dir):
        return _compile_project(project_dir, slug, req, settings)


def _compile_project(project_dir: Path, slug: str, req: CompileRequest, settings: WebSettings) -> CompileResponse:
    cfg = load_book_toml(project_dir / "book.toml")
    versions = [v.name for v in cfg.latex.versions]
    if req.variant not in ("standard", "ereader", "epub", *versions):
        raise HTTPException(status_code=400, detail=f"Variante inconnue : {req.variant}")
    if req.variant == "epub" and not epub.tex4ebook_available():
        raise HTTPException(status_code=500, detail="tex4ebook n'est pas installé (TeX Live)")
    if req.variant != "epub" and not latexmk_available():
        raise HTTPException(status_code=500, detail="latexmk n'est pas installé")

    main = project_dir / cfg.latex.main
    if req.tome and cfg.structure.mode == "multi-volume":
        main = project_dir / req.tome / Path(cfg.latex.main).name

    if not main.is_file():
        raise HTTPException(status_code=400, detail=f"Main introuvable : {main}")

    prepare_series_file(project_dir, cfg, main)
    # Chaque tome utilise son propre titre ; les recueils gardent leurs noms de documents.
    title_stem = title_to_filename(compilation_title(project_dir, cfg, main) or "") or None
    if req.variant == "epub":
        return _compile_epub(
            project_dir,
            epub.epub_source(project_dir, cfg, main),
            req.tome,
            settings,
            cfg.latex.timeout,
            documents.project_env(project_dir, cfg),
            title_stem,
        )
    try:
        failed = run_prebuild(
            project_dir,
            cfg.latex.prebuild,
            cfg.latex.command,
            cfg.latex.timeout,
            documents.project_env(project_dir, cfg),
        )
        if failed is not None:
            return CompileResponse(
                success=False,
                duration_seconds=failed.duration_seconds,
                return_code=failed.return_code,
                log_tail=failed.log_tail,
                pdf_path=None,
            )
        result = run_latexmk_variant(
            main,
            cfg.latex.command,
            variant=req.variant,
            timeout=cfg.latex.timeout,
            env=documents.project_env(project_dir, cfg),
            versions=cfg.latex.versions,
            **({"output_stem": title_stem} if title_stem else {}),
        )
    except LatexCompileError as exc:
        # Timeout latexmk : 504 explicite plutot qu'un 500 opaque. Les
        # fichiers auxiliaires sont conserves, une relance repart d'eux.
        raise HTTPException(
            status_code=504,
            detail=(
                f"{exc} — compilation interrompue. Relancez (les fichiers "
                f"auxiliaires sont conservés) ou augmentez [latex].timeout "
                f"dans book.toml (actuel : {cfg.latex.timeout}s)."
            ),
        ) from exc
    pdf_path: str | None = None
    if result.pdf_name:  # PDF produit meme en cas d'erreurs (nonstopmode)
        pdf_path = (main.parent / result.pdf_name).resolve().relative_to(project_dir).as_posix()
    translations = compile_translations(project_dir, cfg) if req.translations and req.variant == "standard" else []
    return CompileResponse(
        success=result.success and all(t["success"] for t in translations),
        duration_seconds=result.duration_seconds + sum(t["duration_seconds"] for t in translations),
        return_code=result.return_code,
        log_tail=result.log_tail,
        pdf_path=pdf_path,
        translations=translations,
    )


def compile_translations(project_dir: Path, cfg: BookaiConfig) -> list[dict[str, Any]]:
    """Chaque traduction déclarée : sources régénérées puis ``livre-<langue>.pdf`` (après l'original)."""
    from bookai.translation import build as translation_build
    from bookai.translation.workspace import TranslationError, Workspace

    done: list[dict[str, Any]] = []
    for t in cfg.translations:
        try:
            r = translation_build.build(Workspace(project_dir, t.lang))
            done.append(
                {
                    "lang": t.lang,
                    "pdf_path": r.pdf,
                    "success": bool(r.compiled),
                    "log_tail": r.log_tail,
                    "duration_seconds": r.duration_seconds,
                    "warnings": r.warnings,
                }
            )
        except TranslationError as exc:
            done.append(
                {"lang": t.lang, "pdf_path": None, "success": False, "log_tail": str(exc), "duration_seconds": 0}
            )
    return done


def _compile_epub(
    project_dir: Path,
    main: Path,
    tome: str | None,
    settings: WebSettings,
    timeout: int,
    env: dict[str, str] | None,
    title: str | None = None,
) -> CompileResponse:
    try:
        result = epub.export_epub(
            project_dir,
            main,
            tome=tome,
            epubcheck_jar=epub.find_epubcheck(settings.books_root),
            timeout=timeout,
            base_env=env,
            title=title,
        )
    except LatexCompileError as exc:
        raise HTTPException(status_code=504, detail=f"{exc} — export EPUB interrompu.") from exc
    report = None
    if result.report is not None:
        report = EpubCheckReportModel(
            valid=result.report.valid,
            fatals=result.report.fatals,
            errors=result.report.errors,
            warnings=result.report.warnings,
            messages=[EpubCheckMessageModel(**vars(m)) for m in result.report.messages],
        )
    epub_path = result.epub_path.relative_to(project_dir).as_posix() if result.epub_path else None
    return CompileResponse(
        success=result.success,
        duration_seconds=result.duration_seconds,
        return_code=result.return_code,
        log_tail=result.log_tail,
        epub_path=epub_path,
        epubcheck=report,
    )


@router.post("/compile-chapter", response_model=CompileChapterResponse)
def compile_project_chapter(
    slug: str,
    req: CompileChapterRequest,
    settings: WebSettings = Depends(_get_settings),
) -> CompileChapterResponse:
    """v0.9 : compile un seul chapitre via wrapper LaTeX genere.

    Permet une preview rapide d'un chapitre isole sans recompiler tout
    le livre. Le wrapper est conserve entre appels pour reutiliser les
    fichiers auxiliaires latexmk.
    """
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    with compile_guard(project_dir):
        return _compile_project_chapter(project_dir, slug, req)


def _compile_project_chapter(project_dir: Path, slug: str, req: CompileChapterRequest) -> CompileChapterResponse:
    if not latexmk_available():
        raise HTTPException(status_code=500, detail="latexmk n'est pas installé")

    cfg = load_book_toml(project_dir / "book.toml")
    main = project_dir / cfg.latex.main
    if req.tome and cfg.structure.mode == "multi-volume":
        main = project_dir / req.tome / Path(cfg.latex.main).name
    if not main.is_file():
        raise HTTPException(status_code=400, detail=f"Main introuvable : {main}")

    # Resolution du chapitre : si relpath fourni, on l'interprete par
    # rapport au dossier du main.tex (cas le plus naturel quand le
    # frontend selectionne un chapitre dans le tome courant). Si le
    # chemin n'existe pas la, on retombe sur la racine du projet.
    chap_arg = Path(req.chapter)
    workdir = main.parent
    if chap_arg.is_absolute():
        chapter_path = chap_arg
    elif (workdir / chap_arg).is_file():
        chapter_path = workdir / chap_arg
    else:
        chapter_path = project_dir / chap_arg

    # Garde-fou : le chapitre doit etre sous la racine du projet
    try:
        chapter_path.resolve().relative_to(project_dir)
    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=f"Chapitre hors du projet : {chapter_path}",
        ) from exc

    if req.variant not in ("standard", "ereader"):
        raise HTTPException(status_code=400, detail=f"Variante inconnue : {req.variant}")
    try:
        result = compile_chapter(
            main,
            chapter_path,
            cfg.latex.command,
            variant=req.variant,
            timeout=cfg.latex.timeout,
            env=documents.project_env(project_dir, cfg),
        )
    except LatexCompileError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    pdf_url: str | None = None
    if result.pdf_path is not None:
        rel = result.pdf_path.resolve().relative_to(project_dir).as_posix()
        pdf_url = f"/api/projects/{slug}/files/{quote(rel)}/raw"

    wrapper_rel = result.wrapper_path.resolve().relative_to(project_dir).as_posix()

    return CompileChapterResponse(
        success=result.success,
        duration_seconds=result.duration_seconds,
        return_code=result.return_code,
        log_tail=result.log_tail,
        pdf_url=pdf_url,
        wrapper_relpath=wrapper_rel,
    )
