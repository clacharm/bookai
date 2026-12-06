"""Tests des endpoints allowlist + decouverte modeles Ollama."""

from __future__ import annotations

from pathlib import Path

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


def test_allowlist_empty_when_no_config(books_root: Path) -> None:
    r = _client(books_root).get("/api/projects/demo/allowlist")
    assert r.status_code == 200
    body = r.json()
    assert body["terms"] == []
    assert body["config_exists"] is False


def test_allowlist_put_creates_config_and_roundtrips(books_root: Path) -> None:
    client = _client(books_root)
    r = client.put(
        "/api/projects/demo/allowlist",
        json={"terms": ["GEII", "Nyquist", "  ", "GEII"]},  # doublons/vides purges
    )
    assert r.status_code == 200
    assert r.json()["terms"] == ["GEII", "Nyquist"]
    # Roundtrip GET
    r2 = client.get("/api/projects/demo/allowlist")
    assert r2.json()["terms"] == ["GEII", "Nyquist"]
    assert r2.json()["config_exists"] is True


def test_allowlist_put_preserves_other_sections(books_root: Path) -> None:
    cfg = books_root / "demo" / "latex-correct.toml"
    cfg.write_text(
        '[language]\ndefault = "fr"\n\n[terms]\nallow = ["Old"]\n',
        encoding="utf-8",
    )
    client = _client(books_root)
    client.put("/api/projects/demo/allowlist", json={"terms": ["Shannon"]})
    content = cfg.read_text(encoding="utf-8")
    assert "Shannon" in content
    assert "Old" not in content  # remplace
    assert 'default = "fr"' in content  # section preservee


def test_ollama_models_unreachable(books_root: Path) -> None:
    """Serveur inexistant → available=false propre (pas de 500)."""
    r = _client(books_root).get("/api/ollama/models", params={"base_url": "http://127.0.0.1:9"})
    assert r.status_code == 200
    body = r.json()
    assert body["available"] is False
    assert body["models"] == []


def test_ollama_models_bad_scheme(books_root: Path) -> None:
    r = _client(books_root).get("/api/ollama/models", params={"base_url": "file:///etc"})
    assert r.status_code == 400
