"""Verrou de compilation par projet et conservation de la sortie complète de latexmk."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai import compile_lock
from bookai.compile_runner import _exec_latexmk
from bookai.web.server import create_app
from bookai.web.settings import WebSettings


@pytest.mark.unit
def test_compile_slot_refuses_second_entry_then_releases(tmp_path: Path) -> None:
    with compile_lock.compile_slot(tmp_path):
        assert compile_lock.is_busy(tmp_path)
        with pytest.raises(compile_lock.CompileBusy, match="déjà en cours"), compile_lock.compile_slot(tmp_path):
            pass
        # un autre projet n'est pas bloqué
        other = tmp_path / "autre"
        other.mkdir()
        with compile_lock.compile_slot(other):
            pass
    assert not compile_lock.is_busy(tmp_path)
    with compile_lock.compile_slot(tmp_path):
        pass


@pytest.mark.api
def test_api_compile_returns_409_while_project_is_compiling(
    project_root: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Une seconde demande pendant une compilation reçoit un 409 explicite, sans lancer latexmk."""
    books_root = project_root.parent
    (books_root / "x.toml").touch()  # le scanner ignore les fichiers
    client = TestClient(create_app(WebSettings(books_root=books_root)))
    slug = project_root.name
    assert client.get(f"/api/projects/{slug}").status_code == 200, "le projet factice doit être scanné"

    called = []
    monkeypatch.setattr("bookai.web.routes.compile.latexmk_available", lambda: True)
    monkeypatch.setattr("bookai.web.routes.compile.run_latexmk_variant", lambda *a, **k: called.append(1))
    with compile_lock.compile_slot(project_root):
        for payload in ({"variant": "standard"}, {"variant": "ereader"}):
            r = client.post(f"/api/projects/{slug}/compile", json=payload)
            assert r.status_code == 409, r.text
            assert "déjà en cours" in r.json()["detail"]
        r = client.post(f"/api/projects/{slug}/compile-chapter", json={"chapter": "sources/main.tex"})
        assert r.status_code == 409
    assert called == []


@pytest.mark.unit
def test_exec_latexmk_keeps_full_output_in_build_dir(tmp_path: Path) -> None:
    """Le .log de pdflatex est réécrit à chaque passe : la sortie latexmk complète est conservée."""
    script = "for i in $(seq 1 40); do echo ligne $i; done; echo 'Erreur fatale' >&2; exit 12"
    result = _exec_latexmk(["sh", "-c", script, "livre.tex"], tmp_path, 10, None)
    assert result.success is False and result.return_code == 12
    saved = tmp_path / "build" / "latexmk-livre.log"
    assert saved.is_file()
    content = saved.read_text(encoding="utf-8")
    assert "ligne 1\n" in content and "ligne 40" in content and "Erreur fatale" in content
    assert "ligne 1\n" not in result.log_tail  # le résumé reste court (30 lignes)
    assert "build/latexmk-livre.log" in result.log_tail


@pytest.mark.unit
def test_exec_latexmk_success_does_not_pollute_tail(tmp_path: Path) -> None:
    result = _exec_latexmk(["sh", "-c", "echo ok", "livre.tex"], tmp_path, 10, None)
    assert result.success is True
    assert (tmp_path / "build" / "latexmk-livre.log").read_text(encoding="utf-8").startswith("ok")
    assert "[bookai]" not in result.log_tail
