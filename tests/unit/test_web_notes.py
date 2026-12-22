"""Notes de lecture d'un livre (plusieurs documents sous specs/)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai.web.server import create_app
from bookai.web.settings import WebSettings


@pytest.fixture
def client(tmp_path: Path) -> TestClient:
    (tmp_path / "demo").mkdir()
    (tmp_path / "demo" / "book.toml").write_text('[project]\nname = "Demo"\n', encoding="utf-8")
    return TestClient(create_app(WebSettings(books_root=tmp_path)))


URL = "/api/projects/demo/notes"


@pytest.mark.unit
def test_default_note_listed_and_template_before_first_write(client: TestClient, tmp_path: Path) -> None:
    listing = client.get(URL).json()
    assert [(n["name"], n["exists"]) for n in listing] == [("notes-lecture", False)]
    r = client.get(f"{URL}/notes-lecture").json()
    assert r["exists"] is False and r["path"] == "specs/notes-lecture.md"
    assert "# Notes de lecture — Demo" in r["content"]
    assert not (tmp_path / "demo" / "specs").exists()  # lecture sans effet de bord


@pytest.mark.unit
def test_write_default_creates_file(client: TestClient, tmp_path: Path) -> None:
    assert client.put(f"{URL}/notes-lecture", json={"content": "- [ ] x\n"}).status_code == 200
    assert (tmp_path / "demo" / "specs" / "notes-lecture.md").read_text(encoding="utf-8") == "- [ ] x\n"


@pytest.mark.unit
def test_several_notes_listed_sorted(client: TestClient, tmp_path: Path) -> None:
    for name in ("Pour l IA", "Idées", "corrections ch3"):
        client.put(f"{URL}/{name}", json={"content": name})
    names = [n["name"] for n in client.get(URL).json()]
    assert names == ["notes-lecture", "corrections ch3", "Idées", "Pour l IA"]
    assert (tmp_path / "demo" / "specs" / "notes" / "Idées.md").read_text(encoding="utf-8") == "Idées"


@pytest.mark.unit
@pytest.mark.parametrize("bad", ["a%2Fb", ".cache", "x" * 61, "Pour l'IA"])
def test_invalid_names_rejected(client: TestClient, bad: str) -> None:
    assert client.put(f"{URL}/{bad}", json={"content": "x"}).status_code in (400, 404)


@pytest.mark.unit
def test_delete_note_but_not_default(client: TestClient, tmp_path: Path) -> None:
    client.put(f"{URL}/Idées", json={"content": "x"})
    assert client.delete(f"{URL}/Idées").status_code == 200
    assert not (tmp_path / "demo" / "specs" / "notes" / "Idées.md").exists()
    assert client.delete(f"{URL}/Idées").status_code == 404
    assert client.delete(f"{URL}/notes-lecture").status_code == 400


@pytest.mark.unit
def test_unknown_project_404(client: TestClient) -> None:
    assert client.get("/api/projects/nope/notes").status_code == 404
    assert client.put("/api/projects/nope/notes/x", json={"content": "x"}).status_code == 404


@pytest.mark.unit
def test_stale_write_is_refused_and_keeps_both_versions(client: TestClient, tmp_path: Path) -> None:
    """Deux appareils ouvrent la même note : le second enregistrement n'écrase pas le premier."""
    url = f"{URL}/notes-lecture"
    base = client.get(url).json()["version"]
    assert base == ""  # pas encore de fichier
    first = client.put(url, json={"content": "Mac", "base_version": base})
    assert first.status_code == 200
    stale = client.put(url, json={"content": "iPad", "base_version": base})
    assert stale.status_code == 409
    detail = stale.json()["detail"]
    assert detail["content"] == "Mac" and detail["version"] == first.json()["version"]
    assert (tmp_path / "demo" / "specs" / "notes-lecture.md").read_text(encoding="utf-8") == "Mac"
    # Une fois la version du disque prise en compte, l'écriture passe.
    assert client.put(url, json={"content": "Mac + iPad", "base_version": detail["version"]}).status_code == 200


@pytest.mark.unit
def test_resending_the_same_content_is_not_a_conflict(client: TestClient) -> None:
    """Réponse perdue puis renvoi : le contenu est déjà sur le disque."""
    url = f"{URL}/notes-lecture"
    assert client.put(url, json={"content": "x", "base_version": ""}).status_code == 200
    assert client.put(url, json={"content": "x", "base_version": ""}).status_code == 200


@pytest.mark.unit
def test_note_deleted_elsewhere_is_a_conflict(client: TestClient) -> None:
    version = client.put(f"{URL}/Idées", json={"content": "x"}).json()["version"]
    client.delete(f"{URL}/Idées")
    r = client.put(f"{URL}/Idées", json={"content": "y", "base_version": version})
    assert r.status_code == 409 and r.json()["detail"]["version"] == ""
