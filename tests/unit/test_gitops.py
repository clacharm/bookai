"""Tests de la vue Git (statut, diff, commit sélectif, historique, distant) et des réglages."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai import gitops, user_settings
from bookai.config import load_book_toml
from bookai.web.server import create_app
from bookai.web.settings import WebSettings


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """Projet bookai sous git avec un commit, un distant nu et quelques modifications."""
    root = tmp_path / "livres"
    d = root / "livre"
    d.mkdir(parents=True)
    _git(d, "init", "-q", "-b", "main")
    _git(d, "config", "user.email", "test@example.org")
    _git(d, "config", "user.name", "Test")
    (d / "book.toml").write_text('# mon livre\n[project]\nname = "livre"  # titre\n', encoding="utf-8")
    (d / "ch1.tex").write_text("Bonjour\nmonde\n", encoding="utf-8")
    (d / "vieux.tex").write_text("à supprimer\n", encoding="utf-8")
    _git(d, "add", "-A")
    _git(d, "commit", "-q", "-m", "initial")
    bare = tmp_path / "remote.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    _git(d, "remote", "add", "origin", str(bare))
    _git(d, "push", "-q", "-u", "origin", "main")
    # modifications de travail
    (d / "ch1.tex").write_text("Bonjour\nle monde\n", encoding="utf-8")
    (d / "vieux.tex").unlink()
    (d / "ch2.tex").write_text("Nouveau chapitre\n", encoding="utf-8")
    return d


# --- statut / diff / historique ----------------------------------------------------


@pytest.mark.unit
def test_status_lists_changes_branch_and_upstream(repo: Path) -> None:
    st = gitops.status(repo)
    assert st.branch == "main"
    assert st.upstream == "origin/main"
    assert (st.ahead, st.behind) == (0, 0)
    assert {(f.path, f.kind) for f in st.files} == {
        ("ch1.tex", "modifié"),
        ("vieux.tex", "supprimé"),
        ("ch2.tex", "nouveau"),
    }
    assert st.remote_url.endswith("remote.git")


@pytest.mark.unit
def test_status_handles_names_with_spaces_and_accents(repo: Path) -> None:
    (repo / "Référentiel LP.tex").write_text("x\n", encoding="utf-8")
    paths = {f.path for f in gitops.status(repo).files}
    assert "Référentiel LP.tex" in paths


@pytest.mark.unit
def test_diff_of_modified_and_new_file(repo: Path) -> None:
    d = gitops.diff(repo, "ch1.tex")
    assert "-monde" in d and "+le monde" in d
    new = gitops.diff(repo, "ch2.tex")
    assert "+Nouveau chapitre" in new


@pytest.mark.unit
@pytest.mark.security
def test_diff_refuses_paths_that_are_not_changed_files(repo: Path) -> None:
    for bad in ("../../etc/passwd", "book.toml", "--output=/tmp/x"):
        with pytest.raises(gitops.GitOpsError):
            gitops.diff(repo, bad)


@pytest.mark.unit
def test_log_returns_recent_commits(repo: Path) -> None:
    commits = gitops.log(repo, limit=5)
    assert [c.subject for c in commits] == ["initial"]
    assert commits[0].author == "Test" and len(commits[0].short) >= 7


# --- commit sélectif, push, pull ---------------------------------------------------


@pytest.mark.unit
def test_commit_only_selected_files_including_deletion(repo: Path) -> None:
    short = gitops.commit(repo, "corrections ch1", ["ch1.tex", "vieux.tex"])
    assert short
    remaining = {f.path for f in gitops.status(repo).files}
    assert remaining == {"ch2.tex"}  # non sélectionné : toujours en attente
    assert gitops.log(repo, limit=1)[0].subject == "corrections ch1"
    assert gitops.status(repo).ahead == 1


@pytest.mark.unit
def test_commit_requires_message_and_known_paths(repo: Path) -> None:
    with pytest.raises(gitops.GitOpsError):
        gitops.commit(repo, "   ", ["ch1.tex"])
    with pytest.raises(gitops.GitOpsError):
        gitops.commit(repo, "msg", ["book.toml"])
    with pytest.raises(gitops.GitOpsError):
        gitops.commit(repo, "msg", [])


@pytest.mark.unit
def test_push_then_pull_roundtrip(repo: Path, tmp_path: Path) -> None:
    gitops.commit(repo, "travail", ["ch1.tex", "vieux.tex", "ch2.tex"])
    res = gitops.push(repo)
    assert res.success, res.output
    assert gitops.status(repo).ahead == 0
    # un autre poste pousse un commit ; pull en avance rapide
    other = tmp_path / "autre"
    _git(tmp_path, "clone", "-q", str(tmp_path / "remote.git"), str(other))
    _git(other, "config", "user.email", "o@example.org")
    _git(other, "config", "user.name", "Autre")
    (other / "ch3.tex").write_text("ailleurs\n", encoding="utf-8")
    _git(other, "add", "-A")
    _git(other, "commit", "-q", "-m", "depuis un autre poste")
    _git(other, "push", "-q")
    gitops.fetch(repo)
    assert gitops.status(repo).behind == 1
    pulled = gitops.pull(repo)
    assert pulled.success, pulled.output
    assert (repo / "ch3.tex").is_file()


@pytest.mark.unit
def test_push_sets_upstream_when_missing(tmp_path: Path) -> None:
    d = tmp_path / "neuf"
    d.mkdir()
    _git(d, "init", "-q", "-b", "main")
    _git(d, "config", "user.email", "t@example.org")
    _git(d, "config", "user.name", "T")
    (d / "a.tex").write_text("a\n", encoding="utf-8")
    _git(d, "add", "-A")
    _git(d, "commit", "-q", "-m", "a")
    bare = tmp_path / "neuf.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    gitops.set_remote_url(d, str(bare))
    assert gitops.push(d).success
    assert gitops.status(d).upstream == "origin/main"


@pytest.mark.unit
@pytest.mark.security
def test_set_remote_url_validates_format(repo: Path) -> None:
    for bad in ("", "javascript:alert(1)", "-oProxyCommand=evil", "ext::sh -c touch"):
        with pytest.raises(gitops.GitOpsError):
            gitops.set_remote_url(repo, bad)
    gitops.set_remote_url(repo, "https://github.com/clacharm/livre-x.git")
    assert gitops.status(repo).remote_url == "https://github.com/clacharm/livre-x.git"


# --- création du dépôt distant (gh / glab simulés) -------------------------------------


@pytest.mark.unit
def test_create_remote_github_uses_gh_with_settings(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def fake_run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, "https://github.com/clacharm/livre-test\n", "")

    monkeypatch.setattr(gitops, "_run_cli", fake_run)
    _git(repo, "remote", "remove", "origin")
    res = gitops.create_remote(repo, provider="github", owner="clacharm", name="livre-test", visibility="private")
    assert res.success
    cmd = calls[0]
    assert cmd[:3] == ["gh", "repo", "create"]
    assert "clacharm/livre-test" in cmd and "--private" in cmd and "--push" in cmd


@pytest.mark.unit
def test_create_remote_gitlab_uses_glab_then_pushes(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def fake_run(cmd: list[str], **kw: object) -> subprocess.CompletedProcess[str]:
        calls.append((cmd, kw.get("env", {}).get("GITLAB_HOST")))
        return subprocess.CompletedProcess(cmd, 0, "", "")

    pushed = {}
    monkeypatch.setattr(gitops, "_run_cli", fake_run)
    monkeypatch.setattr(gitops, "push", lambda d: pushed.setdefault("ok", gitops.GitResult(True, "")))
    _git(repo, "remote", "remove", "origin")
    res = gitops.create_remote(
        repo,
        provider="gitlab",
        owner="c.lacharmoise",
        name="livre-test",
        visibility="private",
        gitlab_host="forge.univ-lyon1.fr",
    )
    assert res.success
    cmd, host = calls[0]
    assert cmd[:3] == ["glab", "repo", "create"] and "c.lacharmoise/livre-test" in cmd and "--private" in cmd
    assert host == "forge.univ-lyon1.fr"
    assert gitops.status(repo).remote_url == "https://forge.univ-lyon1.fr/c.lacharmoise/livre-test.git"
    assert pushed["ok"].success


@pytest.mark.unit
def test_create_remote_refuses_when_origin_exists(repo: Path) -> None:
    with pytest.raises(gitops.GitOpsError):
        gitops.create_remote(repo, provider="github", owner="clacharm", name="livre-test")


@pytest.mark.unit
def test_suggest_repo_name_from_slug() -> None:
    s = user_settings.GitSettings()
    assert gitops.suggest_repo_name("vhdlia_livre_ia", s) == "livre-vhdlia_livre_ia"
    assert gitops.suggest_repo_name("Pedagogie~BUT~GEII~cyber_but2_api", s) == "peda-but-geii-cyber_but2_api"


# --- réglages globaux et par projet ----------------------------------------------------


@pytest.mark.unit
def test_user_settings_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOOKAI_CONFIG_DIR", str(tmp_path / "cfg"))
    s = user_settings.load()
    assert s.git.provider == "github" and s.git.visibility == "private"
    s.git.github_owner = "clacharm"
    s.git.gitlab_host = "forge.univ-lyon1.fr"
    user_settings.save(s)
    again = user_settings.load()
    assert again.git.github_owner == "clacharm"
    assert again.git.gitlab_host == "forge.univ-lyon1.fr"


@pytest.mark.unit
def test_project_git_settings_saved_in_book_toml_preserving_comments(repo: Path) -> None:
    gitops.save_project_git_settings(repo, {"provider": "gitlab", "owner": "c.lacharmoise", "repo_name": "x"})
    text = (repo / "book.toml").read_text(encoding="utf-8")
    assert "# mon livre" in text and "# titre" in text  # commentaires préservés
    cfg = load_book_toml(repo / "book.toml")
    assert (cfg.git.provider, cfg.git.owner, cfg.git.repo_name) == ("gitlab", "c.lacharmoise", "x")
    gitops.save_project_git_settings(repo, {"provider": None, "owner": None, "repo_name": None})
    cfg = load_book_toml(repo / "book.toml")
    assert cfg.git.provider is None


# --- API -----------------------------------------------------------------------------------


@pytest.fixture
def client(repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("BOOKAI_CONFIG_DIR", str(tmp_path / "cfg"))
    return TestClient(create_app(WebSettings(books_root=repo.parent)))


@pytest.mark.api
def test_api_status_diff_commit_log(client: TestClient) -> None:
    st = client.get("/api/projects/livre/git").json()
    assert st["branch"] == "main" and len(st["files"]) == 3
    assert st["suggested_repo_name"] == "livre-livre"
    d = client.get("/api/projects/livre/git/diff", params={"path": "ch1.tex"}).json()
    assert "+le monde" in d["diff"]
    assert client.get("/api/projects/livre/git/diff", params={"path": "../x"}).status_code == 400
    r = client.post("/api/projects/livre/git/commit", json={"message": "ch1", "paths": ["ch1.tex"]})
    assert r.status_code == 200 and r.json()["commit"]
    assert client.get("/api/projects/livre/git/log").json()["commits"][0]["subject"] == "ch1"


@pytest.mark.api
def test_api_push_and_project_settings(client: TestClient) -> None:
    client.post(
        "/api/projects/livre/git/commit", json={"message": "tout", "paths": ["ch1.tex", "vieux.tex", "ch2.tex"]}
    )
    assert client.post("/api/projects/livre/git/push").json()["success"] is True
    put = client.put("/api/projects/livre/git/settings", json={"provider": "gitlab", "owner": "moi", "repo_name": None})
    assert put.status_code == 200
    assert client.get("/api/projects/livre/git/settings").json()["provider"] == "gitlab"


@pytest.mark.api
def test_api_global_settings_and_auth(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    body = client.get("/api/settings").json()
    assert body["git"]["provider"] == "github"
    body["git"]["github_owner"] = "clacharm"
    assert client.put("/api/settings", json=body).status_code == 200
    assert client.get("/api/settings").json()["git"]["github_owner"] == "clacharm"
    monkeypatch.setattr(gitops, "auth_status", lambda provider, host=None: gitops.AuthStatus(True, "clacharm", ""))
    auth = client.get("/api/settings/git/auth").json()
    assert auth["github"]["logged_in"] is True


@pytest.mark.api
def test_api_project_summary_reports_unpushed_commits(client: TestClient) -> None:
    client.post("/api/projects/livre/git/commit", json={"message": "x", "paths": ["ch1.tex"]})
    summary = client.get("/api/projects").json()[0]
    assert summary["git_has_remote"] is True
    assert summary["git_ahead"] == 1
    assert summary["git_behind"] == 0
    detail = client.get("/api/projects/livre").json()["git"]
    assert (detail["ahead"], detail["behind"], detail["has_remote"]) == (1, 0, True)


def _push_from_elsewhere(repo: Path, tmp_path: Path) -> None:
    """Un commit poussé depuis une autre machine, puis un fetch local (sans merge)."""
    other = tmp_path / "ailleurs"
    bare = _git(repo, "remote", "get-url", "origin")
    _git(tmp_path, "clone", "-q", bare, str(other))
    _git(other, "config", "user.email", "autre@example.org")
    _git(other, "config", "user.name", "Autre")
    (other / "ch9.tex").write_text("ailleurs\n", encoding="utf-8")
    _git(other, "add", "-A")
    _git(other, "commit", "-q", "-m", "depuis l'iPad")
    _git(other, "push", "-q", "origin", "main")
    _git(repo, "fetch", "-q", "origin")


@pytest.mark.unit
def test_sync_state_counts_commits_to_pull_and_push(repo: Path, tmp_path: Path) -> None:
    assert gitops.sync_state(repo) == gitops.SyncState(0, 0, True)
    _push_from_elsewhere(repo, tmp_path)
    assert gitops.sync_state(repo) == gitops.SyncState(0, 1, True)
    _git(repo, "commit", "-q", "-am", "local")
    assert gitops.sync_state(repo) == gitops.SyncState(1, 1, True)
    _git(repo, "branch", "--unset-upstream")
    assert gitops.sync_state(repo) == gitops.SyncState(None, None, True)


@pytest.mark.api
def test_api_project_reports_commits_to_pull(client: TestClient, repo: Path, tmp_path: Path) -> None:
    """Le bouton Git de la page projet doit pouvoir passer au rouge quand le distant a avancé."""
    _push_from_elsewhere(repo, tmp_path)
    summary = client.get("/api/projects").json()[0]
    assert (summary["git_ahead"], summary["git_behind"]) == (0, 1)
    detail = client.get("/api/projects/livre").json()["git"]
    assert (detail["ahead"], detail["behind"]) == (0, 1)
