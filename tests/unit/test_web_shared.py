"""Tests routes /api/shared."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai.web.server import create_app
from bookai.web.settings import WebSettings


@pytest.fixture
def shared_root(tmp_path: Path) -> Path:
    """tmp_path joue le role de books_root, contient _shared/."""
    shared = tmp_path / "_shared"
    shared.mkdir()
    (shared / "livre-commun.sty").write_text("\\ProvidesPackage{livre-commun}\n", encoding="utf-8")
    (shared / "references.bib").write_text("@article{test, title={Test}}\n", encoding="utf-8")
    (shared / "modele_session.md").write_text("# Modele de session\n", encoding="utf-8")
    # Sous-dossier
    (shared / "snippets").mkdir()
    (shared / "snippets" / "preambule.tex").write_text("\\usepackage{microtype}\n", encoding="utf-8")
    # Fichier non textuel (doit etre ignore)
    (shared / "image.png").write_bytes(b"\x89PNG fake")
    return tmp_path


def _client(books_root: Path) -> TestClient:
    return TestClient(create_app(WebSettings(books_root=books_root)))


def test_list_shared_files(shared_root: Path) -> None:
    r = _client(shared_root).get("/api/shared/files")
    assert r.status_code == 200
    paths = [f["path"] for f in r.json()["files"]]
    assert "livre-commun.sty" in paths
    assert "references.bib" in paths
    assert "modele_session.md" in paths
    assert "snippets/preambule.tex" in paths
    assert "image.png" not in paths


def test_list_shared_files_empty_when_no_shared(tmp_path: Path) -> None:
    r = _client(tmp_path).get("/api/shared/files")
    assert r.status_code == 200
    assert r.json()["files"] == []


def test_get_shared_file_raw(shared_root: Path) -> None:
    r = _client(shared_root).get("/api/shared/files/livre-commun.sty/raw")
    assert r.status_code == 200
    assert "ProvidesPackage" in r.text


def test_get_shared_file_404(shared_root: Path) -> None:
    r = _client(shared_root).get("/api/shared/files/nope.sty/raw")
    assert r.status_code == 404


def test_put_shared_file(shared_root: Path) -> None:
    new_content = "\\ProvidesPackage{livre-commun}\n% modifie\n"
    r = _client(shared_root).put(
        "/api/shared/files/livre-commun.sty/raw",
        json={"content": new_content},
    )
    assert r.status_code == 200
    assert "modifie" in (shared_root / "_shared" / "livre-commun.sty").read_text()


def test_put_shared_file_wrong_extension(shared_root: Path) -> None:
    # On essaye de modifier image.png (extension non texte)
    r = _client(shared_root).put(
        "/api/shared/files/image.png/raw",
        json={"content": "x"},
    )
    assert r.status_code == 400


def test_create_shared_file(shared_root: Path) -> None:
    r = _client(shared_root).post(
        "/api/shared/files",
        json={"path": "nouveau.sty", "content": "% nouveau"},
    )
    assert r.status_code == 201
    assert (shared_root / "_shared" / "nouveau.sty").is_file()


def test_create_shared_file_conflict(shared_root: Path) -> None:
    r = _client(shared_root).post(
        "/api/shared/files",
        json={"path": "livre-commun.sty", "content": "x"},
    )
    assert r.status_code == 409


def test_delete_shared_file(shared_root: Path) -> None:
    r = _client(shared_root).delete("/api/shared/files/modele_session.md")
    assert r.status_code == 200
    assert not (shared_root / "_shared" / "modele_session.md").exists()


def test_path_traversal_refused(shared_root: Path) -> None:
    r = _client(shared_root).get("/api/shared/files/..%2F..%2Fetc%2Fpasswd/raw")
    assert r.status_code in (400, 404)
