"""Test e2e simple : init + status."""

from __future__ import annotations

import shutil
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from bookai.cli import app
from bookai.templates.tree import PROJECT_DIRS


@pytest.mark.integration
def test_e2e_init_status(tmp_path: Path) -> None:
    runner = CliRunner()

    # init
    with patch("bookai.commands.init_cmd.Path.cwd", return_value=tmp_path):
        # On évite git si pas dispo (CI).
        args = ["init", "test-proj", "--no-remote"] if shutil.which("git") else ["init", "test-proj", "--no-git"]
        result = runner.invoke(app, args)
    assert result.exit_code == 0, result.output

    # Vérifie la structure.
    assert (tmp_path / "book.toml").is_file()
    assert (tmp_path / "README.md").is_file()
    assert (tmp_path / ".gitignore").is_file()
    for d in PROJECT_DIRS:
        assert (tmp_path / d).is_dir(), f"manque : {d}"

    if shutil.which("git"):
        assert (tmp_path / ".git").exists()

    # status
    with patch("bookai.commands.status_cmd.Path.cwd", return_value=tmp_path):
        result = runner.invoke(app, ["status"])
    assert result.exit_code == 0
    assert "test-proj" in result.output
