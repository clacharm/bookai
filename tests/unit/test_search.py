"""Tests de la recherche plein texte (bookai.search + route /search)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai import search
from bookai.web.server import create_app
from bookai.web.settings import WebSettings


@pytest.fixture
def project(tmp_path: Path) -> Path:
    p = tmp_path / "demo"
    (p / "chapitres").mkdir(parents=True)
    (p / "build").mkdir()
    (p / ".latex-correct").mkdir()
    (p / "book.toml").write_text(
        '[project]\nname = "demo"\ntype = "single-book"\nlanguage = "fr"\n[latex]\nmain = "livre.tex"\n',
        encoding="utf-8",
    )
    (p / "livre.tex").write_text(
        "\\documentclass{book}\n\\title{Le Capteur}\n\\begin{document}\ncapteur capteurs CAPTEUR\n", encoding="utf-8"
    )
    (p / "chapitres" / "ch1.tex").write_text("Un capteur de température.\n\\emph{capteur}\n", encoding="utf-8")
    (p / "chapitres" / "notes.md").write_text("# Notes\ncapteur en markdown\n", encoding="utf-8")
    (p / "build" / "livre.tex").write_text("capteur dans build\n", encoding="utf-8")
    (p / ".latex-correct" / "x.tex").write_text("capteur caché\n", encoding="utf-8")
    return p


def test_literal_case_insensitive(project: Path) -> None:
    res = search.search_project(project, "capteur")
    assert [f.path for f in res.files] == ["chapitres/ch1.tex", "livre.tex"]
    assert res.n_hits == 6  # ch1 : 2 ; livre.tex : titre + 3 sur une ligne
    assert res.n_scanned == 2  # build/ et .latex-correct/ ignorés
    first = res.files[1].hits[0]
    assert (first.line, first.col, first.end_col) == (2, 10, 17)
    assert first.text == "\\title{Le Capteur}"


def test_case_and_word(project: Path) -> None:
    assert search.search_project(project, "CAPTEUR", case=True).n_hits == 1
    res = search.search_project(project, "capteur", word=True)
    # « capteurs » exclu, « \emph{capteur} » inclus
    assert res.n_hits == 5


def test_regex_and_errors(project: Path) -> None:
    res = search.search_project(project, r"\\title\{([^}]*)\}", regex=True)
    assert res.n_hits == 1
    with pytest.raises(search.SearchError):
        search.compile_query("(", regex=True)
    with pytest.raises(search.SearchError):
        search.compile_query("   ")
    # Correspondances vides ignorées (pas de boucle infinie, pas de bruit)
    assert search.search_project(project, "z*", regex=True).n_hits == 0


def test_extensions_and_truncation(project: Path) -> None:
    res = search.search_project(project, "capteur", exts=("md",))
    assert [f.path for f in res.files] == ["chapitres/notes.md"]
    res = search.search_project(project, "capteur", exts=("tex", "md"), max_hits=3)
    assert res.truncated is True
    assert res.n_hits == 3


def test_long_line_clipped(tmp_path: Path) -> None:
    p = tmp_path / "p"
    p.mkdir()
    (p / "a.tex").write_text("x" * 1000 + "cible" + "y" * 1000 + "\n", encoding="utf-8")
    res = search.search_project(p, "cible")
    h = res.files[0].hits[0]
    assert len(h.text) <= search.MAX_LINE_CHARS + 2
    assert h.text[h.col : h.end_col] == "cible"
    assert h.text.startswith("…") and h.text.endswith("…")


def test_route(project: Path) -> None:
    client = TestClient(create_app(WebSettings(books_root=project.parent)))
    r = client.get("/api/projects/demo/search", params={"q": "capteur", "ext": "tex,md"})
    assert r.status_code == 200
    body = r.json()
    assert body["n_files"] == 3 and body["n_hits"] == 7
    assert body["files"][0]["hits"][0]["line"] == 1
    assert client.get("/api/projects/demo/search", params={"q": "(", "regex": "true"}).status_code == 400
    assert client.get("/api/projects/demo/search", params={"q": "a", "ext": "exe"}).status_code == 400
    assert client.get("/api/projects/demo/search", params={"q": "a", "dir": "../"}).status_code == 400
    assert client.get("/api/projects/nope/search", params={"q": "a"}).status_code == 404
