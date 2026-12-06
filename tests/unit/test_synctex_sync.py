"""Synchronisation PDF ⇄ source par l'outil synctex (recherche directe et inverse)."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai import reading
from bookai.web.server import create_app
from bookai.web.settings import WebSettings

VIEW_OUT = """This is SyncTeX command line utility, version 1.5
SyncTeX result begin
Output:/p/livre.pdf
Page:151
x:64.688843
y:26.741135
h:65.196930
v:30.327721
W:464.881714
H:11.955168
before:
offset:-1
middle:
after:
Output:/p/livre.pdf
Page:151
x:65.0
y:40.0
h:65.0
v:40.0
W:10.0
H:10.0
SyncTeX result end
"""


def edit_out(project: Path) -> str:
    return f"""SyncTeX result begin
Output:{project}/livre.pdf
Input:{project}/./chap/ch1.tex
Line:54
Column:-1
Offset:0
Context:
SyncTeX result end
"""


def test_parse_view_takes_first_box() -> None:
    box = reading.parse_synctex_view(VIEW_OUT)
    assert box == {"page": 151, "x": 65.19693, "y": 30.327721 - 11.955168, "w": 464.881714, "h": 11.955168}
    assert reading.parse_synctex_view("SyncTeX result begin\nSyncTeX result end\n") is None


def test_parse_edit_keeps_only_project_tex_files(tmp_path: Path) -> None:
    (tmp_path / "chap").mkdir()
    (tmp_path / "chap/ch1.tex").write_text("x")
    assert reading.parse_synctex_edit(tmp_path, edit_out(tmp_path)) == {"path": "chap/ch1.tex", "line": 54}
    outside = edit_out(tmp_path).replace(f"{tmp_path}/./chap/ch1.tex", "/etc/secret.tex")
    assert reading.parse_synctex_edit(tmp_path, outside) is None


@pytest.fixture
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, Path, list[list[str]]]:
    project = tmp_path / "demo"
    (project / "chap").mkdir(parents=True)
    (project / "book.toml").write_text('[project]\nname = "Demo"\n')
    (project / "chap/ch1.tex").write_text("Texte\n")
    (project / "livre.pdf").write_bytes(b"pdf")
    calls: list[list[str]] = []

    def run(args: list[str], cwd: Path) -> str:
        calls.append(args)
        return VIEW_OUT if args[0] == "view" else edit_out(project)

    monkeypatch.setattr(reading, "_synctex_run", run)
    return TestClient(create_app(WebSettings(books_root=tmp_path))), project, calls


def test_api_view_and_edit(client: tuple[TestClient, Path, list[list[str]]]) -> None:
    c, project, calls = client
    url = "/api/projects/demo/reading/synctex"
    view = c.get(url + "/view", params={"pdf": "livre.pdf", "path": "chap/ch1.tex", "line": 54})
    assert view.status_code == 200 and view.json()["found"] and view.json()["page"] == 151
    assert calls[0] == [
        "view",
        "-i",
        f"54:1:{(project / 'chap/ch1.tex').resolve()}",
        "-o",
        str((project / "livre.pdf").resolve()),
    ]
    edit = c.get(url + "/edit", params={"pdf": "livre.pdf", "page": 151, "x": 65.2, "y": 30.3})
    assert edit.json() == {"found": True, "path": "chap/ch1.tex", "line": 54}
    assert calls[1][:2] == ["edit", "-o"] and calls[1][2].startswith("151:65.2:30.3:")
    assert c.get(url + "/view", params={"pdf": "../x.pdf", "path": "chap/ch1.tex", "line": 1}).status_code == 400
    assert c.get(url + "/view", params={"pdf": "livre.pdf", "path": "../../etc/x.tex", "line": 1}).status_code == 400


@pytest.mark.skipif(shutil.which("synctex") is None, reason="synctex absent")
def test_synctex_run_reports_missing_file(tmp_path: Path) -> None:
    out = reading._synctex_run(["edit", "-o", f"1:10:10:{tmp_path / 'absent.pdf'}"], tmp_path)
    assert reading.parse_synctex_edit(tmp_path, out) is None
