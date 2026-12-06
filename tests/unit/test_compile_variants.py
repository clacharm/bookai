"""Tests L1 (v0.13) : compilation variante liseuse (ereader)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from bookai.compile_runner import (
    CompileResult,
    build_ereader_wrapper,
    run_latexmk_variant,
)

pytestmark = pytest.mark.unit


def test_build_ereader_wrapper_content(tmp_path: Path) -> None:
    main = tmp_path / "livre.tex"
    main.write_text(r"\documentclass{book}", encoding="utf-8")
    wrapper = build_ereader_wrapper(main)
    content = wrapper.read_text(encoding="utf-8")
    assert wrapper.name == "__ereader_livre.tex"
    # L'option doit etre passee AVANT l'inclusion du main.
    assert content.index("\\PassOptionsToPackage{ereader}{livre-commun}") < content.index("\\input{livre}")


def test_run_variant_standard_passthrough(tmp_path: Path) -> None:
    main = tmp_path / "livre.tex"
    main.write_text("x", encoding="utf-8")
    (tmp_path / "livre.pdf").write_bytes(b"%PDF")  # pdf_name si le PDF existe
    ok = CompileResult(success=True, duration_seconds=1.0, return_code=0, log_tail="")
    with patch("bookai.compile_runner.run_latexmk", return_value=ok) as run:
        result = run_latexmk_variant(main, "latexmk -pdf", variant="standard")
    assert run.call_args.args[0] == main  # compile le main directement
    assert result.pdf_name == "livre.pdf"


def test_run_variant_pdf_exposed_even_on_failure(tmp_path: Path) -> None:
    """nonstopmode produit souvent un PDF malgre un exit code non nul."""
    main = tmp_path / "livre.tex"
    main.write_text("x", encoding="utf-8")
    (tmp_path / "__ereader_livre.pdf").write_bytes(b"%PDF")
    ko = CompileResult(success=False, duration_seconds=1.0, return_code=12, log_tail="refs")
    with patch("bookai.compile_runner.run_latexmk", return_value=ko):
        result = run_latexmk_variant(main, "latexmk", variant="ereader")
    assert result.success is False
    assert result.pdf_name == "livre-ereader.pdf"  # PDF quand meme expose


def test_run_variant_ereader_compiles_wrapper_and_renames_pdf(tmp_path: Path) -> None:
    main = tmp_path / "livre.tex"
    main.write_text("x", encoding="utf-8")
    # le "PDF" produit par le wrapper
    (tmp_path / "__ereader_livre.pdf").write_bytes(b"%PDF")
    ok = CompileResult(success=True, duration_seconds=1.0, return_code=0, log_tail="")
    with patch("bookai.compile_runner.run_latexmk", return_value=ok) as run:
        result = run_latexmk_variant(main, "latexmk -pdf", variant="ereader")
    # latexmk a recu le wrapper, pas le main
    assert run.call_args.args[0].name == "__ereader_livre.tex"
    # le PDF est copie sous un nom lisible
    assert result.pdf_name == "livre-ereader.pdf"
    assert (tmp_path / "livre-ereader.pdf").read_bytes() == b"%PDF"


def test_run_variant_unknown_raises(tmp_path: Path) -> None:
    from bookai.errors import LatexCompileError

    main = tmp_path / "livre.tex"
    main.write_text("x", encoding="utf-8")
    with pytest.raises(LatexCompileError, match="inconnue"):
        run_latexmk_variant(main, "latexmk", variant="sepia")


def test_chapter_wrapper_ereader_prefix_and_separate_hash(tmp_path: Path) -> None:
    """Le wrapper chapitre liseuse contient l'option et un hash distinct."""
    from bookai.chapter_compile import compile_chapter

    main = tmp_path / "main.tex"
    main.write_text("\\documentclass{book}\n\\begin{document}corps\\end{document}", encoding="utf-8")
    chap = tmp_path / "ch1.tex"
    chap.write_text("Texte.", encoding="utf-8")

    ok = CompileResult(success=True, duration_seconds=1.0, return_code=0, log_tail="")
    with patch("bookai.chapter_compile.run_latexmk", return_value=ok):
        std = compile_chapter(main, Path("ch1.tex"), "latexmk", variant="standard")
        ere = compile_chapter(main, Path("ch1.tex"), "latexmk", variant="ereader")

    assert std.wrapper_path != ere.wrapper_path  # aux files separes
    assert "PassOptionsToPackage{ereader}" not in std.wrapper_path.read_text(encoding="utf-8")
    ere_content = ere.wrapper_path.read_text(encoding="utf-8")
    # l'option precede le preambule (donc le documentclass)
    assert ere_content.index("PassOptionsToPackage{ereader}") < ere_content.index("documentclass")


def test_title_to_filename() -> None:
    from bookai.compile_runner import title_to_filename

    assert title_to_filename("Caducé") == "Caducé"
    assert title_to_filename("Vers l'AGI : et/au-delà ?") == "Vers l'AGI et au-delà"


