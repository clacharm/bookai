"""Tests des projets « recueil de documents » (supports de cours multi-versions)."""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai import documents
from bookai.config import load_book_toml
from bookai.web.server import create_app
from bookai.web.settings import WebSettings

STY = r"""\NeedsTeXFormat{LaTeX2e}
\ProvidesPackage{cours}
\newif\ifcorrige
\DeclareOption{corrige}{\corrigetrue}
\ProcessOptions\relax
\newcommand{\version}{\ifcorrige PROF\else ETUDIANT\fi}
"""

BOOK_TOML = r"""[book]
title = "Supports de test"

[latex]
main = "Transverse/fiche.tex"
texinputs = ["."]

[documents]
include = ["UE*/**/*.tex", "Transverse/*.tex"]
exclude = ["**/brouillon*.tex"]
variants_apply = ["*_CM*", "*_TD*"]

[[documents.variants]]
name = "etudiant"
label = "Étudiant"
suffix = "_etudiant"

[[documents.variants]]
name = "prof"
label = "Enseignant"
suffix = "_prof"
preamble = '\PassOptionsToPackage{corrige}{cours}'

[tasks]
liste = "ls UE1"
echec = "false"
"""


def _doc(body: str = "Texte") -> str:
    return "\\documentclass{article}\n\\usepackage{cours}\n\\begin{document}\n" + body + "\n\\end{document}\n"


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "Pedagogie" / "LP" / "MVE" / "supports"
    (root / "UE1" / "M1.1").mkdir(parents=True)
    (root / "Transverse").mkdir()
    (root / "cours.sty").write_text(STY, encoding="utf-8")
    (root / "book.toml").write_text(BOOK_TOML, encoding="utf-8")
    (root / "UE1" / "M1.1" / "M1.1_CM1.tex").write_text(_doc(r"Version \version."), encoding="utf-8")
    (root / "UE1" / "M1.1" / "M1.1_fiche.tex").write_text(_doc(), encoding="utf-8")
    (root / "UE1" / "M1.1" / "brouillon.tex").write_text(_doc(), encoding="utf-8")
    (root / "UE1" / "M1.1" / "partie.tex").write_text("Fragment inclus, sans documentclass.", encoding="utf-8")
    (root / "Transverse" / "fiche.tex").write_text(_doc(), encoding="utf-8")
    return root


# --- configuration -------------------------------------------------------------


@pytest.mark.unit
def test_config_reads_documents_variants_tasks_and_texinputs(project: Path) -> None:
    cfg = load_book_toml(project / "book.toml")
    assert cfg.latex.texinputs == ["."]
    assert cfg.documents is not None
    assert [v.name for v in cfg.documents.variants] == ["etudiant", "prof"]
    assert cfg.documents.variants[1].preamble == r"\PassOptionsToPackage{corrige}{cours}"
    assert cfg.tasks == {"liste": "ls UE1", "echec": "false"}


@pytest.mark.unit
def test_config_without_documents_section_is_unchanged(tmp_path: Path) -> None:
    (tmp_path / "book.toml").write_text('[project]\nname = "x"\n', encoding="utf-8")
    cfg = load_book_toml(tmp_path / "book.toml")
    assert cfg.documents is None
    assert cfg.tasks == {}
    assert cfg.latex.texinputs == []


@pytest.mark.unit
def test_config_rejects_unsafe_variant_name(tmp_path: Path) -> None:
    from bookai.errors import ConfigError

    (tmp_path / "book.toml").write_text(
        '[project]\nname = "x"\n[documents]\n[[documents.variants]]\nname = "../evil"\n', encoding="utf-8"
    )
    with pytest.raises(ConfigError):
        load_book_toml(tmp_path / "book.toml")


# --- découverte ------------------------------------------------------------------


@pytest.mark.unit
def test_discover_lists_standalone_documents_with_variants(project: Path) -> None:
    cfg = load_book_toml(project / "book.toml")
    docs = {d.path: d for d in documents.discover_documents(project, cfg)}
    # fragment sans \documentclass et brouillon exclu : absents
    assert set(docs) == {"UE1/M1.1/M1.1_CM1.tex", "UE1/M1.1/M1.1_fiche.tex", "Transverse/fiche.tex"}
    cm = docs["UE1/M1.1/M1.1_CM1.tex"]
    assert cm.group == "UE1/M1.1"
    assert [(v.name, v.pdf_path) for v in cm.outputs] == [
        ("etudiant", "UE1/M1.1/M1.1_CM1_etudiant.pdf"),
        ("prof", "UE1/M1.1/M1.1_CM1_prof.pdf"),
    ]
    # document hors variants_apply : une seule sortie, sans version
    fiche = docs["UE1/M1.1/M1.1_fiche.tex"]
    assert [(v.name, v.pdf_path) for v in fiche.outputs] == [(None, "UE1/M1.1/M1.1_fiche.pdf")]


