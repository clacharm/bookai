"""La GUI compilée est servie par le backend (app desktop, `bookai serve` sans Vite)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai.web import server
from bookai.web.server import create_app, gui_dist
from bookai.web.settings import WebSettings


@pytest.fixture
def dist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True)
    (d / "index.html").write_text("<!doctype html><title>bookai</title><div id=root></div>", encoding="utf-8")
    (d / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    (d / "vite.svg").write_text("<svg/>", encoding="utf-8")
    monkeypatch.setenv("BOOKAI_GUI_DIST", str(d))
    return d


def test_gui_dist_env(dist: Path) -> None:
    assert gui_dist() == dist


def test_gui_dist_absent(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("BOOKAI_GUI_DIST", str(tmp_path / "nope"))
    monkeypatch.setattr(server, "__file__", str(tmp_path / "a" / "b" / "server.py"))
    assert gui_dist() is None


def test_spa_routes_and_api(dist: Path, tmp_path: Path) -> None:
    client = TestClient(create_app(WebSettings(books_root=tmp_path)))
    assert client.get("/api/health").json()["status"] == "ok"
    r = client.get("/")
    assert r.status_code == 200 and "id=root" in r.text
    # Route de l'application monopage : index.html, pas 404
    r = client.get("/projects/capteur_iot/edit?file=livre.tex")
    assert r.status_code == 200 and "id=root" in r.text
    assert client.get("/assets/app.js").text == "console.log(1)"
    assert client.get("/vite.svg").text == "<svg/>"
    # Pas d'évasion hors du dossier
    assert "id=root" in client.get("/../pyproject.toml").text
    # Les routes API inconnues restent des 404 JSON, une mauvaise méthode un 405
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.headers["content-type"].startswith("application/json")
    assert client.put("/api/health").status_code == 405
    assert client.get("/api/projects/nope").status_code == 404
    # Un POST sur une URL de page n'est pas servi par index.html
    assert client.post("/projects/x").status_code in (404, 405)
