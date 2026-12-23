"""Tests de l'avancement de la rédaction (specs/avancement.json, estimation, CLI, API)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from bookai import progress
from bookai.cli import app
from bookai.config import load_book_toml
from bookai.progress import Chapter, TomeProgress
from bookai.web.scanner import get_project_detail, list_projects

PROSE = "mot " * 200


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def book(tmp_path: Path) -> Path:
    d = tmp_path / "demo"
    _write(
        d / "book.toml",
        '[project]\nname = "demo"\ntype = "single-book"\nlanguage = "fr"\n[latex]\nmain = "livre.tex"\n',
    )
    _write(
        d / "livre.tex",
        "\\documentclass{book}\\begin{document}\n\\input{chapitres/chapitre-01}\n"
        "\\IfFileExists{chapitres/chapitre-02.tex}{\\input{chapitres/chapitre-02}}{}\n"
        "% \\input{chapitres/chapitre-09}\n\\appendix\n\\chapter{Annexe}\n\\end{document}\n",
    )
    _write(d / "chapitres" / "chapitre-01.tex", f"\\chapter[Court]{{La \\emph{{machine}}}}\n\\section{{A}} {PROSE}")
    _write(d / "chapitres" / "chapitre-02.tex", f"\\chapter{{Plan}}\n\\section{{B}}\n% {PROSE}")
    return d


def _states(chapters: list[Chapter]) -> list[tuple[int, str, str]]:
    return [(c.numero, c.titre, c.statut) for c in chapters]


def test_estimate_from_tex(book: Path) -> None:
    assert _states(progress.estimate(book, book / "livre.tex")) == [
        (1, "La machine", "ecrit"),
        (2, "Plan", "squelette"),
    ]


def test_estimate_when_chapters_are_included_by_macro(book: Path) -> None:
    _write(book / "livre.tex", "\\Chapitre{chapitre-01}\n\\backmatter\n\\chapter{Conclusion}\n")
    assert [c.numero for c in progress.estimate(book, book / "livre.tex")] == [1, 2]


def test_tracking_adds_planned_and_reviewed_chapters(book: Path) -> None:
    _write(
        book / progress.TRACKING_FILE,
        "| Icône | Statut |\n|---|---|\n| `[ ]` | À écrire |\n\n"
        "### Chapitre 1 -- La machine `[R]`\n### Chapitre 2 -- Plan `[ ]`\n### Chapitre 3 -- Suite `[ ]`\n",
    )
    assert [(c.numero, c.statut) for c in progress.estimate(book, book / "livre.tex")] == [
        (1, "relu"),
        (2, "squelette"),
        (3, "vide"),
    ]


@pytest.mark.parametrize(
    "text",
    [
        "### Chapitre 4 -- Titre `[x]`\n",
        "- `[x]` Chapitre 4 -- Titre : `chapitres/chapitre-04.tex`\n",
        "- **4 · Titre** `[x]` — 2026-12-12. Notes\n",
        "| Statut | Chapitre | Titre |\n|---|---|---|\n| `[x]` | 4 | Titre |\n",
        "| Chapitre | Source | État |\n|---|---|---|\n| 4 · Titre | `a.tex` | [x] Rédigé |\n",
        "| Élément | Fichier | Statut |\n|---|---|---|\n| Avant-propos | `a` | [x] |\n| 4. Titre | `b` | [x] |\n",
    ],
)
def test_tracking_formats(text: str) -> None:
    assert _states(progress.chapters_in_tracking(text)) == [(4, "Titre", "ecrit")]


def test_unfilled_tracking_template_is_ignored() -> None:
    assert progress.chapters_in_tracking("### Chapitre 1 -- <TITRE> `[ ]`\n") == []


def test_declared_file_wins(book: Path) -> None:
    progress.save(book, [Chapter(numero=1, titre="A", statut="vide")])
    [tome] = progress.project_progress(book, load_book_toml(book / "book.toml"))
    assert tome.declared
    assert _states(tome.chapters) == [(1, "A", "vide")]


def test_unreadable_file_falls_back_to_estimate(book: Path) -> None:
    _write(book / progress.PROGRESS_FILE, '{"chapitres": [{"numero": 1, "statut": "fini"}]}')
    with pytest.raises(progress.ProgressError):
        progress.load(book)
    [tome] = progress.project_progress(book, load_book_toml(book / "book.toml"))
    assert not tome.declared
    assert len(tome.chapters) == 2


def test_shares_weigh_each_tome_equally() -> None:
    written = [Chapter(numero=n, statut="ecrit") for n in range(1, 11)]
    tomes = [TomeProgress("t1", written, True), TomeProgress("t2", [], False)]
    assert progress.shares(tomes) == pytest.approx({"vide": 0.5, "squelette": 0, "ecrit": 0.5, "relu": 0})
    assert progress.shares([TomeProgress("", [], False)]) == {}


def test_web_exposes_progress(book: Path) -> None:
    [summary] = list_projects(book.parent)
    assert summary.progress is not None
    assert (summary.progress.ecrit, summary.progress.squelette) == (0.5, 0.5)
    detail = get_project_detail(book.parent, "demo")
    assert detail is not None
    assert detail.progress == summary.progress


def _run(*args: str) -> tuple[int, str]:
    result = CliRunner().invoke(app, ["avancement", *args])
    return result.exit_code, result.output


def test_cli_init_status_and_reinit(tmp_path: Path, book: Path) -> None:
    (tmp_path / "_shared").mkdir()
    assert _run("init", str(book))[0] == 0
    assert _run("statut", "1-2", "relu", str(book))[0] == 0
    _write(book / progress.TRACKING_FILE, "### Chapitre 3 -- Suite `[ ]`\n")
    assert _run("init", str(book))[0] == 0  # ajoute le 3, garde les statuts déclarés
    data = json.loads((book / progress.PROGRESS_FILE).read_text(encoding="utf-8"))
    assert [c["statut"] for c in data["chapitres"]] == ["relu", "relu", "vide"]
    assert "Suite" in _run("voir", str(book))[1]


@pytest.mark.parametrize("args", [("9", "relu"), ("1", "fini"), ("x", "relu"), ("3-2", "relu")])
def test_cli_status_refuses(tmp_path: Path, book: Path, args: tuple[str, str]) -> None:
    (tmp_path / "_shared").mkdir()
    assert _run("statut", *args, str(book))[0] == 1
    assert not (book / progress.PROGRESS_FILE).exists()


def _declare(book: Path, *rows: object) -> Path:
    (book.parent / "_shared").mkdir(exist_ok=True)
    path = book / "specs" / "avancement.json"
    _write(path, json.dumps({"version": 1, "chapitres": list(rows)}))
    return path


def test_a_ecrire_is_read_as_vide_and_saved_as_vide(tmp_path: Path, book: Path) -> None:
    path = _declare(book, {"numero": 1, "statut": "ecrit"}, {"numero": 2, "statut": "a_ecrire"})
    [tome] = progress.project_progress(book, load_book_toml(book / "book.toml"))
    assert tome.declared and tome.problems == []
    assert [c.statut for c in tome.chapters] == ["ecrit", "vide"]
    assert _run("statut", "1", "relu", str(book))[0] == 0
    assert "a_ecrire" not in path.read_text(encoding="utf-8")
    assert _run("statut", "1", "a_ecrire", str(book))[0] == 0
    assert '"statut": "vide"' in path.read_text(encoding="utf-8").splitlines()[3]


def test_unknown_status_drops_only_its_chapter(book: Path) -> None:
    _declare(book, {"numero": 1, "statut": "relu"}, {"numero": 2, "statut": "fini"}, "bruit")
    [tome] = progress.project_progress(book, load_book_toml(book / "book.toml"))
    assert tome.declared and [(c.numero, c.statut) for c in tome.chapters] == [(1, "relu")]
    assert tome.problems[0] == "chapitre 2 : statut « fini » inconnu (attendu : vide, squelette, ecrit, relu)"
    assert tome.problems[1].startswith("entrée n° 3")
    code, out = _run("voir", str(book))
    assert code == 0 and "fini" in out


def test_commands_never_erase_a_dropped_chapter(book: Path) -> None:
    path = _declare(book, {"numero": 1, "statut": "ecrit"}, {"numero": 2, "statut": "fini"})
    before = path.read_text(encoding="utf-8")
    for args in (("statut", "1", "relu"), ("init",)):
        code, out = _run(*args, str(book))
        assert code == 1 and "fini" in out
    assert path.read_text(encoding="utf-8") == before


def test_web_reports_progress_problems(book: Path) -> None:
    _declare(book, {"numero": 1, "statut": "ecrit"}, {"numero": 2, "statut": "fini"})
    [summary] = list_projects(book.parent)
    assert summary.progress is not None
    assert "fini" in summary.progress.tomes[0].problems[0]
    _write(book / "specs" / "avancement.json", "{")
    [summary] = list_projects(book.parent)
    assert summary.progress is not None
    assert not summary.progress.tomes[0].declared and summary.progress.tomes[0].problems
