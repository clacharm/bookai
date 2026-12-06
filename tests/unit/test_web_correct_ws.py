"""Tests du WebSocket de correction (validation des paramètres).

On ne teste pas ici une session complète (qui démarrerait LanguageTool/Java),
mais les chemins de validation rapides : projet/fichier introuvable et, depuis
C1 (v0.10), le mode de correction.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai.web.server import create_app
from bookai.web.settings import WebSettings


@pytest.fixture
def books_root(tmp_path: Path) -> Path:
    """Un projet single-book minimal avec un .tex réel."""
    p = tmp_path / "demo"
    p.mkdir()
    (p / "book.toml").write_text(
        '[project]\nname = "demo"\ntype = "single-book"\nlanguage = "fr"\n\n[latex]\nmain = "main.tex"\n',
        encoding="utf-8",
    )
    (p / "main.tex").write_text(
        r"\documentclass{article}\begin{document}Bonjour le monde.\end{document}",
        encoding="utf-8",
    )
    return tmp_path


def _client(books_root: Path) -> TestClient:
    return TestClient(create_app(WebSettings(books_root=books_root)))


def test_ws_unknown_mode_returns_error(books_root: Path) -> None:
    """C1 : un mode inconnu renvoie une erreur explicite avant tout traitement."""
    client = _client(books_root)
    with client.websocket_connect("/api/projects/demo/correct?file=main.tex&mode=nimporte-quoi") as ws:
        msg = ws.receive_json()
    assert msg["type"] == "error"
    assert "Mode inconnu" in msg["message"]


def test_ws_project_not_found(books_root: Path) -> None:
    client = _client(books_root)
    with client.websocket_connect("/api/projects/nope/correct?file=main.tex") as ws:
        msg = ws.receive_json()
    assert msg["type"] == "error"
    assert "introuvable" in msg["message"]
