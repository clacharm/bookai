"""Compilation de bibliothèque : tomes, dépendances, exclusions et erreurs."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from bookai.cli import app
from bookai.compile_runner import CompileResult
from bookai.errors import LatexCompileError

pytestmark = pytest.mark.unit


def _project(root: Path, relative: str, *, collection: bool = False, documents: bool = False) -> Path:
    project = root / relative
    project.mkdir(parents=True)
    toml = '[project]\nname = "Projet"\n'
    if collection:
        toml += '[structure]\nmode = "multi-volume"\nvolumes = ["tome-1", "tome-2"]\n'
    toml += '[latex]\nmain = "tome-1/livre.tex"\n' if collection else '[latex]\nmain = "livre.tex"\n'
    toml += 'timeout = 42\ntexinputs = ["."]\nprebuild = ["support.tex"]\n'
    if documents:
        toml += '[documents]\ninclude = ["**/*.tex"]\n'
    (project / "book.toml").write_text(toml, encoding="utf-8")
    (project / "support.tex").write_text("support", encoding="utf-8")
    for directory, title in (("tome-1", "Premier"), ("tome-2", "Second")) if collection else (("", "Seul"),):
        volume = project / directory
        volume.mkdir(exist_ok=True)
        (volume / "livre.tex").write_text(f"\\title{{{title}}}", encoding="utf-8")
        (volume / "livre.pdf").write_bytes(b"%PDF standard")
        (volume / "__ereader_livre.pdf").write_bytes(b"%PDF liseuse")
    return project


@pytest.fixture
def books(tmp_path: Path) -> Path:
    _project(tmp_path, "collection", collection=True)
    _project(tmp_path, "Pedagogie/BUT/GEII/solo")
    _project(tmp_path, "documents", documents=True)
    _project(tmp_path, "_ressources/archive")
    _project(tmp_path, ".cache/brouillon")
    return tmp_path


def _run(root: Path, *options: str):
    return CliRunner().invoke(app, ["compile-all", "--root", str(root), *options])


def test_dry_run_lists_all_tomes_without_latex_or_writes(books: Path) -> None:
    before = sorted(str(p.relative_to(books)) for p in books.rglob("*"))
    with (
        patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=False),
        patch("bookai.commands.compile_all_cmd.run_prebuild") as prebuild,
        patch("bookai.commands.compile_all_cmd.run_latexmk_variant") as compile_pdf,
    ):
        result = _run(books, "--dry-run", "--variant", "both")
    assert result.exit_code == 0, result.output
    assert "6 compilation(s)" in result.output
    assert "Premier" in result.output and "Second" in result.output and "Seul" in result.output
    assert "archive" not in result.output and "brouillon" not in result.output
    assert "1 recueil(s)" in result.output
    prebuild.assert_not_called()
    compile_pdf.assert_not_called()
    assert sorted(str(p.relative_to(books)) for p in books.rglob("*")) == before


def test_compiles_both_formats_with_titled_pdfs_and_one_prebuild_per_project(books: Path) -> None:
    ok = CompileResult(True, 0.1, 0, "")
    with (
        patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_all_cmd.run_prebuild", return_value=None) as prebuild,
        patch("bookai.compile_runner.run_latexmk", return_value=ok) as latexmk,
    ):
        result = _run(books, "--variant", "both", "--force")
    assert result.exit_code == 0, result.output
    assert "6/6 PDF compilés" in result.output
    assert prebuild.call_count == 2
    assert latexmk.call_count == 6
    for call in prebuild.call_args_list:
        assert call.args[1] == ["support.tex"]
        assert "-g" in call.args[2]
        assert call.args[3] == 42
        assert "TEXINPUTS" in call.args[4]
    for directory, title in (
        ("collection/tome-1", "Premier – Tome 1"),
        ("collection/tome-2", "Second – Tome 2"),
        ("Pedagogie/BUT/GEII/solo", "Seul"),
    ):
        volume = books / directory
        assert (volume / f"{title}.pdf").read_bytes() == b"%PDF standard"
        assert (volume / f"{title} (liseuse).pdf").read_bytes() == b"%PDF liseuse"
        assert (volume / "livre.pdf").is_file()


@pytest.mark.parametrize("failure", [CompileResult(False, 0.1, 12, "Erreur précise"), LatexCompileError("timeout")])
def test_failure_does_not_stop_remaining_books_and_returns_nonzero(books: Path, failure: object) -> None:
    ok = CompileResult(True, 0.1, 0, "")
    with (
        patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_all_cmd.run_prebuild", return_value=None),
        patch("bookai.commands.compile_all_cmd.run_latexmk_variant", side_effect=[failure, ok, ok]) as compile_pdf,
    ):
        result = _run(books)
    assert result.exit_code == 2, result.output
    assert compile_pdf.call_count == 3
    assert "2/3 PDF compilés" in result.output
    assert "1 échec(s)" in result.output


def test_prebuild_failure_skips_project_but_continues_other_projects(books: Path) -> None:
    ok = CompileResult(True, 0.1, 0, "")
    with (
        patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=True),
        patch(
            "bookai.commands.compile_all_cmd.run_prebuild",
            side_effect=[None, CompileResult(False, 0.1, 12, "support KO")],
        ),
        patch("bookai.commands.compile_all_cmd.run_latexmk_variant", return_value=ok) as compile_pdf,
    ):
        result = _run(books)
    assert result.exit_code == 2, result.output
    assert compile_pdf.call_count == 1
    assert "support KO" in result.output
    assert "1/3 PDF compilés" in result.output


def test_missing_tome_is_reported_and_existing_tome_compiles(books: Path) -> None:
    (books / "collection/tome-2/livre.tex").unlink()
    ok = CompileResult(True, 0.1, 0, "")
    with (
        patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_all_cmd.run_prebuild", return_value=None),
        patch("bookai.commands.compile_all_cmd.run_latexmk_variant", return_value=ok) as compile_pdf,
    ):
        result = _run(books)
    assert result.exit_code == 2, result.output
    assert compile_pdf.call_count == 2
    assert "introuvable" in result.output


def test_invalid_config_does_not_hide_other_projects(books: Path) -> None:
    invalid = books / "invalid"
    invalid.mkdir()
    (invalid / "book.toml").write_text("invalide[", encoding="utf-8")
    result = _run(books, "--dry-run")
    assert result.exit_code == 2, result.output
    assert "invalid" in result.output
    assert "3 compilation(s)" in result.output


def test_missing_root_and_missing_latex_fail_cleanly(tmp_path: Path) -> None:
    result = _run(tmp_path / "absent", "--dry-run")
    assert result.exit_code == 1 and "Racine introuvable" in result.output
    with patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=False):
        result = _run(tmp_path)
    assert result.exit_code == 1 and "latexmk" in result.output


def test_unknown_variant_is_rejected(books: Path) -> None:
    result = _run(books, "--variant", "inconnu")
    assert result.exit_code == 2


def test_assembled_book_and_tomes_with_distinct_main_names(tmp_path: Path) -> None:
    project = _project(tmp_path, "vhdlia", collection=True)
    config = project / "book.toml"
    config.write_text(config.read_text().replace('main = "tome-1/livre.tex"', 'main = "livre.tex"'))
    (project / "livre.tex").write_text("\\title{Livre complet}", encoding="utf-8")
    (project / "tome-1/livre.tex").rename(project / "tome-1/fondamentaux.tex")
    (project / "tome-1/fondamentaux.tex").write_text(
        "\\documentclass{report}\n\\VHDLIAMakeTitle{Fondamentaux IA}{Mise à niveau}", encoding="utf-8"
    )
    (project / "tome-2/livre.tex").rename(project / "tome-2/main.tex")
    result = _run(tmp_path, "--dry-run")
    assert result.exit_code == 0, result.output
    assert "3 compilation(s)" in result.output
    assert "Livre complet" in result.output
    assert "Fondamentaux IA" in result.output
    assert "Second" in result.output


def test_ambiguous_tome_is_reported_without_guessing(tmp_path: Path) -> None:
    project = _project(tmp_path, "ambiguous", collection=True)
    (project / "tome-1/livre.tex").unlink()
    for name in ("cours", "exercices"):
        (project / f"tome-1/{name}.tex").write_text("\\documentclass{article}", encoding="utf-8")
    result = _run(tmp_path, "--dry-run")
    assert result.exit_code == 2, result.output
    assert "1 compilation(s)" in result.output
    assert "tome-1/livre.tex introuvable" in result.output


def _epub_result(project_dir: Path, main: Path, *, tome: str | None = None, title: str | None = None, **_: object):
    from bookai.epub import EpubResult

    path = project_dir / "epub" / f"{title or main.stem}.epub"
    path.parent.mkdir(exist_ok=True)
    path.write_bytes(b"PK epub")
    return EpubResult(True, 0.1, 0, "", path, {}, None)


def test_output_dir_collects_titled_pdfs(books: Path, tmp_path: Path) -> None:
    out = tmp_path / "sortie"
    ok = CompileResult(True, 0.1, 0, "")
    with (
        patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_all_cmd.run_prebuild", return_value=None),
        patch("bookai.compile_runner.run_latexmk", return_value=ok),
    ):
        result = _run(books, "--variant", "both", "--sortie", str(out))
    assert result.exit_code == 0, result.output
    assert sorted(p.name for p in out.iterdir()) == [
        "Premier – Tome 1 (liseuse).pdf",
        "Premier – Tome 1.pdf",
        "Second – Tome 2 (liseuse).pdf",
        "Second – Tome 2.pdf",
        "Seul (liseuse).pdf",
        "Seul.pdf",
    ]
    assert (out / "Premier – Tome 1.pdf").read_bytes() == b"%PDF standard"
    assert "6 fichier(s) copié(s)" in result.output


def test_epub_exported_for_each_book_and_copied_to_output(books: Path, tmp_path: Path) -> None:
    out = tmp_path / "sortie"
    ok = CompileResult(True, 0.1, 0, "")
    with (
        patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_all_cmd.run_prebuild", return_value=None),
        patch("bookai.commands.compile_all_cmd.run_latexmk_variant", return_value=ok),
        patch("bookai.commands.compile_all_cmd.epub.tex4ebook_available", return_value=True),
        patch("bookai.commands.compile_all_cmd.epub.export_epub", side_effect=_epub_result) as export,
    ):
        result = _run(books, "--epub", "--sortie", str(out))
    assert result.exit_code == 0, result.output
    assert export.call_count == 3
    tomes = sorted(str(c.kwargs.get("tome")) for c in export.call_args_list)
    assert tomes == ["None", "tome-1", "tome-2"]
    assert {"Premier – Tome 1.epub", "Second – Tome 2.epub", "Seul.epub"} <= {p.name for p in out.iterdir()}
    assert "3/3 EPUB" in result.output


def test_epub_requires_tex4ebook(books: Path) -> None:
    with (
        patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_all_cmd.epub.tex4ebook_available", return_value=False),
    ):
        result = _run(books, "--epub")
    assert result.exit_code == 1
    assert "tex4ebook" in result.output


def test_dry_run_lists_epubs(books: Path) -> None:
    with patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=False):
        result = _run(books, "--dry-run", "--epub")
    assert result.exit_code == 0, result.output
    assert "3 EPUB" in result.output


def test_epub_skips_pdf_assemblies(books: Path) -> None:
    """Un fascicule qui assemble des PDF (\\includepdf) n'a pas de texte à convertir en EPUB."""
    (books / "Pedagogie/BUT/GEII/solo/livre.tex").write_text(
        "\\documentclass{article}\\begin{document}\\includepdf[pages=-]{cours.pdf}\\end{document}", encoding="utf-8"
    )
    ok = CompileResult(True, 0.1, 0, "")
    with (
        patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_all_cmd.run_prebuild", return_value=None),
        patch("bookai.commands.compile_all_cmd.run_latexmk_variant", return_value=ok),
        patch("bookai.commands.compile_all_cmd.epub.tex4ebook_available", return_value=True),
        patch("bookai.commands.compile_all_cmd.epub.export_epub", side_effect=_epub_result) as export,
    ):
        result = _run(books, "--epub")
    assert result.exit_code == 0, result.output
    assert export.call_count == 2
    assert "2/2 EPUB" in result.output
    assert "1 assemblage(s) de PDF sans EPUB" in result.output


