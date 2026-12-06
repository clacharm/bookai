"""Tests de l'enregistrement des routes de compilation."""

from __future__ import annotations

from pathlib import Path

from bookai.web.server import create_app
from bookai.web.settings import WebSettings


def test_compile_stream_route_registered(tmp_path: Path) -> None:
    """v0.9 (F3) : la nouvelle route WebSocket de streaming doit etre exposee."""
    app = create_app(WebSettings(books_root=tmp_path))
    routes = [getattr(r, "path", "") for r in app.routes]
    assert any("/compile/stream" in p for p in routes), "Route /compile/stream absente dans l'app FastAPI"


def test_compile_post_route_registered(tmp_path: Path) -> None:
    """La route POST historique reste exposee (compat)."""
    app = create_app(WebSettings(books_root=tmp_path))
    routes = [getattr(r, "path", "") for r in app.routes]
    assert any(p.endswith("/compile") for p in routes), "Route POST /compile absente"
