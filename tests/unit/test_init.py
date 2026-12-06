"""Tests pour bookai init."""

from __future__ import annotations

import subprocess
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from bookai.cli import app
from bookai.templates.tree import PROJECT_DIRS


@pytest.fixture(autouse=True)
def no_real_remote(monkeypatch: pytest.MonkeyPatch) -> None:
    """Jamais de gh/glab réel depuis les tests : la création du distant est simulée (échec propre)."""
    from bookai import gitops

    monkeypatch.setattr(
        "bookai.commands.init_cmd.create_project_remote",
        lambda _dir, _slug: gitops.GitResult(False, "simulé : pas de distant en test"),
    )


def _run(args: list[str], cwd: Path) -> object:
    runner = CliRunner()
    with patch("bookai.commands.init_cmd.Path.cwd", return_value=cwd):
        return runner.invoke(app, args)


def test_init_creates_structure(tmp_path: Path) -> None:
    result = _run(["init", "mon-livre", "--no-git"], tmp_path)
    assert result.exit_code == 0, result.output
    assert (tmp_path / "book.toml").is_file()
    assert (tmp_path / "README.md").is_file()
    assert (tmp_path / ".gitignore").is_file()
    # EPUB générés par `bookai export epub` : jamais versionnés
    assert "/epub/" in (tmp_path / ".gitignore").read_text(encoding="utf-8").splitlines()
    for d in PROJECT_DIRS:
        assert (tmp_path / d).is_dir(), f"manque : {d}"
        assert (tmp_path / d / ".gitkeep").exists()
    # Le nom doit apparaître dans book.toml.
    assert 'name = "mon-livre"' in (tmp_path / "book.toml").read_text(encoding="utf-8")


def test_init_default_name_uses_cwd(tmp_path: Path) -> None:
    target = tmp_path / "auto-nomme"
    target.mkdir()
    result = _run(["init", "--no-git"], target)
    assert result.exit_code == 0, result.output
    content = (target / "book.toml").read_text(encoding="utf-8")
    assert 'name = "auto-nomme"' in content


def test_init_fails_if_book_toml_exists(tmp_path: Path) -> None:
    (tmp_path / "book.toml").write_text("existing", encoding="utf-8")
    result = _run(["init", "--no-git"], tmp_path)
    assert result.exit_code == 1
    assert "existe déjà" in result.output


def test_init_force_overwrites(tmp_path: Path) -> None:
    (tmp_path / "book.toml").write_text("existing", encoding="utf-8")
    result = _run(["init", "monlivre", "--no-git", "--force"], tmp_path)
    assert result.exit_code == 0
    assert 'name = "monlivre"' in (tmp_path / "book.toml").read_text(encoding="utf-8")


def test_init_no_git_skips_git_init(tmp_path: Path) -> None:
    result = _run(["init", "x", "--no-git"], tmp_path)
    assert result.exit_code == 0
    assert not (tmp_path / ".git").exists()


def test_init_with_git_makes_initial_commit(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{var}_NAME", "Test")
        monkeypatch.setenv(f"{var}_EMAIL", "test@example.org")
    result = _run(["init", "neuf"], tmp_path)
    assert result.exit_code == 0, result.output
    log = subprocess.run(["git", "log", "--oneline"], cwd=tmp_path, capture_output=True, text=True, check=True)
    assert len(log.stdout.splitlines()) == 1
    status = subprocess.run(["git", "status", "--porcelain"], cwd=tmp_path, capture_output=True, text=True, check=True)
    assert status.stdout == ""


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def test_init_under_socle_creates_remote_and_pushes_inventory(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Sous un socle suivi : pull avant, distant créé, projets.tsv commité et poussé après."""
    from bookai import gitops

    for var in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{var}_NAME", "Test")
        monkeypatch.setenv(f"{var}_EMAIL", "test@example.org")
    books = tmp_path / "Mes_Livres"
    books.mkdir()
    _git(books, "init", "-q", "-b", "main")
    (books / ".gitignore").write_text("/*\n!/.gitignore\n!/projets.tsv\n", encoding="utf-8")
    (books / "projets.tsv").write_text("# chemin\turl_origin\tbranche\n", encoding="utf-8")
    _git(books, "add", "-A")
    _git(books, "commit", "-q", "-m", "socle")
    bare = tmp_path / "socle.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    _git(books, "remote", "add", "origin", str(bare))
    _git(books, "push", "-q", "-u", "origin", "main")

    calls: list[str] = []

    def fake_remote(project_dir: Path, slug: str) -> gitops.GitResult:
        calls.append(slug)
        gitops.set_remote_url(project_dir, "https://github.com/clacharm/livre-nouveau.git")
        return gitops.GitResult(True, "créé")

    monkeypatch.setattr("bookai.commands.init_cmd.create_project_remote", fake_remote)
    project = books / "nouveau"
    project.mkdir()
    result = _run(["init", "Nouveau"], project)
    assert result.exit_code == 0, result.output
    assert calls == ["nouveau"]
    assert "socle" in result.output and "poussé" in result.output
    assert "nouveau\thttps://github.com/clacharm/livre-nouveau.git\tmain" in _git(bare, "show", "main:projets.tsv")
    assert _git(bare, "log", "--format=%s", "-1") == "inventaire : nouveau"


def test_init_no_remote_skips_remote(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    for var in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{var}_NAME", "Test")
        monkeypatch.setenv(f"{var}_EMAIL", "test@example.org")
    called = []
    monkeypatch.setattr("bookai.commands.init_cmd.create_project_remote", lambda d, s: called.append(s))
    result = _run(["init", "Seul", "--no-remote"], tmp_path)
    assert result.exit_code == 0, result.output
    assert called == []
