"""Tests pour bookai sync-config."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from bookai.cli import app


def _write_book_toml(root: Path, language: str = "fr") -> None:
    (root / "book.toml").write_text(
        f"""[project]
name = "testbook"
type = "single-book"
language = "{language}"

[latex]
main = "sources/main.tex"
command = "latexmk -pdf -interaction=nonstopmode"

[correction]
default_providers = ["languagetool", "macos"]
""",
        encoding="utf-8",
    )


def test_sync_config_without_book_toml(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    result = runner.invoke(app, ["sync-config"])
    assert result.exit_code == 1
    assert "book.toml" in result.output


def test_sync_config_generates_file(tmp_path: Path, monkeypatch) -> None:
    _write_book_toml(tmp_path)
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    result = runner.invoke(app, ["sync-config"])
    assert result.exit_code == 0
    out = tmp_path / "latex-correct.toml"
    assert out.is_file()


def test_sync_config_content(tmp_path: Path, monkeypatch) -> None:
    _write_book_toml(tmp_path, language="fr")
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    result = runner.invoke(app, ["sync-config"])
    assert result.exit_code == 0
    content = (tmp_path / "latex-correct.toml").read_text(encoding="utf-8")
    assert "[language]" in content
    assert 'default = "fr"' in content
    assert "[providers]" in content
    assert '"languagetool"' in content
    assert '"macos"' in content
    assert "[latex]" in content
    assert "latexmk" in content


def test_sync_config_custom_output(tmp_path: Path, monkeypatch) -> None:
    _write_book_toml(tmp_path)
    monkeypatch.chdir(tmp_path)
    target = tmp_path / "subdir" / "lc.toml"
    target.parent.mkdir()
    runner = CliRunner()
    result = runner.invoke(app, ["sync-config", "--output", str(target)])
    assert result.exit_code == 0
    assert target.is_file()
