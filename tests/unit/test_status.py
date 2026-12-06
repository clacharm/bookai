"""Tests pour bookai status."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from bookai.cli import app


def _run(cwd: Path) -> object:
    runner = CliRunner()
    with patch("bookai.commands.status_cmd.Path.cwd", return_value=cwd):
        return runner.invoke(app, ["status"])


def test_status_without_book_toml(tmp_path: Path) -> None:
    result = _run(tmp_path)
    assert result.exit_code == 0
    assert "absent" in result.output


def test_status_with_book_toml(project_root: Path) -> None:
    result = _run(project_root)
    assert result.exit_code == 0
    assert "testbook" in result.output


def test_status_with_git(project_root: Path) -> None:
    (project_root / ".git").mkdir()
    with (
        patch("bookai.commands.status_cmd.git_branch", return_value="main"),
        patch("bookai.commands.status_cmd.git_status_porcelain", return_value=""),
    ):
        result = _run(project_root)
    assert result.exit_code == 0
    assert "main" in result.output


def test_status_counts_tex_files(project_root: Path) -> None:
    (project_root / "sources" / "chap1.tex").write_text("x", encoding="utf-8")
    result = _run(project_root)
    assert result.exit_code == 0
    # 2 fichiers .tex (main.tex + chap1.tex).
    assert "2" in result.output