@pytest.mark.unit
def test_discover_reports_pdf_freshness(project: Path) -> None:
    cfg = load_book_toml(project / "book.toml")
    tex = project / "UE1" / "M1.1" / "M1.1_fiche.tex"
    pdf = tex.with_suffix(".pdf")
    pdf.write_bytes(b"%PDF")
    os.utime(tex, (1_000, 1_000))
    os.utime(pdf, (2_000, 2_000))
    out = next(d for d in documents.discover_documents(project, cfg) if d.path.endswith("M1.1_fiche.tex")).outputs[0]
    assert out.exists and out.up_to_date
    os.utime(tex, (3_000, 3_000))
    out = next(d for d in documents.discover_documents(project, cfg) if d.path.endswith("M1.1_fiche.tex")).outputs[0]
    assert out.exists and not out.up_to_date


@pytest.mark.unit
def test_texinputs_env_is_recursive_and_keeps_defaults(project: Path) -> None:
    env = documents.texinputs_env(project, ["."], base={"PATH": "/bin"})
    assert env["TEXINPUTS"] == f".:{project.resolve()}//:"
    assert env["PATH"] == "/bin"
    assert documents.texinputs_env(project, [], base={"PATH": "/bin"}) == {"PATH": "/bin"}


# --- compilation -------------------------------------------------------------------


@pytest.mark.unit
@pytest.mark.security
def test_compile_document_refuses_paths_outside_the_document_list(project: Path) -> None:
    cfg = load_book_toml(project / "book.toml")
    for bad in ("../../etc/passwd", "UE1/M1.1/brouillon.tex", "UE1/M1.1/partie.tex"):
        with pytest.raises(documents.DocumentError):
            documents.compile_document(project, cfg, bad, None)
    with pytest.raises(documents.DocumentError):
        documents.compile_document(project, cfg, "UE1/M1.1/M1.1_CM1.tex", "inconnue")


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(shutil.which("latexmk") is None, reason="latexmk absent")
def test_compile_document_builds_both_variants_with_root_style(project: Path) -> None:
    cfg = load_book_toml(project / "book.toml")
    for variant, expected in (("etudiant", "ETUDIANT"), ("prof", "PROF")):
        result = documents.compile_document(project, cfg, "UE1/M1.1/M1.1_CM1.tex", variant, timeout=120)
        assert result.success, result.log_tail
        pdf = project / "UE1" / "M1.1" / f"M1.1_CM1_{variant}.pdf"
        assert pdf.is_file()
        text = documents.pdf_text(pdf)
        if text is not None:  # pdftotext disponible
            assert f"Version {expected}" in text
    # le style à la racine a été trouvé via TEXINPUTS, sans copie dans le dossier du document
    assert not (project / "UE1" / "M1.1" / "cours.sty").exists()


# --- tâches ---------------------------------------------------------------------


@pytest.mark.unit
def test_run_task_executes_declared_command_at_project_root(project: Path) -> None:
    cfg = load_book_toml(project / "book.toml")
    ok = documents.run_task(project, cfg, "liste")
    assert ok.success and "M1.1" in ok.log_tail
    ko = documents.run_task(project, cfg, "echec")
    assert not ko.success
    with pytest.raises(documents.DocumentError):
        documents.run_task(project, cfg, "rm -rf /")


# --- API --------------------------------------------------------------------------


def _client(root: Path) -> TestClient:
    return TestClient(create_app(WebSettings(books_root=root)))


@pytest.mark.api
def test_api_lists_documents_variants_and_tasks(project: Path) -> None:
    books_root = project.parents[3]
    slug = "Pedagogie~LP~MVE~supports"
    r = _client(books_root).get(f"/api/projects/{slug}/documents")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["enabled"] is True
    assert [v["name"] for v in body["variants"]] == ["etudiant", "prof"]
    assert body["tasks"] == ["echec", "liste"]
    paths = [d["path"] for d in body["documents"]]
    assert "UE1/M1.1/M1.1_CM1.tex" in paths


