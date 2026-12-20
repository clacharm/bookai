"""Tests du socle : dépôt Git de books_root, inventaire projets.tsv, isolation des projets."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai import gitops, socle
from bookai.errors import GitError
from bookai.git import git_snapshot
from bookai.user_settings import GitSettings
from bookai.web import startup_sync
from bookai.web.server import create_app
from bookai.web.settings import WebSettings

WHITELIST = "/*\n!/.gitignore\n!/_shared/\n!/projets.tsv\n"


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _init(d: Path) -> None:
    _git(d, "init", "-q", "-b", "main")
    _git(d, "config", "user.email", "test@example.org")
    _git(d, "config", "user.name", "Test")


def _project(root: Path, rel: str, *, repo: bool = True, url: str = "") -> Path:
    d = root / rel
    d.mkdir(parents=True)
    (d / "book.toml").write_text(f'[project]\nname = "{d.name}"\n', encoding="utf-8")
    if repo:
        _init(d)
        if url:
            _git(d, "remote", "add", "origin", url)
    return d


@pytest.fixture
def books(tmp_path: Path) -> Path:
    """Racine des livres = socle (liste blanche) + 2 livres, dont un pédagogique sans distant."""
    root = tmp_path / "Mes_Livres"
    (root / "_shared").mkdir(parents=True)
    (root / "_shared" / "livre-commun.sty").write_text("% style\n", encoding="utf-8")
    (root / ".gitignore").write_text(WHITELIST, encoding="utf-8")
    _init(root)
    _project(root, "radio", url="https://github.com/clacharm/livre-radio.git")
    _project(root, "Pedagogie/BUT/GEII/integra")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "socle")
    return root


@pytest.mark.unit
def test_inventory_lists_project_repos_sorted(books: Path) -> None:
    entries = socle.inventory(books)
    assert [(e.path, e.url, e.branch) for e in entries] == [
        ("Pedagogie/BUT/GEII/integra", "", "main"),
        ("radio", "https://github.com/clacharm/livre-radio.git", "main"),
    ]


@pytest.mark.unit
def test_write_inventory_same_format_as_shell_script(books: Path) -> None:
    assert socle.write_inventory(books) is True
    text = (books / "projets.tsv").read_text(encoding="utf-8")
    assert text.splitlines()[0] == "# chemin\turl_origin\tbranche"
    assert "radio\thttps://github.com/clacharm/livre-radio.git\tmain" in text
    assert socle.write_inventory(books) is False  # inchangé : pas de réécriture


@pytest.mark.unit
def test_write_inventory_without_socle_does_nothing(tmp_path: Path) -> None:
    _project(tmp_path, "radio")
    assert socle.write_inventory(tmp_path) is False
    assert not (tmp_path / "projets.tsv").exists()


@pytest.mark.unit
def test_status_flags_missing_remote_repo_and_stale_inventory(books: Path) -> None:
    _project(books, "nouveau", repo=False)
    st = socle.status(books)
    assert st.is_socle
    assert st.inventory_stale
    assert st.without_remote == ["Pedagogie/BUT/GEII/integra"]
    assert st.without_repo == ["nouveau"]
    assert st.not_excluded == []
    # Les livres ne sont jamais vus comme des modifications du socle.
    assert st.repo.files == []


@pytest.mark.unit
def test_status_flags_project_not_excluded_by_gitignore(books: Path) -> None:
    (books / ".gitignore").write_text(WHITELIST + "!/radio/\n", encoding="utf-8")
    assert socle.status(books).not_excluded == ["radio"]


@pytest.mark.unit
def test_git_never_climbs_from_project_to_socle(books: Path) -> None:
    """Un projet sans .git ne doit jamais commiter dans le socle."""
    orphan = _project(books, "orphelin", repo=False)
    (books / "_shared" / "livre-commun.sty").write_text("% modifié\n", encoding="utf-8")
    with pytest.raises(GitError):
        git_snapshot(orphan, "wip")
    assert _git(books, "rev-list", "--count", "HEAD") == "1"
    assert not gitops.status(orphan).is_repo


# --- API -----------------------------------------------------------------------


@pytest.fixture
def client(books: Path) -> TestClient:
    return TestClient(create_app(WebSettings(books_root=books)))


@pytest.mark.api
def test_api_socle_status_commit_and_inventory(client: TestClient, books: Path) -> None:
    (books / "_shared" / "livre-commun.sty").write_text("% v2\n", encoding="utf-8")
    data = client.get("/api/socle").json()
    assert data["is_socle"] is True
    assert data["n_repos"] == 2
    assert [f["path"] for f in data["files"]] == ["_shared/livre-commun.sty"]

    r = client.post("/api/socle/commit", json={"message": "style v2", "paths": ["_shared/livre-commun.sty"]})
    assert r.status_code == 200
    assert client.get("/api/socle/log").json()["commits"][0]["subject"] == "style v2"

    assert client.post("/api/socle/inventory").json()["output"] == "projets.tsv mis à jour"
    assert client.get("/api/socle").json()["inventory_stale"] is False


@pytest.mark.api
def test_api_socle_absent(tmp_path: Path) -> None:
    c = TestClient(create_app(WebSettings(books_root=tmp_path)))
    assert c.get("/api/socle").json()["is_socle"] is False
    assert c.post("/api/socle/push").status_code == 409


@pytest.mark.api
def test_api_set_remote_refreshes_inventory(client: TestClient, books: Path) -> None:
    url = "https://github.com/clacharm/peda-but-geii-integra.git"
    slug = "Pedagogie~BUT~GEII~integra"
    assert client.put(f"/api/projects/{slug}/git/remote", json={"url": url}).status_code == 200
    assert f"Pedagogie/BUT/GEII/integra\t{url}\tmain" in (books / "projets.tsv").read_text(encoding="utf-8")


# --- Synchronisation multi-machines ------------------------------------------------


@pytest.fixture
def origin_repo(tmp_path: Path) -> tuple[Path, Path]:
    """(dépôt nu servant de distant, copie de travail pour y pousser des commits)."""
    src = tmp_path / "remote-src"
    src.mkdir()
    _init(src)
    (src / "book.toml").write_text('[project]\nname = "distant"\n', encoding="utf-8")
    _git(src, "add", "-A")
    _git(src, "commit", "-q", "-m", "init")
    bare = tmp_path / "remote.git"
    _git(tmp_path, "clone", "-q", "--bare", str(src), str(bare))
    return bare, src


def _append_inventory(books: Path, line: str) -> None:
    socle.write_inventory(books)
    inv = books / socle.INVENTORY_FILE
    inv.write_text(inv.read_text(encoding="utf-8") + line + "\n", encoding="utf-8")


@pytest.mark.unit
def test_read_inventory_and_restore_missing(books: Path, origin_repo: tuple[Path, Path]) -> None:
    bare, _ = origin_repo
    _append_inventory(books, f"nouveau/livre\t{bare}\tmain")
    assert [e.path for e in socle.read_inventory(books)] == ["Pedagogie/BUT/GEII/integra", "radio", "nouveau/livre"]
    assert [e.path for e in socle.missing_entries(books)] == ["nouveau/livre"]
    assert socle.restore_missing(books) == [socle.ProjectOp("nouveau/livre", True, "cloné")]
    assert (books / "nouveau" / "livre" / "book.toml").is_file()
    assert socle.restore_missing(books) == []  # idempotent


@pytest.mark.unit
@pytest.mark.security
def test_restore_rejects_unsafe_paths(books: Path, tmp_path: Path) -> None:
    for bad in ("../evasion", "/abs/olu", "_shared/x", ".cache/x", "a/b/c/d/e/f/g"):
        (books / socle.INVENTORY_FILE).write_text(
            f"{socle.INVENTORY_HEADER}\n{bad}\t{tmp_path}\tmain\n", encoding="utf-8"
        )
        ops = socle.restore_missing(books)
        assert len(ops) == 1 and ops[0].success is False, bad
        assert "invalide" in ops[0].output or "profond" in ops[0].output, bad
    assert not (tmp_path / "evasion").exists()


@pytest.mark.unit
def test_restore_without_remote_is_reported(books: Path) -> None:
    _append_inventory(books, "perdu\t\tmain")
    ops = socle.restore_missing(books)
    assert ops[0].success is False and "aucun distant" in ops[0].output


@pytest.mark.unit
def test_pull_all_fast_forwards_tracking_repos(books: Path, origin_repo: tuple[Path, Path]) -> None:
    bare, src = origin_repo
    _git(books, "clone", "-q", str(bare), "clone1")
    (src / "ch.tex").write_text("x", encoding="utf-8")
    _git(src, "add", "-A")
    _git(src, "commit", "-q", "-m", "ch")
    _git(src, "push", "-q", str(bare), "main")
    res = {o.path: o for o in socle.pull_all(books)}
    assert res["clone1"].success and res["clone1"].output.startswith("mis à jour")
    assert (books / "clone1" / "ch.tex").is_file()
    # radio a un distant mais aucune branche suivie : ignoré, jamais de réseau
    assert res["radio"] == socle.ProjectOp("radio", True, "ignoré : pas de branche suivie")
    assert "Pedagogie/BUT/GEII/integra" not in res  # sans distant
    assert {o.path: o.output for o in socle.pull_all(books)}["clone1"] == "déjà à jour"


@pytest.mark.unit
def test_update_pulls_socle_restores_and_refreshes_inventory(
    books: Path, origin_repo: tuple[Path, Path], tmp_path: Path
) -> None:
    bare, _ = origin_repo
    _append_inventory(books, f"nouveau/livre\t{bare}\tmain")
    report = socle.update(books)
    assert report.socle is None  # le socle de test ne suit aucune branche
    assert report.restored == [socle.ProjectOp("nouveau/livre", True, "cloné")]
    assert report.inventory_updated is True
    assert "nouveau/livre\t" in (books / socle.INVENTORY_FILE).read_text(encoding="utf-8")


@pytest.mark.unit
def test_suggest_path_inverts_repo_naming(books: Path) -> None:
    gs = GitSettings(github_owner="clacharm")
    assert socle.suggest_path("livre-radio", gs, books) == "radio"
    assert socle.suggest_path("peda-but-geii-enquetes_anfr", gs, books) == "Pedagogie/BUT/GEII/enquetes_anfr"
    assert socle.suggest_path("peda-lp-aero-supports", gs, books) == "Pedagogie/lp-aero-supports"
    assert socle.suggest_path("autre", gs, books) == "autre"


@pytest.mark.unit
def test_remote_candidates_filters_known_and_foreign(books: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rows = [
        {"name": "livre-radio", "url": "https://github.com/clacharm/livre-radio", "updatedAt": "2026-10-01T00:00:00Z"},
        {
            "name": "peda-but-geii-enquetes_anfr",
            "url": "https://github.com/clacharm/peda-but-geii-enquetes_anfr",
            "updatedAt": "2026-10-22T16:26:49Z",
        },
        {
            "name": "livre-nouveau",
            "url": "https://github.com/clacharm/livre-nouveau",
            "updatedAt": "2026-09-01T00:00:00Z",
        },
        {"name": "therion", "url": "https://github.com/clacharm/therion", "updatedAt": "2026-10-22T00:00:00Z"},
    ]
    calls: list[list[str]] = []

    def fake_cli(cmd: list[str], **_kw: object) -> subprocess.CompletedProcess[str]:
        calls.append(cmd)
        return subprocess.CompletedProcess(cmd, 0, json.dumps(rows), "")

    monkeypatch.setattr(gitops, "_run_cli", fake_cli)
    monkeypatch.setattr(gitops.shutil, "which", lambda _name: "/usr/bin/gh")
    cands = socle.remote_candidates(books, GitSettings(github_owner="clacharm"))
    assert [(c.name, c.suggested_path, c.exists_locally) for c in cands] == [
        ("peda-but-geii-enquetes_anfr", "Pedagogie/BUT/GEII/enquetes_anfr", False),
        ("livre-nouveau", "nouveau", False),
    ]
    assert cands[0].url.endswith(".git")
    assert calls[0][:3] == ["gh", "repo", "list"]


@pytest.mark.api
def test_api_socle_update_pull_all_and_clone(client: TestClient, books: Path, origin_repo: tuple[Path, Path]) -> None:
    bare, _ = origin_repo
    _append_inventory(books, f"nouveau/livre\t{bare}\tmain")
    data = client.post("/api/socle/update").json()
    assert data["restored"] == [{"path": "nouveau/livre", "success": True, "output": "cloné"}]
    assert data["inventory_updated"] is True and data["socle"] is None

    results = client.post("/api/socle/pull-all").json()["results"]
    assert {r["path"]: r["output"] for r in results}["nouveau/livre"] == "déjà à jour"

    assert client.post("/api/socle/clone", json={"url": str(bare), "path": "../x"}).status_code == 400
    assert client.post("/api/socle/clone", json={"url": "-oops", "path": "livres/x"}).status_code == 400
    op = client.post("/api/socle/clone", json={"url": str(bare), "path": "livres/x"}).json()
    assert op == {"path": "livres/x", "success": True, "output": "cloné"}
    assert "livres/x\t" in (books / socle.INVENTORY_FILE).read_text(encoding="utf-8")
    assert client.post("/api/socle/clone", json={"url": str(bare), "path": "livres/x"}).status_code == 400


@pytest.mark.api
def test_api_socle_remote_new_reports_missing_cli(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(gitops.shutil, "which", lambda _name: None)
    monkeypatch.setenv("BOOKAI_CONFIG_DIR", "/nonexistent/bookai-config")
    data = client.get("/api/socle/remote-new").json()
    assert data["candidates"] == []
    assert data["error"] and ("gh" in data["error"] or "Compte" in data["error"])


# --- Inventaire poussé, socle tiré au démarrage ------------------------------------


@pytest.fixture
def tracked_books(books: Path, tmp_path: Path) -> tuple[Path, Path]:
    """Socle qui suit un dépôt nu : (books_root, dépôt nu)."""
    bare = tmp_path / "socle.git"
    _git(tmp_path, "init", "-q", "--bare", "-b", "main", str(bare))
    _git(books, "remote", "add", "origin", str(bare))
    _git(books, "push", "-q", "-u", "origin", "main")
    return books, bare


@pytest.mark.unit
def test_find_socle_from_nested_project(books: Path, tmp_path: Path) -> None:
    socle.write_inventory(books)
    assert socle.find_socle(books / "Pedagogie" / "BUT" / "GEII" / "integra") == books
    assert socle.find_socle(books / "radio") == books
    assert socle.find_socle(tmp_path / "ailleurs" / "x") is None


@pytest.mark.unit
def test_publish_inventory_commits_and_pushes(tracked_books: tuple[Path, Path], origin_repo: tuple[Path, Path]) -> None:
    books, bare = tracked_books
    r = socle.publish_inventory(books, "inventaire : test")
    assert r is not None and r.success and "poussé" in r.output
    assert _git(bare, "log", "--format=%s", "-1") == "inventaire : test"
    assert socle.publish_inventory(books, "inventaire : rien") is None  # rien de nouveau
    # Un nouveau dépôt de projet avec distant : l'inventaire change, nouveau commit poussé.
    _git(books, "clone", "-q", str(origin_repo[0]), "nouveau")
    r = socle.publish_inventory(books, "inventaire : nouveau")
    assert r is not None and r.success
    assert "nouveau\t" in _git(bare, "show", "main:projets.tsv")


@pytest.mark.unit
def test_pull_socle_requires_upstream(books: Path, tracked_books: tuple[Path, Path]) -> None:
    assert socle.pull_socle(books / "radio") is None  # pas de branche suivie
    r = socle.pull_socle(tracked_books[0])
    assert r is not None and r.success


@pytest.mark.api
def test_startup_sync_runs_when_enabled(tracked_books: tuple[Path, Path], origin_repo: tuple[Path, Path]) -> None:
    books, bare = tracked_books
    _append_inventory(books, f"nouveau/livre\t{origin_repo[0]}\tmain")
    _git(books, "add", socle.INVENTORY_FILE)
    _git(books, "commit", "-q", "-m", "inventaire : nouveau/livre")
    _git(books, "push", "-q")
    client = TestClient(create_app(WebSettings(books_root=books, auto_sync=True)))
    st = startup_sync.wait(30)
    assert st.status == "done", st
    data = client.get("/api/socle/startup").json()
    assert data["status"] == "done"
    assert data["socle"]["success"] is True
    assert data["restored"] == [{"path": "nouveau/livre", "success": True, "output": "cloné"}]
    assert (books / "nouveau" / "livre" / "book.toml").is_file()
    assert data["inventory"] is None or data["inventory"]["success"] is True


@pytest.mark.api
def test_startup_sync_skipped_by_default(client: TestClient) -> None:
    assert client.get("/api/socle/startup").json()["status"] in ("skipped", "done")


@pytest.mark.api
def test_api_create_project_publishes_inventory(
    tracked_books: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    books, bare = tracked_books
    for var in ("GIT_AUTHOR", "GIT_COMMITTER"):
        monkeypatch.setenv(f"{var}_NAME", "Test")
        monkeypatch.setenv(f"{var}_EMAIL", "test@example.org")
    client = TestClient(create_app(WebSettings(books_root=books)))
    r = client.post(
        "/api/projects/create", json={"template_id": "mono-livre", "slug": "neuf", "params": {"name": "Neuf"}}
    )
    assert r.status_code == 201, r.text
    data = r.json()
    assert data["socle"]["success"] is True and "poussé" in data["socle"]["output"]
    assert "neuf\t" in _git(bare, "show", "main:projets.tsv")


@pytest.mark.unit
def test_update_realigns_clone_remotes_on_the_inventory(books: Path, origin_repo: tuple[Path, Path]) -> None:
    """Dépôts transférés (autre compte, organisation) : l'inventaire partagé fait foi pour « origin »."""
    bare, _ = origin_repo
    _append_inventory(books, f"nouveau/livre\t{bare}\tmain")
    socle.update(books)  # clone avec l'URL de l'inventaire
    gitops.set_remote_url(books / "nouveau" / "livre", "https://github.com/ancien/livre-nouveau.git")
    report = socle.update(books)
    assert report.remotes == [
        socle.ProjectOp("nouveau/livre", True, f"distant : https://github.com/ancien/livre-nouveau.git → {bare}")
    ]
    assert gitops.status(books / "nouveau" / "livre").remote_url == str(bare)
    assert f"nouveau/livre\t{bare}\tmain" in (books / socle.INVENTORY_FILE).read_text(encoding="utf-8")
    assert socle.update(books).remotes == []  # idempotent