def test_pdf_assembly_detection(tmp_path: Path) -> None:
    from bookai.commands.compile_all_cmd import _is_pdf_assembly

    main = tmp_path / "f.tex"
    main.write_text("\\partie{Cours}{x}\n\\includepdf[pages=-]{cours.pdf}\n", encoding="utf-8")
    assert _is_pdf_assembly(main)
    main.write_text("\\chapter{Un}\n\\includepdf{annexe.pdf}\n\\input{chapitres/ch2}\n", encoding="utf-8")
    assert not _is_pdf_assembly(main)  # un vrai livre avec une annexe en PDF
    main.write_text("% \\includepdf{x.pdf}\n\\section{A}\n", encoding="utf-8")
    assert not _is_pdf_assembly(main)
    main.write_text(
        "\\section*{Introduction}\ntexte\n\\includepdf{cours.pdf}\n\\includepdf{td.pdf}\n", encoding="utf-8"
    )
    assert _is_pdf_assembly(main)  # courte introduction puis PDF assemblés
    main.write_text("\\section{Résumé}\n\\includepdf{annexe.pdf}\n", encoding="utf-8")
    assert not _is_pdf_assembly(main)  # article avec une seule annexe en PDF


def test_epub_uses_epub_main_instead_of_skipping_assembly(books: Path) -> None:
    solo = books / "Pedagogie/BUT/GEII/solo"
    (solo / "livre.tex").write_text(
        "\\documentclass{article}\\begin{document}\\includepdf[pages=-]{cours.pdf}\\end{document}", encoding="utf-8"
    )
    (solo / "livre_texte.tex").write_text("\\documentclass{article}\\begin{document}x\\end{document}", encoding="utf-8")
    toml = (solo / "book.toml").read_text(encoding="utf-8")
    (solo / "book.toml").write_text(
        toml.replace("[latex]\n", '[latex]\nepub_main = "livre_texte.tex"\n', 1), encoding="utf-8"
    )
    ok = CompileResult(True, 0.1, 0, "")
    with (
        patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_all_cmd.run_prebuild", return_value=None),
        patch("bookai.commands.compile_all_cmd.run_latexmk_variant", return_value=ok),
        patch("bookai.commands.compile_all_cmd.epub.tex4ebook_available", return_value=True),
        patch("bookai.commands.compile_all_cmd.epub.export_epub", side_effect=_epub_result) as export,
    ):
        result = _run(books, "--epub")
    assert result.exit_code == 0, result.output
    sources = {call.args[1].name for call in export.call_args_list}
    assert "livre_texte.tex" in sources
    assert "3/3 EPUB" in result.output


def test_documents_project_with_tomes_compiles_its_tomes_only(tmp_path: Path) -> None:
    """Un recueil qui déclare des tomes : ses tomes sont compilés sous leur titre, pas ses autres documents."""
    project = _project(tmp_path, "apc", collection=True, documents=True)
    (project / "tome-1" / "kit.tex").write_text("\\documentclass{article}", encoding="utf-8")
    with patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=False):
        result = _run(tmp_path, "--dry-run")
    assert result.exit_code == 0, result.output
    assert "2 compilation(s)" in result.output and "0 recueil(s)" in result.output
    assert "Premier" in result.output and "Second" in result.output and "kit" not in result.output
