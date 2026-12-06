"""Tests endpoints templates et creation de projet."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai import gitops, user_settings
from bookai.web.server import create_app
from bookai.web.settings import WebSettings


@pytest.fixture
def fake_root(tmp_path: Path) -> Path:
    """books_root contenant deja un projet 'demo' pour tester les conflits."""
    p = tmp_path / "demo"
    p.mkdir()
    (p / "book.toml").write_text(
        """[project]
name = "demo"
type = "single-book"
language = "fr"

[latex]
main = "main.tex"
""",
        encoding="utf-8",
    )
    (p / "main.tex").write_text(
        r"\documentclass{article}\begin{document}x\end{document}",
        encoding="utf-8",
    )
    return tmp_path


def _client(fake_root: Path) -> TestClient:
    app = create_app(WebSettings(books_root=fake_root))
    return TestClient(app)


def test_list_templates_returns_known(fake_root: Path) -> None:
    r = _client(fake_root).get("/api/templates")
    assert r.status_code == 200
    ids = [t["id"] for t in r.json()]
    assert "mono-livre" in ids
    assert "collection" in ids
    assert "livre-complet" in ids
    assert "fascicule-pedago" in ids
    assert "vide" in ids


def test_create_project_mono_livre(fake_root: Path) -> None:
    r = _client(fake_root).post(
        "/api/projects/create",
        json={
            "template_id": "mono-livre",
            "slug": "demo-mono",
            "params": {"name": "Demo Mono", "language": "fr", "git_init": False},
        },
    )
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["slug"] == "demo-mono"
    assert body["template_id"] == "mono-livre"
    assert (fake_root / "demo-mono" / "book.toml").is_file()
    assert (fake_root / "demo-mono" / "sources" / "main.tex").is_file()
    assert (fake_root / "demo-mono" / ".gitignore").is_file()
    assert "/epub/" in (fake_root / "demo-mono" / ".gitignore").read_text(encoding="utf-8").splitlines()
    # Pas de git_init demande
    assert not (fake_root / "demo-mono" / ".git").exists()


def test_create_project_collection(fake_root: Path) -> None:
    r = _client(fake_root).post(
        "/api/projects/create",
        json={
            "template_id": "collection",
            "slug": "demo-coll",
            "params": {
                "name": "Demo Coll",
                "language": "fr",
                "n_tomes": 3,
                "git_init": False,
            },
        },
    )
    assert r.status_code == 201, r.text
    for i in (1, 2, 3):
        assert (fake_root / "demo-coll" / f"tome-{i}" / "livre.tex").is_file()
        assert (fake_root / "demo-coll" / f"tome-{i}" / "chapitres" / "chapitre-01.tex").is_file()


def test_create_project_slug_invalid(fake_root: Path) -> None:
    r = _client(fake_root).post(
        "/api/projects/create",
        json={"template_id": "mono-livre", "slug": "Bad Slug", "params": {}},
    )
    assert r.status_code == 400


def test_create_project_conflict(fake_root: Path) -> None:
    # demo existe deja dans la fixture
    r = _client(fake_root).post(
        "/api/projects/create",
        json={"template_id": "mono-livre", "slug": "demo", "params": {}},
    )
    assert r.status_code == 409


def test_create_project_unknown_template(fake_root: Path) -> None:
    r = _client(fake_root).post(
        "/api/projects/create",
        json={"template_id": "does-not-exist", "slug": "x", "params": {}},
    )
    assert r.status_code == 404


# --- dépôt d'un nouveau livre ------------------------------------------------------


@pytest.fixture
def git_identity(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Identité git et réglages bookai isolés (pas de ~/.config, pas d'identité requise)."""
    monkeypatch.setenv("BOOKAI_CONFIG_DIR", str(tmp_path / "cfg"))
    for var in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{var}_NAME", "Test")
        monkeypatch.setenv(f"{var}_EMAIL", "test@example.org")


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.mark.usefixtures("git_identity")
def test_create_project_commits_initial_state(fake_root: Path) -> None:
    """Le dépôt du nouveau livre a un premier commit et un arbre propre : prêt à pousser."""
    r = _client(fake_root).post(
        "/api/projects/create",
        json={"template_id": "mono-livre", "slug": "neuf", "params": {"name": "Neuf"}},
    )
    assert r.status_code == 201, r.text
    d = fake_root / "neuf"
    assert _git(d, "rev-list", "--count", "HEAD") == "1"
    assert _git(d, "status", "--porcelain") == ""
    assert "book.toml" in _git(d, "ls-files").splitlines()
    assert r.json()["remote"] is None  # pas demandé


@pytest.mark.usefixtures("git_identity")
def test_create_project_creates_private_remote_with_conventional_name(
    fake_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[list[str]] = []

    def fake_run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "https://github.com/clacharm/livre-neuf\n", "")

    monkeypatch.setattr(gitops, "_run_cli", fake_run)
    user_settings.save(user_settings.UserSettings.model_validate({"git": {"github_owner": "clacharm"}}))
    r = _client(fake_root).post(
        "/api/projects/create",
        json={"template_id": "mono-livre", "slug": "neuf", "params": {"name": "Neuf", "create_remote": True}},
    )
    assert r.status_code == 201, r.text
    assert r.json()["remote"]["success"] is True
    assert calls[0][:4] == ["gh", "repo", "create", "clacharm/livre-neuf"]
    assert "--private" in calls[0]


@pytest.mark.usefixtures("git_identity")
def test_create_project_remote_failure_keeps_project(fake_root: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        gitops, "_run_cli", lambda cmd, **kw: subprocess.CompletedProcess(cmd, 1, "", "gh: not logged in")
    )
    user_settings.save(user_settings.UserSettings.model_validate({"git": {"github_owner": "clacharm"}}))
    r = _client(fake_root).post(
        "/api/projects/create",
        json={"template_id": "mono-livre", "slug": "neuf", "params": {"name": "Neuf", "create_remote": True}},
    )
    assert r.status_code == 201, r.text
    assert r.json()["remote"] == {"success": False, "output": "gh: not logged in"}
    assert (fake_root / "neuf" / "book.toml").is_file()
