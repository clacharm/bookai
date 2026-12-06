"""Tests de POST /api/projects/{slug}/reformulate (LLM mocké)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from bookai.web.server import create_app
from bookai.web.settings import WebSettings

pytestmark = pytest.mark.unit


@pytest.fixture
def books_root(tmp_path: Path) -> Path:
    p = tmp_path / "demo"
    p.mkdir()
    (p / "book.toml").write_text(
        '[project]\nname = "demo"\ntype = "single-book"\nlanguage = "fr"\n\n[latex]\nmain = "main.tex"\n',
        encoding="utf-8",
    )
    (p / "main.tex").write_text("x", encoding="utf-8")
    return tmp_path


def _client(books_root: Path) -> TestClient:
    return TestClient(create_app(WebSettings(books_root=books_root)))


def _fake_suggestion(text: str):  # noqa: ANN202
    from latex_correct.providers.base import Suggestion

    return Suggestion(
        start=0,
        end=10,
        original="x",
        replacements=[text],
        message="Correction LLM (reformulation)",
        provider="local-llm",
    )


def test_protect_restore_roundtrip() -> None:
    """Les commandes LaTeX et le math inline sont tokenisés puis restaurés."""
    from bookai.web.routes.reformulate import _protect_fragment, _restore_fragment

    text = r"Le signal \emph{analogique} vaut $x(t)$ via \SI{5}{\volt}."
    protected, tmap = _protect_fragment(text)
    assert "\\emph" not in protected
    assert "$x(t)$" not in protected
    assert "__LATEX_TOKEN_0__" in protected
    assert _restore_fragment(protected, tmap) == text


def test_reformulate_success_restores_tokens(books_root: Path) -> None:
    """Le LLM préserve le marqueur → la commande est restaurée dans la proposition."""

    def fake_check(self, text, language):  # noqa: ANN001, ANN202, ARG001
        # Le provider reçoit du texte protégé ; il reformule autour du token.
        assert "__LATEX_TOKEN_0__" in text
        return [_fake_suggestion("Une phrase __LATEX_TOKEN_0__ bien plus claire.")]

    with patch("latex_correct.providers.llm.LLMProvider.check", fake_check):
        r = _client(books_root).post(
            "/api/projects/demo/reformulate",
            json={"text": r"Une phrase qui est \emph{pas claire}."},
        )
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] is True
    assert body["proposal"] == r"Une phrase \emph{pas claire} bien plus claire."


def test_reformulate_rejects_dropped_token(books_root: Path) -> None:
    """Le LLM a perdu le marqueur → la commande manque → rejet."""
    with patch(
        "latex_correct.providers.llm.LLMProvider.check",
        return_value=[_fake_suggestion("Une phrase plus claire sans commande.")],
    ):
        r = _client(books_root).post(
            "/api/projects/demo/reformulate",
            json={"text": r"Une phrase \emph{pas claire}."},
        )
    body = r.json()
    assert body["ok"] is False
    assert "altérées" in body["message"]


def test_reformulate_no_suggestion(books_root: Path) -> None:
    with patch("latex_correct.providers.llm.LLMProvider.check", return_value=[]):
        r = _client(books_root).post("/api/projects/demo/reformulate", json={"text": "Texte parfait."})
    body = r.json()
    assert body["ok"] is False
    assert "garde-fous" in body["message"]


def test_reformulate_404(books_root: Path) -> None:
    r = _client(books_root).post("/api/projects/nope/reformulate", json={"text": "abc"})
    assert r.status_code == 404