@pytest.mark.api
def test_api_documents_disabled_for_regular_book(tmp_path: Path) -> None:
    d = tmp_path / "livre"
    d.mkdir()
    (d / "book.toml").write_text('[project]\nname = "livre"\n', encoding="utf-8")
    body = _client(tmp_path).get("/api/projects/livre/documents").json()
    assert body == {"enabled": False, "variants": [], "documents": [], "tasks": []}


@pytest.mark.api
def test_api_compile_document_and_run_task(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    books_root = project.parents[3]
    slug = "Pedagogie~LP~MVE~supports"
    seen = {}

    def fake_compile(project_dir: Path, cfg: object, relpath: str, variant: str | None, **kw: object):
        seen["args"] = (relpath, variant)
        pdf = project_dir / "UE1" / "M1.1" / "M1.1_CM1_prof.pdf"
        pdf.write_bytes(b"%PDF")
        from bookai.compile_runner import CompileResult

        return CompileResult(True, 1.0, 0, "ok", pdf_name="M1.1_CM1_prof.pdf")

    monkeypatch.setattr(documents, "compile_document", fake_compile)
    client = _client(books_root)
    r = client.post(
        f"/api/projects/{slug}/documents/compile", json={"path": "UE1/M1.1/M1.1_CM1.tex", "variant": "prof"}
    )
    assert r.status_code == 200, r.text
    assert r.json()["pdf_path"] == "UE1/M1.1/M1.1_CM1_prof.pdf"
    assert seen["args"] == ("UE1/M1.1/M1.1_CM1.tex", "prof")

    t = client.post(f"/api/projects/{slug}/tasks/liste")
    assert t.status_code == 200 and t.json()["success"] is True
    assert client.post(f"/api/projects/{slug}/tasks/inconnue").status_code == 404


@pytest.mark.api
def test_main_compile_route_uses_project_texinputs(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Le bouton PDF (main du projet) doit lui aussi voir le style à la racine."""
    from bookai.compile_runner import CompileResult
    from bookai.web.routes import compile as compile_route

    seen = {}

    def fake_variant(main: Path, command: str, variant: str = "standard", timeout: int = 300, env=None, **_kw):
        seen["env"] = env
        return CompileResult(True, 0.1, 0, "", pdf_name=None)

    monkeypatch.setattr(compile_route, "run_latexmk_variant", fake_variant)
    monkeypatch.setattr(compile_route, "latexmk_available", lambda: True)
    books_root = project.parents[3]
    r = _client(books_root).post("/api/projects/Pedagogie~LP~MVE~supports/compile", json={"variant": "standard"})
    assert r.status_code == 200, r.text
    assert seen["env"]["TEXINPUTS"] == f".:{project.resolve()}//:"


@pytest.mark.unit
def test_epub_env_includes_texinputs(project: Path) -> None:
    from bookai.env import TEX_EXTRA_MEM, tex_memory_env

    env = tex_memory_env(documents.texinputs_env(project, ["."], base={"PATH": "/bin"}))
    assert env["TEXINPUTS"] == f".:{project.resolve()}//:"
    assert env["extra_mem_bot"] == TEX_EXTRA_MEM


@pytest.mark.api
def test_project_detail_flags_documents_projects(project: Path, tmp_path: Path) -> None:
    books_root = project.parents[3]
    detail = _client(books_root).get("/api/projects/Pedagogie~LP~MVE~supports").json()
    assert detail["documents_enabled"] is True


@pytest.mark.integration
@pytest.mark.skipif(shutil.which("kpsewhich") is None, reason="kpsewhich absent")
def test_texinputs_prefers_current_dir_over_homonyms_in_other_volumes(tmp_path: Path) -> None:
    """Deux tomes ont chacun leur livre.tex. Hors latexmk (tex4ebook pour l'EPUB), TeX cherche
    via TEXINPUTS : depuis tome-2, la recherche récursive à la racine trouvait tome-1/livre.tex."""
    for tome in ("tome-1", "tome-2"):
        (tmp_path / tome).mkdir()
        (tmp_path / tome / "livre.tex").write_text("\\relax\n", encoding="utf-8")
    env = documents.texinputs_env(tmp_path, ["."])
    for tome in ("tome-1", "tome-2"):
        found = subprocess.run(  # noqa: S603,S607
            ["kpsewhich", "livre.tex"], cwd=tmp_path / tome, env=env, capture_output=True, text=True, check=True
        ).stdout.strip()
        assert (tmp_path / tome / found).resolve() == (tmp_path / tome / "livre.tex").resolve()
