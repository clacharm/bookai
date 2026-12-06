"""Versions du document principal ([[latex.versions]] du book.toml) : étudiant et enseignant."""

from __future__ import annotations

from pathlib import Path

import pytest

from bookai import compile_runner
from bookai.compile_runner import CompileResult, build_version_wrapper, run_latexmk_variant
from bookai.config import LatexConfig, VariantConfig

ENSEIGNANT = VariantConfig(
    name="enseignant", label="Enseignant", preamble="\\PassOptionsToPackage{corrections}{livre-fascicule}"
)


def test_wrapper_passe_le_preambule_puis_le_main(tmp_path: Path) -> None:
    main = tmp_path / "main.tex"
    main.write_text("\\documentclass{article}")
    w = build_version_wrapper(main, "enseignant", ENSEIGNANT.preamble)
    assert w.name == "__enseignant_main.tex"
    texte = w.read_text(encoding="utf-8")
    assert "\\PassOptionsToPackage{corrections}{livre-fascicule}" in texte
    assert texte.rstrip().endswith("\\input{main}")


def test_version_compilee_et_publiee_sous_son_label(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    main = tmp_path / "main.tex"
    main.write_text("x")
    vus: list[Path] = []

    def faux_latexmk(fichier: Path, command: str, timeout: int = 300, env=None) -> CompileResult:
        vus.append(fichier)
        fichier.with_suffix(".pdf").write_bytes(b"pdf")
        return CompileResult(True, 0.1, 0, "", pdf_name=None)

    monkeypatch.setattr(compile_runner, "run_latexmk", faux_latexmk)
    r = run_latexmk_variant(
        main, "latexmk", variant="enseignant", output_stem="Ethernet industriel", versions=[ENSEIGNANT]
    )
    assert vus == [tmp_path / "__enseignant_main.tex"]
    assert r.success and r.pdf_name == "Ethernet industriel (Enseignant).pdf"
    assert (tmp_path / "Ethernet industriel (Enseignant).pdf").read_bytes() == b"pdf"


def test_version_inconnue_refusee(tmp_path: Path) -> None:
    main = tmp_path / "main.tex"
    main.write_text("x")
    with pytest.raises(Exception, match="inconnue"):
        run_latexmk_variant(main, "latexmk", variant="enseignant", versions=[])


def test_noms_reserves_ou_en_double_refuses() -> None:
    with pytest.raises(ValueError):
        LatexConfig(versions=[VariantConfig(name="ereader")])
    with pytest.raises(ValueError):
        LatexConfig(versions=[ENSEIGNANT, ENSEIGNANT])
    assert LatexConfig().versions == []
