"""Tests pour bookai compile."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from bookai.cli import app
from bookai.compile_runner import CompileResult


def _run(args: list[str], cwd: Path) -> object:
    runner = CliRunner()
    with patch("bookai.commands.compile_cmd.Path.cwd", return_value=cwd):
        return runner.invoke(app, args)


def test_compile_success(project_root: Path) -> None:
    fake_result = CompileResult(success=True, duration_seconds=1.2, return_code=0, log_tail="")
    with (
        patch("bookai.commands.compile_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_cmd.run_latexmk_variant", return_value=fake_result),
    ):
        result = _run(["compile"], project_root)
    assert result.exit_code == 0
    assert "OK" in result.output


def test_compile_failure(project_root: Path) -> None:
    fake_result = CompileResult(success=False, duration_seconds=0.5, return_code=2, log_tail="error xyz")
    with (
        patch("bookai.commands.compile_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_cmd.run_latexmk_variant", return_value=fake_result),
    ):
        result = _run(["compile"], project_root)
    assert result.exit_code == 2
    assert "échouée" in result.output
    assert "error xyz" in result.output


def test_compile_no_book_toml(tmp_path: Path) -> None:
    result = _run(["compile"], tmp_path)
    assert result.exit_code == 1
    assert "introuvable" in result.output


def test_compile_main_tex_missing(project_root: Path) -> None:
    (project_root / "sources" / "main.tex").unlink()
    with patch("bookai.commands.compile_cmd.latexmk_available", return_value=True):
        result = _run(["compile"], project_root)
    assert result.exit_code == 1
    assert "introuvable" in result.output


def test_compile_latexmk_unavailable(project_root: Path) -> None:
    with patch("bookai.commands.compile_cmd.latexmk_available", return_value=False):
        result = _run(["compile"], project_root)
    assert result.exit_code == 1
    assert "latexmk" in result.output