def test_run_variant_standard_titled_pdf(tmp_path: Path) -> None:
    main = tmp_path / "livre.tex"
    main.write_text("x", encoding="utf-8")
    (tmp_path / "livre.pdf").write_bytes(b"%PDF")
    ok = CompileResult(success=True, duration_seconds=1.0, return_code=0, log_tail="")
    with patch("bookai.compile_runner.run_latexmk", return_value=ok):
        result = run_latexmk_variant(main, "latexmk -pdf", variant="standard", output_stem="Caducé")
    assert result.pdf_name == "Caducé.pdf"
    assert (tmp_path / "Caducé.pdf").read_bytes() == b"%PDF"
    assert (tmp_path / "livre.pdf").is_file()  # reste pour latexmk


def test_run_variant_ereader_titled_pdf(tmp_path: Path) -> None:
    main = tmp_path / "livre.tex"
    main.write_text("x", encoding="utf-8")
    (tmp_path / "__ereader_livre.pdf").write_bytes(b"%PDF")
    ok = CompileResult(success=True, duration_seconds=1.0, return_code=0, log_tail="")
    with patch("bookai.compile_runner.run_latexmk", return_value=ok):
        result = run_latexmk_variant(main, "latexmk", variant="ereader", output_stem="Caducé")
    assert result.pdf_name == "Caducé (liseuse).pdf"


@pytest.mark.parametrize("alias", ["same", "case", "hardlink", "symlink"])
def test_publish_pdf_same_file_keeps_content_without_warning(tmp_path: Path, caplog, alias: str) -> None:
    from bookai.compile_runner import publish_pdf_copy

    source = tmp_path / "integra.pdf"
    source.write_bytes(b"%PDF nouvelle version")
    target = source if alias == "same" else tmp_path / ("INTEGRA.pdf" if alias == "case" else "alias.pdf")
    if alias == "symlink":
        target.symlink_to(source)
    elif target != source and not target.exists():
        target.hardlink_to(source)
    assert publish_pdf_copy(source, target) == target.name
    assert source.read_bytes() == target.read_bytes() == b"%PDF nouvelle version"
    assert not caplog.records


def test_publish_pdf_overwrites_old_pdf_and_synctex(tmp_path: Path) -> None:
    from bookai.compile_runner import publish_pdf_copy

    source = tmp_path / "livre.pdf"
    source.write_bytes(b"%PDF nouvelle version")
    target = tmp_path / "Titre.pdf"
    target.write_bytes(b"%PDF ancienne version")
    source.with_suffix(".synctex.gz").write_bytes(b"nouveau SyncTeX")
    target.with_suffix(".synctex.gz").write_bytes(b"ancien SyncTeX")
    assert publish_pdf_copy(source, target) == "Titre.pdf"
    assert target.read_bytes() == source.read_bytes() == b"%PDF nouvelle version"
    assert target.with_suffix(".synctex.gz").read_bytes() == b"nouveau SyncTeX"


def test_run_prebuild_stops_at_first_failure(tmp_path: Path) -> None:
    from bookai.compile_runner import run_prebuild

    (tmp_path / "a.tex").write_text("x", encoding="utf-8")
    (tmp_path / "b.tex").write_text("x", encoding="utf-8")
    ok = CompileResult(success=True, duration_seconds=1.0, return_code=0, log_tail="")
    ko = CompileResult(success=False, duration_seconds=1.0, return_code=12, log_tail="boom")
    with patch("bookai.compile_runner.run_latexmk", side_effect=[ok, ko]) as run:
        failed = run_prebuild(tmp_path, ["a.tex", "b.tex"], "latexmk")
    assert run.call_count == 2
    assert failed is not None and "prebuild b.tex" in failed.log_tail


def test_run_prebuild_rejects_missing_or_outside(tmp_path: Path) -> None:
    from bookai.compile_runner import run_prebuild

    assert run_prebuild(tmp_path, ["absent.tex"], "latexmk") is not None
    assert run_prebuild(tmp_path, ["../x.tex"], "latexmk") is not None
    assert run_prebuild(tmp_path, [], "latexmk") is None


def _proc(returncode: int, stderr: str = "") -> object:
    import subprocess

    return subprocess.CompletedProcess(args=[], returncode=returncode, stdout="", stderr=stderr)


def test_run_latexmk_forces_rerun_after_stale_error(tmp_path: Path) -> None:
    """latexmk fige l'échec précédent (« Nothing to do ») : relance unique avec -g."""
    from bookai.compile_runner import run_latexmk

    main = tmp_path / "livre.tex"
    main.write_text("x", encoding="utf-8")
    stale = _proc(
        12, "Latexmk: Nothing to do for 'livre.tex'.\n  pdflatex: gave an error in previous invocation of latexmk."
    )
    with (
        patch("bookai.compile_runner.latexmk_available", return_value=True),
        patch("bookai.compile_runner.subprocess.run", side_effect=[stale, _proc(0)]) as run,
    ):
        result = run_latexmk(main, "latexmk -pdf")
    assert result.success is True
    assert run.call_args_list[1].args[0] == ["latexmk", "-pdf", "-synctex=1", "-g", "livre.tex"]


def test_run_latexmk_real_error_not_retried(tmp_path: Path) -> None:
    from bookai.compile_runner import run_latexmk

    main = tmp_path / "livre.tex"
    main.write_text("x", encoding="utf-8")
    with (
        patch("bookai.compile_runner.latexmk_available", return_value=True),
        patch("bookai.compile_runner.subprocess.run", return_value=_proc(12, "! Undefined control sequence.")) as run,
    ):
        result = run_latexmk(main, "latexmk -pdf")
    assert result.success is False
    assert run.call_count == 1
