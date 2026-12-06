"""Tests pour bookai.git."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest

from bookai.errors import GitError
from bookai.git import git_branch, git_init, git_snapshot, git_status_porcelain


def test_git_init_success(tmp_path: Path) -> None:
    with patch("bookai.git.git_available", return_value=True), patch("bookai.git.subprocess.run") as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="", stderr="")
        git_init(tmp_path)
    mock_run.assert_called_once()


def test_git_init_unavailable(tmp_path: Path) -> None:
    with patch("bookai.git.git_available", return_value=False), pytest.raises(GitError, match="git non installé"):
        git_init(tmp_path)


def test_git_init_failed(tmp_path: Path) -> None:
    with patch("bookai.git.git_available", return_value=True), patch("bookai.git.subprocess.run") as mock_run:
        mock_run.side_effect = subprocess.CalledProcessError(1, "git", stderr="boom")
        with pytest.raises(GitError, match="boom"):
            git_init(tmp_path)


def test_git_status_porcelain(tmp_path: Path) -> None:
    with patch("bookai.git.git_available", return_value=True), patch("bookai.git.subprocess.run") as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout=" M file.tex\n", stderr="")
        out = git_status_porcelain(tmp_path)
    assert "file.tex" in out


def test_git_status_porcelain_unavailable(tmp_path: Path) -> None:
    with patch("bookai.git.git_available", return_value=False), pytest.raises(GitError):
        git_status_porcelain(tmp_path)


def test_git_branch_success(tmp_path: Path) -> None:
    with patch("bookai.git.git_available", return_value=True), patch("bookai.git.subprocess.run") as mock_run:
        mock_run.return_value = subprocess.CompletedProcess(args=[], returncode=0, stdout="main\n", stderr="")
        b = git_branch(tmp_path)
    assert b == "main"


def test_git_branch_failure(tmp_path: Path) -> None:
    with patch("bookai.git.git_available", return_value=True), patch("bookai.git.subprocess.run") as mock_run:
        mock_run.side_effect = subprocess.CalledProcessError(1, "git")
        assert git_branch(tmp_path) is None


def test_git_branch_unavailable(tmp_path: Path) -> None:
    with patch("bookai.git.git_available", return_value=False):
        assert git_branch(tmp_path) is None


def _init_repo(tmp_path: Path) -> None:
    """Initialise un vrai depot git avec identite locale pour les commits."""
    git_init(tmp_path)
    for args in (["config", "user.email", "t@t.io"], ["config", "user.name", "t"]):
        subprocess.run(["git", *args], cwd=tmp_path, check=True, capture_output=True)


def test_git_snapshot_creates_commit(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    commit = git_snapshot(tmp_path, "wip test")
    assert commit is not None
    assert git_status_porcelain(tmp_path).strip() == ""  # arbre propre apres commit


def test_git_snapshot_clean_tree_returns_none(tmp_path: Path) -> None:
    _init_repo(tmp_path)
    (tmp_path / "a.txt").write_text("hello", encoding="utf-8")
    git_snapshot(tmp_path, "wip 1")
    assert git_snapshot(tmp_path, "wip 2") is None  # plus rien a committer


def test_git_snapshot_unavailable(tmp_path: Path) -> None:
    with patch("bookai.git.git_available", return_value=False), pytest.raises(GitError):
        git_snapshot(tmp_path, "wip")
