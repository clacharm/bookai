"""Tests de l'aperçu TikZ (bookai.preview + route /preview-tikz)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai import preview
from bookai.config import load_book_toml
from bookai.errors import LatexCompileError
from bookai.web.server import create_app
from bookai.web.settings import WebSettings

PREAMBLE = "\\documentclass{article}\n\\usepackage{tikz}\n\\includeonly{ch1}\n"
TIKZ = "\\begin{tikzpicture}\\draw (0,0) -- (1,1);\\end{tikzpicture}"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    p = tmp_path / "demo"
    p.mkdir()
    (p / "book.toml").write_text(
        '[project]\nname = "demo"\ntype = "single-book"\nlanguage = "fr"\n[latex]\nmain = "main.tex"\n',
        encoding="utf-8",
    )
    (p / "main.tex").write_text(PREAMBLE + "\\begin{document}\nHello.\n\\end{document}\n", encoding="utf-8")
    return p


def test_engine_for() -> None:
    assert preview.engine_for("latexmk -pdf -interaction=nonstopmode") == "pdflatex"
    assert preview.engine_for("latexmk -lualatex") == "lualatex"
    assert preview.engine_for("latexmk -xelatex -shell-escape") == "xelatex"


def test_build_wrapper_drops_includeonly() -> None:
    w = preview.build_wrapper(PREAMBLE, TIKZ)
    assert "\\includeonly" not in w
    assert "\\usepackage[active,tightpage]{preview}" in w
    assert w.index("\\begin{document}") < w.index(TIKZ)
    assert w.rstrip().endswith("\\end{document}")


def test_main_for_volume(tmp_path: Path) -> None:
    p = tmp_path / "coll"
    (p / "tome1").mkdir(parents=True)
    (p / "book.toml").write_text(
        '[project]\nname = "c"\ntype = "collection"\nlanguage = "fr"\n'
        '[latex]\nmain = "livre.tex"\n[structure]\nmode = "multi-volume"\n',
        encoding="utf-8",
    )
    (p / "livre.tex").write_text("x", encoding="utf-8")
    (p / "tome1" / "livre.tex").write_text("x", encoding="utf-8")
    cfg = load_book_toml(p / "book.toml")
    assert preview.main_for(p, cfg, "tome1/chapitres/c1.tex") == p / "tome1" / "livre.tex"
    assert preview.main_for(p, cfg, "notes/x.tex") == p / "livre.tex"


def test_render_rejects_bad_input(project: Path) -> None:
    cfg = load_book_toml(project / "book.toml")
    with pytest.raises(LatexCompileError):
        preview.render_tikz(project, cfg, "main.tex", "pas de figure ici")
    with pytest.raises(LatexCompileError):
        preview.render_tikz(project, cfg, "main.tex", TIKZ * 10_000)


@pytest.mark.skipif(
    not shutil.which("pdflatex") or not shutil.which("pdftocairo"), reason="pdflatex/pdftocairo absents"
)
def test_render_real(project: Path) -> None:
    cfg = load_book_toml(project / "book.toml")
    r = preview.render_tikz(project, cfg, "main.tex", TIKZ)
    assert r.success, r.log_tail
    assert r.svg and "<svg" in r.svg
    assert r.cached is False
    assert (project / "build" / "preview" / f"tikz_{r.key}.svg").is_file()
    assert not (project / "build" / "preview" / f"tikz_{r.key}.aux").exists()
    # Deuxième appel : cache
    assert preview.render_tikz(project, cfg, "main.tex", TIKZ).cached is True
    # Erreur LaTeX : échec propre avec les lignes « ! »
    bad = preview.render_tikz(project, cfg, "main.tex", "\\begin{tikzpicture}\\drawx (0,0);\\end{tikzpicture}")
    assert bad.success is False
    assert "Undefined control sequence" in bad.log_tail


def test_route_validation(project: Path) -> None:
    client = TestClient(create_app(WebSettings(books_root=project.parent)))
    assert client.post("/api/projects/demo/preview-tikz", json={"path": "../x.tex", "code": TIKZ}).status_code == 400
    assert client.post("/api/projects/demo/preview-tikz", json={"path": "notes.md", "code": TIKZ}).status_code == 400
    assert client.post("/api/projects/demo/preview-tikz", json={"path": "main.tex", "code": "rien"}).status_code == 400
    assert client.post("/api/projects/nope/preview-tikz", json={"path": "main.tex", "code": TIKZ}).status_code == 404