# --- Publication du socle : rien d'autre que ce que bookai a écrit ----------------------


def _collection(root: Path, name: str, rel: str) -> None:
    """Dossier de collection marqué avec ``specs/consignes.md``."""
    d = root / rel
    (d / "specs").mkdir(parents=True)
    (d / ".bookai-serie").write_text(f"{name}\n", encoding="utf-8")
    (d / "specs" / "consignes.md").write_text(f"# {name}\n", encoding="utf-8")


@pytest.fixture
def busy_socle(tracked_books: tuple[Path, Path]) -> tuple[Path, Path]:
    """Socle suivi avec une collection publiée, puis du travail en cours d'une autre session."""
    books, bare = tracked_books
    _collection(books, "Langages", "langages")
    assert socle.publish_collection_specs(books, "consignes : langages") is not None
    # Autre session, non commitée : consignes modifiées et ligne ajoutée à la main au .gitignore.
    (books / "langages" / "specs" / "consignes.md").write_text("# Langages\nen cours\n", encoding="utf-8")
    gi = books / ".gitignore"
    gi.write_text(gi.read_text(encoding="utf-8") + "*.brouillon\n", encoding="utf-8")
    return books, bare


@pytest.mark.unit
def test_publish_specs_commits_only_the_given_folders_and_the_generated_block(
    busy_socle: tuple[Path, Path],
) -> None:
    books, _bare = busy_socle
    _collection(books, "Enseigner", "enseigner")
    r = socle.publish_collection_specs(books, "consignes : enseigner", folders=["enseigner"], push=False)
    assert r is not None and r.success, r
    committed = set(_git(books, "show", "--name-only", "--format=", "HEAD").splitlines())
    assert committed == {".gitignore", "enseigner/.bookai-serie", "enseigner/specs/consignes.md"}
    head_gitignore = _git(books, "show", "HEAD:.gitignore")
    assert "!/enseigner/specs/" in head_gitignore
    assert "*.brouillon" not in head_gitignore  # la modification de l'autre session reste locale
    # Le travail de l'autre session est intact et toujours non commité.
    assert "*.brouillon" in (books / ".gitignore").read_text(encoding="utf-8")
    assert "en cours" in (books / "langages" / "specs" / "consignes.md").read_text(encoding="utf-8")
    assert set(_git(books, "diff", "--name-only").splitlines()) == {".gitignore", "langages/specs/consignes.md"}
    assert _git(books, "diff", "--cached", "--name-only") == ""  # rien laissé dans l'index


