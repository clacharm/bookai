"""Tests de bookai.commands.analyze_cmd via CliRunner."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from bookai.cli import app


def _run(cwd: Path, args: list[str]) -> object:
    runner = CliRunner()
    with patch("bookai.commands.analyze_cmd.Path.cwd", return_value=cwd):
        return runner.invoke(app, ["analyze", *args])


def test_terminology_help() -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["analyze", "terminology", "--help"])
    assert result.exit_code == 0
    assert "--tome" in result.output
    assert "--min-count" in result.output
    assert "--output" in result.output


def test_terminology_no_text(tmp_path: Path) -> None:
    # cwd vide (pas de .tex)
    result = _run(tmp_path, ["terminology"])
    assert result.exit_code == 0
    assert "Aucun texte" in result.output


def test_terminology_with_project(tmp_path: Path) -> None:
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "ch1.tex").write_text(
        "Le QAM est utilisé. Le QAM permet. La modulation QAM est rapide.",
        encoding="utf-8",
    )
    result = _run(tmp_path, ["terminology", "--top", "5"])
    assert result.exit_code == 0
    # On doit voir au moins quelques traces d'analyse
    assert "Top" in result.output or "QAM" in result.output


def test_terminology_output_file(tmp_path: Path) -> None:
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "ch1.tex").write_text(
        "Le QAM est utilisé. Le QAM permet. La modulation QAM est rapide.",
        encoding="utf-8",
    )
    out = tmp_path / "rapport.md"
    result = _run(tmp_path, ["terminology", "--output", str(out)])
    assert result.exit_code == 0
    assert out.exists()
    content = out.read_text(encoding="utf-8")
    assert "# Rapport de cohérence terminologique" in content


def test_terminology_tome_inexistant(tmp_path: Path) -> None:
    result = _run(tmp_path, ["terminology", "--tome", "tome-inexistant"])
    assert result.exit_code == 1
    assert "introuvable" in result.output


def test_terminology_tome_existant(tmp_path: Path) -> None:
    tome_dir = tmp_path / "sources" / "tome-1"
    tome_dir.mkdir(parents=True)
    (tome_dir / "ch1.tex").write_text(
        "Le système utilise QAM partout.",
        encoding="utf-8",
    )
    result = _run(tmp_path, ["terminology", "--tome", "tome-1"])
    assert result.exit_code == 0
