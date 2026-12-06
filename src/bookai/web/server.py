"""Création de l'app FastAPI."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.exception_handlers import http_exception_handler
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException as StarletteHTTPException

from bookai import socle
from bookai.web import startup_sync
from bookai.web.routes import analyze as analyze_routes
from bookai.web.routes import appearance as appearance_routes
from bookai.web.routes import audit as audit_routes
from bookai.web.routes import compile as compile_routes
from bookai.web.routes import compile_ws as compile_ws_route
from bookai.web.routes import correct_ws as correct_ws_route
from bookai.web.routes import dashboard as dashboard_routes
from bookai.web.routes import documents as documents_routes
from bookai.web.routes import epub_import as epub_import_routes
from bookai.web.routes import files as files_routes
from bookai.web.routes import git as git_routes
from bookai.web.routes import health as health_routes
from bookai.web.routes import latex_commands as latex_commands_routes
from bookai.web.routes import library as library_routes
from bookai.web.routes import notes as notes_routes
from bookai.web.routes import ollama as ollama_routes
from bookai.web.routes import preview as preview_routes
from bookai.web.routes import projects as projects_routes
from bookai.web.routes import reading as reading_routes
from bookai.web.routes import reformulate as reformulate_routes
from bookai.web.routes import search as search_routes
from bookai.web.routes import settings as settings_routes
from bookai.web.routes import shared as shared_routes
from bookai.web.routes import socle as socle_routes
from bookai.web.routes import specs as specs_routes
from bookai.web.routes import spellcheck as spellcheck_routes
from bookai.web.routes import templates as templates_routes
from bookai.web.routes import translation as translation_routes
from bookai.web.routes import update as update_routes
from bookai.web.settings import WebSettings

_settings: WebSettings | None = None


def get_settings() -> WebSettings:
    """Accesseur global utilisé par les Depends. Initialisé par create_app()."""
    if _settings is None:
        raise RuntimeError("WebSettings non initialisé. Appeler create_app(settings) d'abord.")
    return _settings


def gui_dist() -> Path | None:
    """Dossier du frontend compilé (``index.html`` + ``assets/``), ou None.

    Ordre : ``BOOKAI_GUI_DIST``, ``bookai/web/static`` (copie faite par
    ``scripts/build-gui.sh``, embarquée dans l'app desktop), puis
    ``frontend/dist`` du dépôt (après ``npm run build``).
    """
    candidates: list[Path] = []
    env = os.environ.get("BOOKAI_GUI_DIST")
    if env:
        candidates.append(Path(env).expanduser())
    here = Path(__file__).resolve()
    candidates.append(here.parent / "static")
    if len(here.parents) >= 4:
        candidates.append(here.parents[3] / "frontend" / "dist")
    for c in candidates:
        if (c / "index.html").is_file():
            return c
    return None


def _mount_gui(app: FastAPI, dist: Path) -> None:
    """Sert la GUI compilée : ``assets/`` en statique, et pour tout GET hors
    ``/api`` qui ne correspond à aucune route, le fichier demandé s'il existe
    dans ``dist`` sinon ``index.html`` (application monopage : react-router
    gère l'URL). Fait via le gestionnaire 404 plutôt qu'une route
    attrape-tout, pour laisser l'API répondre 404/405 normalement.
    """
    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", StaticFiles(directory=assets), name="gui-assets")
    index = dist / "index.html"

    @app.exception_handler(StarletteHTTPException)
    async def spa_fallback(request: Request, exc: StarletteHTTPException) -> Response:
        path = request.url.path
        if exc.status_code == 404 and request.method in ("GET", "HEAD") and not path.startswith("/api"):
            rel = path.lstrip("/")
            if rel:
                target = (dist / rel).resolve()
                if target.is_file() and dist in target.parents:
                    return FileResponse(target)
            return FileResponse(index, headers={"Cache-Control": "no-cache"})
        return await http_exception_handler(request, exc)


def create_app(settings: WebSettings | None = None) -> FastAPI:
    """Factory FastAPI configurée."""
    global _settings
    _settings = settings or WebSettings()
    if _settings.auto_sync and socle.is_socle(_settings.books_root):
        startup_sync.start(_settings.books_root)

    app = FastAPI(
        title="bookai",
        version="0.9.0",
        description="API locale pour la GUI bookai.",
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=_settings.cors_origins,
        allow_methods=["*"],
        allow_headers=["*"],
        allow_credentials=False,
    )

    app.include_router(health_routes.router)
    app.include_router(update_routes.router)
    app.include_router(epub_import_routes.router)
    app.include_router(projects_routes.router)
    app.include_router(library_routes.router)
    app.include_router(notes_routes.router)
    app.include_router(reading_routes.router)
    app.include_router(compile_routes.router)
    app.include_router(compile_ws_route.router)
    app.include_router(files_routes.router)
    app.include_router(search_routes.router)
    app.include_router(preview_routes.router)
    app.include_router(correct_ws_route.router)
    app.include_router(templates_routes.router)
    app.include_router(shared_routes.router)
    app.include_router(audit_routes.router)
    app.include_router(analyze_routes.router)
    app.include_router(ollama_routes.router)
    app.include_router(reformulate_routes.router)
    app.include_router(specs_routes.router)
    app.include_router(appearance_routes.router)
    app.include_router(dashboard_routes.router)
    app.include_router(documents_routes.router)
    app.include_router(git_routes.router)
    app.include_router(settings_routes.router)
    app.include_router(socle_routes.router)
    app.include_router(latex_commands_routes.router)
    app.include_router(spellcheck_routes.router)
    app.include_router(translation_routes.router)

    # GUI compilée (app desktop, ou `bookai serve` sans Vite) : montée en
    # dernier pour que la route attrape-tout ne masque aucune route API.
    dist = gui_dist()
    if dist is not None:
        _mount_gui(app, dist)

    return app
