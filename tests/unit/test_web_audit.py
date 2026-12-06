"""Tests de l'endpoint /api/projects/{slug}/audit (TeXtidote mocké)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai.web.server import create_app
from bookai.web.settings import WebSettings


@pytest.fixture
def books_root(tmp_path: Path) -> Path:
    p = tmp_path / "demo"
    p.mkdir()
    (p / "book.toml").write_text(
        '[project]\nname = "demo"\ntype = "single-book"\nlanguage = "fr"\n\n[latex]\nmain = "main.tex"\n',
        encoding="utf-8",
    )
    (p / "main.tex").write_text(r"\documentclass{article}", encoding="utf-8")
    return tmp_path


def _client(books_root: Path) -> TestClient:
    return TestClient(create_app(WebSettings(books_root=books_root)))


def test_audit_success(books_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from latex_correct.audit import AuditResult, AuditWarning

    def fake_audit(path, language="fr", **kw):  # noqa: ANN001, ANN003, ARG001
        return AuditResult(
            warnings=[
                AuditWarning(1, 1, 1, 10, "Titre sans majuscule", ["Introduction"]),
                AuditWarning(5, 3, 5, 8, "Phrase trop longue", []),
            ]
        )

    monkeypatch.setattr("latex_correct.audit.run_textidote_audit", fake_audit)
    client = _client(books_root)
    r = client.get("/api/projects/demo/audit")
    assert r.status_code == 200
    body = r.json()
    assert body["available"] is True
    assert body["file"] == "main.tex"
    assert body["n_warnings"] == 2
    assert body["warnings"][0]["suggestions"] == ["Introduction"]


def test_audit_binary_missing(books_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from latex_correct.audit import TextidoteNotAvailable

    def fake_audit(path, language="fr", **kw):  # noqa: ANN001, ANN003, ARG001
        raise TextidoteNotAvailable("Binaire « textidote » introuvable.")

    monkeypatch.setattr("latex_correct.audit.run_textidote_audit", fake_audit)
    client = _client(books_root)
    r = client.get("/api/projects/demo/audit")
    assert r.status_code == 200
    body = r.json()
    assert body["available"] is False
    assert "introuvable" in body["message"]
    assert body["n_warnings"] == 0


def test_audit_project_not_found(books_root: Path) -> None:
    client = _client(books_root)
    r = client.get("/api/projects/nope/audit")
    assert r.status_code == 404


def test_audit_file_not_found(books_root: Path) -> None:
    client = _client(books_root)
    r = client.get("/api/projects/demo/audit?file=ghost.tex")
    assert r.status_code == 404