@pytest.mark.unit
def test_publish_specs_without_push_keeps_the_commit_local(busy_socle: tuple[Path, Path]) -> None:
    books, bare = busy_socle
    before = _git(bare, "rev-parse", "main")
    _collection(books, "Enseigner", "enseigner")
    r = socle.publish_collection_specs(books, "consignes : enseigner", folders=["enseigner"], push=False)
    assert r is not None and r.success and "non poussé" in r.output
    assert _git(bare, "rev-parse", "main") == before


@pytest.mark.unit
def test_publish_never_pushes_commits_it_did_not_make(tracked_books: tuple[Path, Path]) -> None:
    books, bare = tracked_books
    (books / "_shared" / "note.md").write_text("commit d'une autre session\n", encoding="utf-8")
    _git(books, "add", "-A")
    _git(books, "commit", "-q", "-m", "autre session, pas encore poussé")
    before = _git(bare, "rev-parse", "main")
    r = socle.publish_inventory(books, "inventaire : test")
    assert r is not None and r.success and "non poussé" in r.output
    assert _git(bare, "rev-parse", "main") == before
    assert _git(books, "log", "--format=%s", "-1") == "inventaire : test"


@pytest.mark.unit
def test_publish_inventory_without_push(tracked_books: tuple[Path, Path]) -> None:
    books, bare = tracked_books
    before = _git(bare, "rev-parse", "main")
    r = socle.publish_inventory(books, "inventaire : local", push=False)
    assert r is not None and r.success and "non poussé" in r.output
    assert _git(bare, "rev-parse", "main") == before


@pytest.mark.unit
def test_series_new_no_remote_commits_only_its_collection_and_pushes_nothing(
    busy_socle: tuple[Path, Path],
) -> None:
    from bookai import series_bootstrap
    from bookai.commands import series_cmd

    books, bare = busy_socle
    before = _git(bare, "rev-parse", "main")
    created = series_bootstrap.create_series(
        books, "Savoirs", titles=["A", "B"], one_repo=True, parent="Enseigner", parent_dir="enseigner", git=False
    )
    series_cmd._publish(books, created, remote=False)
    assert _git(bare, "rev-parse", "main") == before
    touched = set(_git(books, "diff", "--name-only", f"{before}..HEAD").splitlines())
    assert "langages/specs/consignes.md" not in touched
    assert {"enseigner/specs/consignes.md", "enseigner/savoirs/specs/consignes.md"} <= touched
    assert "*.brouillon" not in _git(books, "show", "HEAD:.gitignore")
