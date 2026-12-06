"""Tests pour bookai check-clean et bookai snapshot."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from bookai.cli import app


def test_check_clean_not_a_repo(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    result = runner.invoke(app, ["check-clean"])
    assert result.exit_code == 0
    assert "Pas un dépôt Git" in result.output


def test_check_clean_clean_repo(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    with patch("bookai.commands.git_cmds.git_status_porcelain", return_value=""):
        result = runner.invoke(app, ["check-clean"])
    assert result.exit_code == 0
    assert "propre" in result.output.lower()


def test_check_clean_dirty_repo(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    with patch("bookai.commands.git_cmds.git_status_porcelain", return_value=" M foo.tex\n"):
        result = runner.invoke(app, ["check-clean"])
    assert result.exit_code == 4
    assert "foo.tex" in result.output


def test_snapshot_no_git_binary(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    with patch("bookai.commands.git_cmds.git_available", return_value=False):
        result = runner.invoke(app, ["snapshot", "msg"])
    assert result.exit_code == 1


def test_snapshot_not_a_repo(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    with patch("bookai.commands.git_cmds.git_available", return_value=True):
        result = runner.invoke(app, ["snapshot", "msg"])
    assert result.exit_code == 1


def test_snapshot_success(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()

    def fake_run(cmd, **kwargs):
        if cmd[1] == "add":
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")
        if cmd[1] == "commit":
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="ok", stderr="")
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    with (
        patch("bookai.commands.git_cmds.git_available", return_value=True),
        patch("bookai.commands.git_cmds.subprocess.run", side_effect=fake_run),
    ):
        result = runner.invoke(app, ["snapshot", "before-ai"])
    assert result.exit_code == 0
    assert "Snapshot" in result.output


def test_snapshot_nothing_to_commit(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()

    def fake_run(cmd, **kwargs):
        if cmd[1] == "add":
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")
        if cmd[1] == "commit":
            return subprocess.CompletedProcess(
                args=cmd, returncode=1, stdout="nothing to commit, working tree clean", stderr=""
            )
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    with (
        patch("bookai.commands.git_cmds.git_available", return_value=True),
        patch("bookai.commands.git_cmds.subprocess.run", side_effect=fake_run),
    ):
        result = runner.invoke(app, ["snapshot", "msg"])
    assert result.exit_code == 0
    assert "Aucun changement" in result.output


def test_snapshot_commit_fails(tmp_path: Path, monkeypatch) -> None:
    (tmp_path / ".git").mkdir()
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()

    def fake_run(cmd, **kwargs):
        if cmd[1] == "add":
            return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")
        if cmd[1] == "commit":
            return subprocess.CompletedProcess(args=cmd, returncode=1, stdout="", stderr="boom")
        return subprocess.CompletedProcess(args=cmd, returncode=0, stdout="", stderr="")

    with (
        patch("bookai.commands.git_cmds.git_available", return_value=True),
        patch("bookai.commands.git_cmds.subprocess.run", side_effect=fake_run),
    ):
        result = runner.invoke(app, ["snapshot", "msg"])
    assert result.exit_code == 1
