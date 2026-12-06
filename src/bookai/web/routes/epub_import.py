"""Import d'un EPUB envoyé par l'interface : le corps de la requête est le fichier lui-même (pas de multipart)."""

from __future__ import annotations

import re
import tempfile
from dataclasses import asdict
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool

from bookai import socle
from bookai.epub_import import EpubImportError, default_slug, import_epub
from bookai.epub_import.reader import read_epub
from bookai.web.models import GitResultModel
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects", tags=["import"])

MAX_EPUB_BYTES = 500 * 1024 * 1024
SLUG_RE = re.compile(r"^[a-z0-9_-]{1,64}$")


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


def _run_import(data: bytes, filename: str, slug: str | None, root: Path) -> tuple[str, dict[str, Any]]:
    with tempfile.TemporaryDirectory(prefix="bookai-epub-") as tmp:
        epub = Path(tmp) / (Path(filename).name or "livre.epub")
        epub.write_bytes(data)
        chosen = slug or default_slug(epub, read_epub(epub).metadata.title)
        if not SLUG_RE.match(chosen):
            raise HTTPException(status_code=400, detail=f"Slug invalide : {chosen}. Format attendu : [a-z0-9_-]+")
        dest = root / chosen
        if dest.exists():
            raise HTTPException(status_code=409, detail=f"Le répertoire {dest} existe déjà")
        root.mkdir(parents=True, exist_ok=True)
        report = import_epub(epub, dest)
    return chosen, report.to_dict()


@router.post("/import-epub", status_code=201)
async def import_epub_route(
    request: Request,
    slug: str | None = Query(default=None, max_length=64),
    filename: str = Query(default="livre.epub", max_length=255),
    settings: WebSettings = Depends(_get_settings),
) -> dict[str, Any]:
    """Crée ``<racine>/<slug>`` à partir de l'EPUB envoyé ; renvoie le rapport d'import."""
    if slug is not None and not SLUG_RE.match(slug):
        raise HTTPException(status_code=400, detail=f"Slug invalide : {slug}. Format attendu : [a-z0-9_-]+")
    declared = int(request.headers.get("content-length") or 0)
    if declared > MAX_EPUB_BYTES:
        raise HTTPException(status_code=413, detail="EPUB trop volumineux (500 Mo au plus)")
    chunks: list[bytes] = []
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        if size > MAX_EPUB_BYTES:
            raise HTTPException(status_code=413, detail="EPUB trop volumineux (500 Mo au plus)")
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(status_code=400, detail="Corps vide : envoyez le fichier EPUB")
    try:
        chosen, report = await run_in_threadpool(_run_import, data, filename, slug, settings.books_root)
    except EpubImportError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    inv = socle.publish_inventory(settings.books_root, f"inventaire : {chosen} (import EPUB)")
    return {
        "slug": chosen,
        "report": report,
        "socle": GitResultModel(**asdict(inv)).model_dump() if inv else None,
    }
