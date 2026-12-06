"""Tests endpoints projets."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai.web.server import create_app
from bookai.web.settings import WebSettings


@pytest.fixture
def fake_books_root(tmp_path: Path) -> Path:
    """Crée 2 projets factices : un single-book, un collection."""
    # Projet single-book
    p1 = tmp_path / "demo1"
    p1.mkdir()
    (p1 / "book.toml").write_text(
        """[project]
name = "demo1"
type = "single-book"
language = "fr"

[latex]
main = "main.tex"
""",
        encoding="utf-8",
    )
    (p1 / "main.tex").write_text(
        r"\documentclass{article}\begin{document}x\end{document}",
        encoding="utf-8",
    )

    # Projet collection
    p2 = tmp_path / "demo2"
    (p2 / "tome-1").mkdir(parents=True)
    (p2 / "book.toml").write_text(
        """[project]
name = "demo2"
type = "collection"
language = "fr"

[structure]
mode = "multi-volume"
volumes = ["tome-1"]

[latex]
main = "tome-1/livre.tex"
""",
        encoding="utf-8",
    )
    (p2 / "tome-1" / "livre.tex").write_text(
        r"\documentclass{article}\begin{document}y\end{document}",
        encoding="utf-8",
    )

    # Dossier caché à skip
    (tmp_path / "_shared").mkdir()
    (tmp_path / ".hidden").mkdir()

    return tmp_path


def _client(fake_books_root: Path) -> TestClient:
    app = create_app(WebSettings(books_root=fake_books_root))
    return TestClient(app)


def test_list_projects(fake_books_root: Path) -> None:
    client = _client(fake_books_root)
    r = client.get("/api/projects")
    assert r.status_code == 200
    body = r.json()
    slugs = {p["slug"] for p in body}
    assert slugs == {"demo1", "demo2"}  # _shared et .hidden skipped


def test_project_detail_existing(fake_books_root: Path) -> None:
    client = _client(fake_books_root)
    r = client.get("/api/projects/demo2")
    assert r.status_code == 200
    body = r.json()
    assert body["name"] == "demo2"
    assert body["mode"] == "multi-volume"
    assert len(body["volumes"]) == 1
    assert body["volumes"][0]["name"] == "tome-1"


def test_project_detail_404(fake_books_root: Path) -> None:
    client = _client(fake_books_root)
    r = client.get("/api/projects/does-not-exist")
    assert r.status_code == 404


def test_cors_header_present(fake_books_root: Path) -> None:
    client = _client(fake_books_root)
    r = client.options(
        "/api/projects",
        headers={
            "Origin": "http://localhost:5175",
            "Access-Control-Request-Method": "GET",
        },
    )
    # CORS preflight OK
    assert r.status_code in (200, 204)


def test_list_empty_root(tmp_path: Path) -> None:
    """Si le root n'a rien, on retourne une liste vide (pas une erreur)."""
    app = create_app(WebSettings(books_root=tmp_path))
    client = TestClient(app)
    r = client.get("/api/projects")
    assert r.status_code == 200
    assert r.json() == []


def test_list_missing_root() -> None:
    """Si le root n'existe pas, liste vide (pas une 500)."""
    app = create_app(WebSettings(books_root=Path("/nonexistent_root_xyz_123")))
    client = TestClient(app)
    r = client.get("/api/projects")
    assert r.status_code == 200
    assert r.json() == []


# --- DELETE /api/projects/{slug}/decisions -----------------------------------


def test_reset_decisions_404_on_missing_project(fake_books_root: Path) -> None:
    """DELETE sur un projet inexistant renvoie 404."""
    client = _client(fake_books_root)
    r = client.delete("/api/projects/does-not-exist/decisions")
    assert r.status_code == 404


def test_reset_decisions_noop_when_no_file(fake_books_root: Path) -> None:
    """DELETE sans .latex-correct/decisions.json renvoie status no-op."""
    client = _client(fake_books_root)
    r = client.delete("/api/projects/demo1/decisions")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "no-op"


def test_reset_decisions_removes_file(fake_books_root: Path) -> None:
    """DELETE supprime physiquement le fichier decisions.json."""
    decisions_dir = fake_books_root / "demo1" / ".latex-correct"
    decisions_dir.mkdir(parents=True, exist_ok=True)
    decisions_file = decisions_dir / "decisions.json"
    payload = '{"rejected": []}'
    decisions_file.write_text(payload, encoding="utf-8")

    client = _client(fake_books_root)
    r = client.delete("/api/projects/demo1/decisions")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["bytes_removed"] == len(payload.encode("utf-8"))
    assert not decisions_file.exists()


