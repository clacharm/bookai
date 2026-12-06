"""Tests pour bookai reformulate."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from bookai.cli import app


def test_reformulate_missing_binary(tmp_path: Path) -> None:
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    runner = CliRunner()
    with patch("bookai.commands.reformulate_cmd.shutil.which", return_value=None):
        result = runner.invoke(app, ["reformulate", str(f), "--paragraph", "1"])
    assert result.exit_code == 2
    assert "latex-correct" in result.output


def test_reformulate_success(tmp_path: Path) -> None:
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    runner = CliRunner()
    fake_result = subprocess.CompletedProcess(args=[], returncode=0)
    with (
        patch("bookai.commands.reformulate_cmd.shutil.which", return_value="/usr/bin/latex-correct"),
        patch("bookai.commands.reformulate_cmd.subprocess.run", return_value=fake_result) as mock_run,
    ):
        result = runner.invoke(app, ["reformulate", str(f), "--paragraph", "3", "--model", "llama3"])
    assert result.exit_code == 0
    cmd = mock_run.call_args[0][0]
    assert "reformulate" in cmd
    assert "--paragraph" in cmd
    assert "3" in cmd
    assert "--model" in cmd
    assert "llama3" in cmd
    assert "--interactive" in cmd


def test_reformulate_propagates_exit_code(tmp_path: Path) -> None:
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    runner = CliRunner()
    fake_result = subprocess.CompletedProcess(args=[], returncode=5)
    with (
        patch("bookai.commands.reformulate_cmd.shutil.which", return_value="/usr/bin/latex-correct"),
        patch("bookai.commands.reformulate_cmd.subprocess.run", return_value=fake_result),
    ):
        result = runner.invoke(app, ["reformulate", str(f), "--paragraph", "1"])
    assert result.exit_code == 5


def test_reformulate_target_does_not_exist(tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["reformulate", str(tmp_path / "nope.tex"), "--paragraph", "1"])
    assert result.exit_code != 0
