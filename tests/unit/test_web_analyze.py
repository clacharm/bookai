"""Tests des endpoints /api/projects/{slug}/analyze/*."""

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
    src = p / "sources"
    src.mkdir(parents=True)
    (p / "book.toml").write_text(
        '[project]\nname = "demo"\ntype = "single-book"\nlanguage = "fr"\n\n[latex]\nmain = "sources/main.tex"\n',
        encoding="utf-8",
    )
    (src / "main.tex").write_text(
        "\n".join(
            [
                r"\section{Intro}\label{sec:intro}",
                r"Voir \ref{sec:absente}.",
                r"% TODO: completer l'exemple",
                r"La modulation QAM et la modulation qam sont identiques.",
                r"La modulation QAM revient souvent : QAM, QAM, QAM.",
            ]
        ),
        encoding="utf-8",
    )
    return tmp_path


def _client(books_root: Path) -> TestClient:
    return TestClient(create_app(WebSettings(books_root=books_root)))


def test_references_endpoint(books_root: Path) -> None:
    r = _client(books_root).get("/api/projects/demo/analyze/references")
    assert r.status_code == 200
    body = r.json()
    kinds = {i["kind"] for i in body["issues"]}
    assert "broken-ref" in kinds  # sec:absente
    assert body["n_labels"] == 1
    broken = next(i for i in body["issues"] if i["kind"] == "broken-ref")
    assert broken["file"] == "sources/main.tex"
    assert broken["line"] == 2


def test_todos_endpoint(books_root: Path) -> None:
    r = _client(books_root).get("/api/projects/demo/analyze/todos")
    assert r.status_code == 200
    body = r.json()
    assert body["n_todos"] == 1
    assert body["todos"][0]["tag"] == "TODO"
    assert body["todos"][0]["line"] == 3


def test_terminology_endpoint(books_root: Path) -> None:
    r = _client(books_root).get("/api/projects/demo/analyze/terminology")
    assert r.status_code == 200
    body = r.json()
    assert body["total_words"] > 0
    # QAM massivement majoritaire face a qam → variant de casse signale
    assert any("qam" in v["canonical"].lower() for v in body["case_variants"]) or any(
        a[0] == "QAM" for a in body["top_acronyms"]
    )


def test_analyze_project_not_found(books_root: Path) -> None:
    r = _client(books_root).get("/api/projects/nope/analyze/references")
    assert r.status_code == 404


def test_references_severity_and_error_count(books_root: Path) -> None:
    """M6 : broken-ref = error ; orphan-label = info ; badge = erreurs seules."""
    r = _client(books_root).get("/api/projects/demo/analyze/references")
    body = r.json()
    by_kind = {i["kind"]: i["severity"] for i in body["issues"]}
    assert by_kind.get("broken-ref") == "error"
    if "orphan-label" in by_kind:
        assert by_kind["orphan-label"] == "info"
    assert body["n_errors"] == sum(1 for i in body["issues"] if i["severity"] == "error")
    assert body["n_errors"] <= body["n_issues"]


def test_references_cache_hits_until_source_changes(books_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """M5 : 2e appel servi du cache ; modification d'un .tex -> re-analyse."""
    import bookai.web.routes.analyze as mod

    calls = {"n": 0}
    real = mod.analyze_references

    def counting(root):  # noqa: ANN001, ANN202
        calls["n"] += 1
        return real(root)

    monkeypatch.setattr(mod, "analyze_references", counting)
    mod._refs_cache.clear()
    client = _client(books_root)
    client.get("/api/projects/demo/analyze/references")
    client.get("/api/projects/demo/analyze/references")
    assert calls["n"] == 1  # 2e appel = cache
    # Modification du source -> empreinte differente -> re-analyse
    tex = books_root / "demo" / "sources" / "main.tex"
    tex.write_text(tex.read_text(encoding="utf-8") + "\n% change", encoding="utf-8")
    client.get("/api/projects/demo/analyze/references")
    assert calls["n"] == 2


def test_dashboard_aggregates(books_root: Path) -> None:
    """Dashboard (spec 28) : agrege refs, todos, style, git, decisions."""
    r = _client(books_root).get("/api/projects/demo/dashboard")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "demo"
    assert body["n_todos"] == 1
    assert body["n_broken_refs"] == 1  # sec:absente
    assert body["n_words"] > 0
    assert body["n_decisions_ignored"] == 0


def test_dashboard_404(books_root: Path) -> None:
    assert _client(books_root).get("/api/projects/nope/dashboard").status_code == 404
