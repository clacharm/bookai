"""Tests pour bookai.config."""

from __future__ import annotations

from pathlib import Path

import pytest

from bookai.config import BookaiConfig, load_book_toml
from bookai.errors import ConfigError


def test_load_valid_book_toml(project_root: Path) -> None:
    cfg = load_book_toml(project_root / "book.toml")
    assert isinstance(cfg, BookaiConfig)
    assert cfg.project.name == "testbook"
    assert cfg.project.type == "single-book"
    assert cfg.project.language == "fr"
    assert cfg.latex.main == "sources/main.tex"


def test_missing_file_raises_config_error(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="introuvable"):
        load_book_toml(tmp_path / "nope.toml")


def test_invalid_toml_raises_config_error(tmp_path: Path) -> None:
    p = tmp_path / "bad.toml"
    p.write_text("not = valid = toml === 1", encoding="utf-8")
    with pytest.raises(ConfigError, match="invalide"):
        load_book_toml(p)


def test_validation_error(tmp_path: Path) -> None:
    p = tmp_path / "bad.toml"
    p.write_text(
        """[project]
name = "x"
type = "inconnu"
""",
        encoding="utf-8",
    )
    with pytest.raises(ConfigError, match="validation"):
        load_book_toml(p)


def test_defaults(tmp_path: Path) -> None:
    p = tmp_path / "book.toml"
    p.write_text(
        """[project]
name = "ok"
""",
        encoding="utf-8",
    )
    cfg = load_book_toml(p)
    assert cfg.structure.mode == "mono-volume"
    assert cfg.formats.primary == "latex"
    assert cfg.formats.exports == ["pdf"]
    assert cfg.latex.compiler == "latexmk"
    assert cfg.git.main_branch == "main"
    assert cfg.correction.default_providers == ["languagetool"]


def test_ai_llm_section(tmp_path: Path) -> None:
    p = tmp_path / "book.toml"
    p.write_text(
        """[project]
name = "ok"

[ai.llm]
default = "local"
local_backend = "ollama"
local_model = "qwen2.5:7b"
""",
        encoding="utf-8",
    )
    cfg = load_book_toml(p)
    assert "llm" in cfg.ai
    assert cfg.ai["llm"].default == "local"
    assert cfg.ai["llm"].local_model == "qwen2.5:7b"


# --- Format « fascicule » ([book] au lieu de [project]) -------------------------

FASCICULE_TOML = """[book]
title = "Filtrage des signaux — BUT1 GEII"
subtitle = "Découverte du filtrage"
authors = ["Équipe pédagogique GEII", "C. L."]
year = 2026
language = "fr"

[latex]
main = "filtrage-but1-complet.tex"
engine = "pdflatex"

[terms]
allow = ["RC", "Bode"]

[meta]
type = "fascicule"
public = "BUT1 GEII"
ects = 1.5
"""


@pytest.mark.unit
def test_fascicule_format_is_accepted(tmp_path: Path) -> None:
    p = tmp_path / "book.toml"
    p.write_text(FASCICULE_TOML, encoding="utf-8")
    cfg = load_book_toml(p)
    assert cfg.project.name == "Filtrage des signaux — BUT1 GEII"
    assert cfg.project.subtitle == "Découverte du filtrage"
    assert cfg.project.author == "Équipe pédagogique GEII, C. L."
    assert cfg.project.year == 2026
    assert cfg.project.language == "fr"
    assert cfg.project.type == "single-book"
    assert cfg.latex.main == "filtrage-but1-complet.tex"
    assert cfg.meta == {"type": "fascicule", "public": "BUT1 GEII", "ects": 1.5}


@pytest.mark.unit
def test_fascicule_without_title_falls_back_to_directory_name(tmp_path: Path) -> None:
    d = tmp_path / "cyber_but2_api"
    d.mkdir()
    (d / "book.toml").write_text('[book]\nlanguage = "fr"\n\n[latex]\nmain = "x.tex"\n', encoding="utf-8")
    assert load_book_toml(d / "book.toml").project.name == "cyber_but2_api"


@pytest.mark.unit
def test_project_section_wins_over_book_section(tmp_path: Path) -> None:
    p = tmp_path / "book.toml"
    p.write_text('[project]\nname = "officiel"\n\n[book]\ntitle = "ignoré"\n', encoding="utf-8")
    assert load_book_toml(p).project.name == "officiel"


@pytest.mark.unit
def test_neither_project_nor_book_is_a_clear_error(tmp_path: Path) -> None:
    p = tmp_path / "book.toml"
    p.write_text('[latex]\nmain = "x.tex"\n', encoding="utf-8")
    with pytest.raises(ConfigError, match=r"\[project\].*\[book\]"):
        load_book_toml(p)


@pytest.mark.unit
def test_loading_never_rewrites_the_file(tmp_path: Path) -> None:
    p = tmp_path / "book.toml"
    p.write_text(FASCICULE_TOML, encoding="utf-8")
    load_book_toml(p)
    assert p.read_text(encoding="utf-8") == FASCICULE_TOML
