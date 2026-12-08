"""Titre réel d'un livre et type de document (livre / fascicule / article)."""

from __future__ import annotations

from pathlib import Path

import pytest

from bookai.config import load_book_toml
from bookai.library import detect_kind
from bookai.titles import clean_latex, resolve_title


def _project(tmp_path: Path, tex: str, toml_extra: str = "") -> Path:
    (tmp_path / "book.toml").write_text(
        f'[project]\nname = "capteur_iot"\n[latex]\nmain = "livre.tex"\n{toml_extra}', encoding="utf-8"
    )
    (tmp_path / "livre.tex").write_text(tex, encoding="utf-8")
    return tmp_path


def _title(p: Path) -> tuple[str, str | None]:
    return resolve_title(p, load_book_toml(p / "book.toml"))


@pytest.mark.unit
def test_title_from_livre_make_title(tmp_path: Path) -> None:
    p = _project(
        tmp_path,
        "\\documentclass{book}\n% \\LivreMakeTitle{Commenté}{x}\n"
        "\\LivreMakeTitle\n  {Du capteur au cloud}\n  {Protocoles \\& réseaux}\n  {résumé}\n  {Édition}\n",
    )
    assert _title(p) == ("Du capteur au cloud", "Protocoles & réseaux")


@pytest.mark.unit
def test_title_from_title_and_coursnom(tmp_path: Path) -> None:
    p = _project(tmp_path, "\\title{Caducé\\\\[0.4em]\\large Un individu local}\n")
    # « \\ » sépare le titre du sous-titre (même règle que pour une traduction)
    assert _title(p) == ("Caducé", "Un individu local")
    q = tmp_path / "f"
    q.mkdir()
    p2 = _project(q, "\\coursnom{Filtrage des signaux}\n")
    assert _title(p2)[0] == "Filtrage des signaux"


@pytest.mark.unit
def test_title_line_break_after_a_colon(tmp_path: Path) -> None:
    p = _project(tmp_path, "\\title{Logiques du raisonnement :\\\\\n  du booléen au quantique}\n")
    assert _title(p) == ("Logiques du raisonnement", "du booléen au quantique")


@pytest.mark.unit
def test_title_falls_back_to_project_name_and_override(tmp_path: Path) -> None:
    p = _project(tmp_path, "\\documentclass{book}\n")
    assert _title(p)[0] == "capteur_iot"
    (p / "book.toml").write_text(
        '[project]\nname = "capteur_iot"\n[latex]\nmain = "livre.tex"\n[library]\ntitle = "Mon titre"\n',
        encoding="utf-8",
    )
    assert _title(p)[0] == "Mon titre"


@pytest.mark.unit
def test_clean_latex_accents_and_dashes() -> None:
    assert clean_latex("Syst\\`eme \\'electrique --- complet") == "Système électrique — complet"


@pytest.mark.unit
@pytest.mark.parametrize(
    ("tex", "kind"),
    [
        ("\\documentclass{book}\n", "livre"),
        ("\\documentclass{article}\n\\usepackage{livre-fascicule}\n", "fascicule"),
        ("\\documentclass{article}\n\\coursnom{X}\n", "fascicule"),
        ("\\documentclass{article}\n", "article"),
        ("\\documentclass{beamer}\n", "autre"),
    ],
)
def test_detect_kind(tmp_path: Path, tex: str, kind: str) -> None:
    p = _project(tmp_path, tex)
    assert detect_kind(p, load_book_toml(p / "book.toml")) == kind


@pytest.mark.unit
def test_kind_override(tmp_path: Path) -> None:
    p = _project(tmp_path, "\\documentclass{book}\n", '[library]\nkind = "article"\n')
    assert detect_kind(p, load_book_toml(p / "book.toml")) == "article"


def test_clean_latex_math_symbols() -> None:
    assert clean_latex("Guide HPS $\\leftrightarrow$ FPGA sur Cyclone V SoC") == "Guide HPS ↔ FPGA sur Cyclone V SoC"
    assert clean_latex("Du capteur $\\to$ au cloud") == "Du capteur → au cloud"
    assert clean_latex("Matrices $3\\times3$") == "Matrices 3×3"
    assert clean_latex("Prix : 5\\$") == "Prix : 5$"
