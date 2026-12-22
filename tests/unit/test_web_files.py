"""Tests des routes /files/.../raw et /pdf."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from bookai.errors import ViewerError
from bookai.web.server import create_app
from bookai.web.settings import WebSettings


@pytest.fixture
def fake_root(tmp_path: Path) -> Path:
    p = tmp_path / "demo"
    p.mkdir()
    (p / "book.toml").write_text(
        '[project]\nname = "demo"\ntype = "single-book"\nlanguage = "fr"\n[latex]\nmain = "main.tex"\n',
        encoding="utf-8",
    )
    (p / "main.tex").write_text(
        "\\documentclass{article}\n\\begin{document}\nHello.\n\\end{document}\n",
        encoding="utf-8",
    )
    (p / "main.pdf").write_bytes(b"%PDF-1.4\n%fake\n")
    return tmp_path


def _client(root: Path) -> TestClient:
    return TestClient(create_app(WebSettings(books_root=root)))


def test_get_file_raw(fake_root: Path) -> None:
    r = _client(fake_root).get("/api/projects/demo/files/main.tex/raw")
    assert r.status_code == 200
    assert "Hello." in r.text
    assert r.headers["content-type"].startswith("text/plain")


def test_get_file_raw_traversal_refused(fake_root: Path) -> None:
    r = _client(fake_root).get("/api/projects/demo/files/..%2F..%2Fetc%2Fpasswd/raw")
    # Doit retourner 400 ou 404, pas le contenu du fichier
    assert r.status_code in (400, 404)


def test_get_pdf(fake_root: Path) -> None:
    r = _client(fake_root).get("/api/projects/demo/pdf?path=main.pdf")
    assert r.status_code == 200
    assert r.headers["content-type"] == "application/pdf"


def test_get_pdf_not_a_pdf(fake_root: Path) -> None:
    r = _client(fake_root).get("/api/projects/demo/pdf?path=main.tex")
    assert r.status_code == 400


def test_file_404(fake_root: Path) -> None:
    r = _client(fake_root).get("/api/projects/demo/files/missing.tex/raw")
    assert r.status_code == 404


def test_project_404_via_files(fake_root: Path) -> None:
    r = _client(fake_root).get("/api/projects/unknown/files/main.tex/raw")
    assert r.status_code == 404


def test_pdf_missing(fake_root: Path) -> None:
    r = _client(fake_root).get("/api/projects/demo/pdf?path=nope.pdf")
    assert r.status_code == 404


def test_put_file_raw_success(fake_root: Path) -> None:
    r = _client(fake_root).put(
        "/api/projects/demo/files/main.tex/raw",
        json={"content": "\\documentclass{article}\\begin{document}Modified.\\end{document}"},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["path"] == "main.tex"
    # Vérifie le fichier modifié sur disque
    content = (fake_root / "demo" / "main.tex").read_text(encoding="utf-8")
    assert "Modified." in content


def test_put_file_raw_wrong_extension_refused(fake_root: Path) -> None:
    # Crée un fichier .exe factice
    (fake_root / "demo" / "evil.exe").write_text("x", encoding="utf-8")
    r = _client(fake_root).put(
        "/api/projects/demo/files/evil.exe/raw",
        json={"content": "x"},
    )
    assert r.status_code == 400


def test_put_file_raw_traversal_refused(fake_root: Path) -> None:
    r = _client(fake_root).put(
        "/api/projects/demo/files/..%2Fevil.tex/raw",
        json={"content": "x"},
    )
    assert r.status_code in (400, 404)


def test_list_md_files(fake_root: Path) -> None:
    (fake_root / "demo" / "README.md").write_text("# Demo\n", encoding="utf-8")
    (fake_root / "demo" / "specs").mkdir()
    (fake_root / "demo" / "specs" / "objectif.md").write_text("# Objectif\n", encoding="utf-8")
    # build/ doit etre exclu
    (fake_root / "demo" / "build").mkdir()
    (fake_root / "demo" / "build" / "ignore-me.md").write_text("x", encoding="utf-8")

    r = _client(fake_root).get("/api/projects/demo/md-files")
    assert r.status_code == 200
    paths = [f["path"] for f in r.json()["files"]]
    assert "README.md" in paths
    assert "specs/objectif.md" in paths
    assert "build/ignore-me.md" not in paths


def test_list_md_files_404_on_missing_project(fake_root: Path) -> None:
    r = _client(fake_root).get("/api/projects/does-not-exist/md-files")
    assert r.status_code == 404


def test_binary_file_has_download_filename(fake_root: Path) -> None:
    """Sans filename, le navigateur enregistre « raw » (dernier segment de l'URL)."""
    epub_dir = fake_root / "demo" / "epub"
    epub_dir.mkdir()
    (epub_dir / "Caducé.epub").write_bytes(b"PK")
    r = _client(fake_root).get("/api/projects/demo/files/epub%2FCaduc%C3%A9.epub/raw")
    assert r.status_code == 200
    disposition = r.headers["content-disposition"]
    assert disposition.startswith("inline")
    assert "Caduc%C3%A9.epub" in disposition


def test_put_file_raw_symlink_refused(fake_root: Path) -> None:
    """I8 : un style en lien vers _shared ne s'écrit pas via le projet (le lien serait remplacé)."""
    shared = fake_root / "_shared"
    shared.mkdir()
    (shared / "livre-commun.sty").write_text("\\ProvidesPackage{livre-commun}\n", encoding="utf-8")
    link = fake_root / "demo" / "livre-commun.sty"
    link.symlink_to(Path("..") / "_shared" / "livre-commun.sty")
    r = _client(fake_root).put("/api/projects/demo/files/livre-commun.sty/raw", json={"content": "x"})
    assert r.status_code == 409
    assert "_shared" in r.json()["detail"]
    assert link.is_symlink()
    assert (shared / "livre-commun.sty").read_text(encoding="utf-8").startswith("\\ProvidesPackage")


def test_open_pdf_route_launches_viewer(fake_root: Path) -> None:
    with patch("bookai.web.routes.files.open_pdf") as mock_open:
        r = _client(fake_root).post("/api/projects/demo/open-pdf?path=main.pdf")
    assert r.status_code == 200
    assert r.json() == {"opened": "main.pdf"}
    assert mock_open.call_args[0][0] == (fake_root / "demo" / "main.pdf").resolve()


def test_open_pdf_route_refuses_non_pdf(fake_root: Path) -> None:
    with patch("bookai.web.routes.files.open_pdf") as mock_open:
        r = _client(fake_root).post("/api/projects/demo/open-pdf?path=main.tex")
    assert r.status_code == 400
    mock_open.assert_not_called()


def test_open_pdf_route_refuses_traversal(fake_root: Path) -> None:
    with patch("bookai.web.routes.files.open_pdf") as mock_open:
        r = _client(fake_root).post("/api/projects/demo/open-pdf?path=../../etc/x.pdf")
    assert r.status_code in (400, 404)
    mock_open.assert_not_called()


def test_open_pdf_route_viewer_error(fake_root: Path) -> None:
    with patch("bookai.web.routes.files.open_pdf", side_effect=ViewerError("xdg-open non disponible")):
        r = _client(fake_root).post("/api/projects/demo/open-pdf?path=main.pdf")
    assert r.status_code == 500
    assert "xdg-open" in r.json()["detail"]


def test_save_download_copies_to_downloads(fake_root: Path, tmp_path: Path) -> None:
    downloads = tmp_path / "Downloads"
    with patch("bookai.web.routes.files.downloads_dir", return_value=downloads):
        r = _client(fake_root).post("/api/projects/demo/save-download?path=main.pdf")
    assert r.status_code == 200
    assert r.json() == {"saved": str(downloads / "main.pdf"), "name": "main.pdf"}
    assert (downloads / "main.pdf").read_bytes() == b"%PDF-1.4\n%fake\n"


def test_save_download_never_overwrites(fake_root: Path, tmp_path: Path) -> None:
    downloads = tmp_path / "Downloads"
    downloads.mkdir()
    (downloads / "main.pdf").write_text("ancien")
    (downloads / "main (1).pdf").write_text("ancien")
    with patch("bookai.web.routes.files.downloads_dir", return_value=downloads):
        r = _client(fake_root).post("/api/projects/demo/save-download?path=main.pdf")
    assert r.json()["name"] == "main (2).pdf"
    assert (downloads / "main.pdf").read_text() == "ancien"


def test_save_download_refuses_traversal(fake_root: Path, tmp_path: Path) -> None:
    with patch("bookai.web.routes.files.downloads_dir", return_value=tmp_path / "Downloads"):
        r = _client(fake_root).post("/api/projects/demo/save-download?path=../../etc/passwd")
    assert r.status_code in (400, 404)
    assert not (tmp_path / "Downloads").exists()


def test_open_folder_route_project_and_volume(fake_root: Path) -> None:
    (fake_root / "demo" / "tome-1").mkdir()
    with patch("bookai.web.routes.files.open_folder") as mock_open:
        client = _client(fake_root)
        assert client.post("/api/projects/demo/open-folder").status_code == 200
        assert client.post("/api/projects/demo/open-folder?path=tome-1").status_code == 200
    root = (fake_root / "demo").resolve()
    assert [c.args[0] for c in mock_open.call_args_list] == [root, root / "tome-1"]


@pytest.mark.parametrize(("path", "status"), [("..", 400), ("absent", 404), ("main.tex", 404)])
def test_open_folder_route_refuses(fake_root: Path, path: str, status: int) -> None:
    with patch("bookai.web.routes.files.open_folder") as mock_open:
        r = _client(fake_root).post("/api/projects/demo/open-folder", params={"path": path})
    assert r.status_code == status
    mock_open.assert_not_called()