# --- GET/PUT /api/projects/{slug}/decisions (v0.5.3) -------------------------


def test_get_decisions_404_on_missing_project(fake_books_root: Path) -> None:
    """GET sur un projet inexistant renvoie 404."""
    client = _client(fake_books_root)
    r = client.get("/api/projects/does-not-exist/decisions")
    assert r.status_code == 404


def test_get_decisions_empty_when_no_file(fake_books_root: Path) -> None:
    """GET sans .latex-correct/decisions.json renvoie ignored=[] / accepted_terms=[]."""
    client = _client(fake_books_root)
    r = client.get("/api/projects/demo1/decisions")
    assert r.status_code == 200
    body = r.json()
    assert body == {"ignored": [], "accepted_terms": []}


def test_get_decisions_returns_content(fake_books_root: Path) -> None:
    """GET retourne le contenu du fichier decisions.json existant."""
    import json as _json

    decisions_dir = fake_books_root / "demo1" / ".latex-correct"
    decisions_dir.mkdir(parents=True, exist_ok=True)
    entries = {
        "ignored": [
            {
                "text_hash": "sha256:abc",
                "original": "fautif",
                "suggestion": "correct",
                "provider": "languagetool",
                "decided_at": "2026-05-22T10:00:00+00:00",
            }
        ],
        "accepted_terms": ["bookai", "latex-correct"],
    }
    (decisions_dir / "decisions.json").write_text(
        _json.dumps(entries, ensure_ascii=False),
        encoding="utf-8",
    )

    client = _client(fake_books_root)
    r = client.get("/api/projects/demo1/decisions")
    assert r.status_code == 200
    body = r.json()
    assert body["accepted_terms"] == ["bookai", "latex-correct"]
    assert len(body["ignored"]) == 1
    assert body["ignored"][0]["original"] == "fautif"
    assert body["ignored"][0]["suggestion"] == "correct"


def test_put_decisions_roundtrip(fake_books_root: Path) -> None:
    """PUT remplace le contenu et GET retourne le meme payload."""
    payload = {
        "ignored": [
            {
                "text_hash": "sha256:xyz",
                "original": "wrong",
                "suggestion": "right",
                "provider": "macos",
                "decided_at": "2026-05-22T11:00:00+00:00",
            }
        ],
        "accepted_terms": ["mot1", "mot2"],
    }
    client = _client(fake_books_root)
    r = client.put("/api/projects/demo1/decisions", json=payload)
    assert r.status_code == 200
    body = r.json()
    assert body == {"ignored_count": 1, "accepted_terms_count": 2}

    decisions_file = fake_books_root / "demo1" / ".latex-correct" / "decisions.json"
    assert decisions_file.is_file()
    import json as _json

    on_disk = _json.loads(decisions_file.read_text(encoding="utf-8"))
    assert on_disk["accepted_terms"] == ["mot1", "mot2"]
    assert on_disk["ignored"][0]["original"] == "wrong"

    r2 = client.get("/api/projects/demo1/decisions")
    assert r2.status_code == 200
    body2 = r2.json()
    assert body2["accepted_terms"] == ["mot1", "mot2"]
    assert body2["ignored"][0]["suggestion"] == "right"


# --- POST /api/projects/{slug}/snapshot (I1) ---------------------------------


def test_snapshot_creates_commit(fake_books_root: Path) -> None:
    import subprocess

    from bookai.git import git_init

    project = fake_books_root / "demo1"
    git_init(project)
    for args in (["config", "user.email", "t@t.io"], ["config", "user.name", "t"]):
        subprocess.run(["git", *args], cwd=project, check=True, capture_output=True)

    client = _client(fake_books_root)
    r = client.post("/api/projects/demo1/snapshot")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert body["commit"]
    assert body["message"].startswith("wip ")

    # Deuxieme appel : arbre propre -> clean
    r2 = client.post("/api/projects/demo1/snapshot")
    assert r2.json()["status"] == "clean"


def test_snapshot_404(fake_books_root: Path) -> None:
    client = _client(fake_books_root)
    r = client.post("/api/projects/nope/snapshot")
    assert r.status_code == 404
