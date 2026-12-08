"""Version étudiant du volume relié d'un fascicule : « … (version étudiant) » (specification_series.md § 8)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from bookai import library, series
from bookai.config import load_book_toml

MAIN = "\\documentclass{article}\n\\coursnom{Filtrage}\n\\begin{document}\\end{document}\n"


def _fascicule(root: Path, extra: str = "") -> Path:
    root.mkdir(parents=True)
    (root / "book.toml").write_text(
        '[book]\ntitle = "Filtrage"\n\n[latex]\nmain = "complet.tex"\n\n'
        '[library]\ncollection = "Filtrage des signaux"\nvolume = 1\n'
        'student_pdf = "complet-etudiant.pdf"\nstudent_task = "complet-etu"\n\n'
        f'[tasks]\ncomplet-etu = "true"\n{extra}',
        encoding="utf-8",
    )
    (root / "complet.tex").write_text(MAIN, encoding="utf-8")
    return root


@pytest.mark.unit
def test_student_version_is_declared_and_titled(tmp_path: Path) -> None:
    root = _fascicule(tmp_path / "f")
    cfg = load_book_toml(root / "book.toml")
    student = series.student_version(root, cfg, root / "complet.tex")
    assert student is not None
    assert student.pdf == root / "complet-etudiant.pdf"
    assert student.task == "complet-etu"
    assert student.title == "Filtrage – Filtrage des signaux – Tome 1 (version étudiant)"
    # une traduction ou un autre document n'a pas de version étudiant
    assert series.student_version(root, cfg, root / "autre.tex") is None


@pytest.mark.unit
def test_student_version_of_a_volume_is_relative_to_its_folder(tmp_path: Path) -> None:
    root = tmp_path / "t"
    (root / "tome-1").mkdir(parents=True)
    (root / "book.toml").write_text(
        '[project]\nname = "Transmission numérique"\n\n[structure]\nmode = "multi-volume"\n'
        'volumes = [{ dir = "tome-1", volume = 1, student_pdf = "etudiant/livre-etudiant.pdf" }]\n',
        encoding="utf-8",
    )
    (root / "tome-1" / "livre.tex").write_text(
        "\\documentclass{book}\n\\title{Les fondamentaux}\n\\begin{document}\\end{document}", encoding="utf-8"
    )
    cfg = load_book_toml(root / "book.toml")
    student = series.student_version(root, cfg, root / "tome-1" / "livre.tex")
    assert student is not None
    assert student.pdf == root / "tome-1" / "etudiant" / "livre-etudiant.pdf"
    assert student.title == "Les fondamentaux – Transmission numérique – Tome 1 (version étudiant)"


@pytest.mark.unit
def test_library_shows_the_student_pdf_and_never_as_the_main_pdf(tmp_path: Path) -> None:
    root = _fascicule(tmp_path / "f")
    teacher = root / "Filtrage – Filtrage des signaux – Tome 1.pdf"
    teacher.write_bytes(b"%PDF")
    student = root / "Filtrage – Filtrage des signaux – Tome 1 (version étudiant).pdf"
    student.write_bytes(b"%PDF")
    (root / "complet-etudiant.pdf").write_bytes(b"%PDF")
    later = teacher.stat().st_mtime + 10
    os.utime(student, (later, later))
    os.utime(root / "complet-etudiant.pdf", (later, later))
    book = library.describe(root)
    assert book.deliverables.pdf == teacher.name
    assert book.student_pdf == student.name


@pytest.mark.unit
def test_compile_all_publishes_the_student_version(tmp_path: Path) -> None:
    from unittest.mock import patch

    from typer.testing import CliRunner

    from bookai.cli import app
    from bookai.compile_runner import CompileResult

    root = _fascicule(tmp_path / "f")
    out = tmp_path / "sortie"

    def fake_variant(main: Path, *a: object, output_stem: str | None = None, **k: object) -> CompileResult:
        (main.parent / f"{output_stem}.pdf").write_bytes(b"%PDF prof")
        return CompileResult(True, 0.1, 0, "", pdf_name=f"{output_stem}.pdf")

    def fake_task(project_dir: Path, cfg: object, name: str, **k: object) -> object:
        from bookai.documents import TaskResult

        (project_dir / "complet-etudiant.pdf").write_bytes(b"%PDF etu")
        return TaskResult(True, 0.1, 0, "")

    with (
        patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_all_cmd.run_latexmk_variant", side_effect=fake_variant),
        patch("bookai.documents.run_task", side_effect=fake_task),
    ):
        result = CliRunner().invoke(app, ["compile-all", "--root", str(tmp_path), "--sortie", str(out)])
    assert result.exit_code == 0, result.output
    name = "Filtrage – Filtrage des signaux – Tome 1 (version étudiant).pdf"
    assert (root / name).read_bytes() == b"%PDF etu"
    assert (out / name).read_bytes() == b"%PDF etu"


@pytest.mark.api
def test_library_api_gives_the_student_pdf(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from bookai.web.server import create_app
    from bookai.web.settings import WebSettings

    root = _fascicule(tmp_path / "f")
    (root / "complet-etudiant.pdf").write_bytes(b"%PDF")
    cards = TestClient(create_app(WebSettings(books_root=tmp_path))).get("/api/library").json()
    assert cards[0]["student_pdf"] == "complet-etudiant.pdf"
