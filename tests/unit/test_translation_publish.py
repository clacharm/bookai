"""Traduction publiée : titre traduit, série traduite, livre-serie-<langue>.tex, OPF, compile-all, bibliothèque.

Voir ``Mes_Livres/_shared/specification_traductions.md``.
"""

from __future__ import annotations

import zipfile
from pathlib import Path
from unittest.mock import patch

import pytest
import tomlkit

from bookai import epub_postfix, series
from bookai.config import load_book_toml
from bookai.titles import compilation_title, translation_title, volume_series
from bookai.translation import build as build_mod
from bookai.translation.workspace import Workspace

MAIN = r"""\documentclass{book}
\usepackage[french]{babel}
\title{Compiler et interpréter\\[0.5em]\large Des automates aux machines virtuelles}
\begin{document}
\maketitle
\include{chapitres/01}
\end{document}
"""


def _project(root: Path, translations: str = "", library: str = "") -> Path:
    (root / "chapitres").mkdir(parents=True)
    (root / "book.toml").write_text(
        '[project]\nname = "compiler"\nlanguage = "fr"\n\n[latex]\nmain = "livre.tex"\n\n'
        f"[library]\n{library}\n{translations}",
        encoding="utf-8",
    )
    (root / "livre.tex").write_text(MAIN, encoding="utf-8")
    (root / "chapitres" / "01.tex").write_text("\\chapter{Analyse}\n\nUn paragraphe.\n", encoding="utf-8")
    return root


SERIES = 'collection = "Fondements de l\'informatique"\nvolume = 3\n'
EN = (
    '[[translations]]\nlang = "en"\nmain = "livre-en.tex"\ntitle = "Compilers and Interpreters"\n'
    'subtitle = "From automata to virtual machines"\n'
)


@pytest.mark.unit
def test_translation_config_accepts_title_and_series_names(tmp_path: Path) -> None:
    root = _project(tmp_path, EN + 'collection = "Foundations of Computer Science"\nvolume_word = "Volume"\n')
    t = load_book_toml(root / "book.toml").translations[0]
    assert (t.title, t.subtitle, t.collection, t.volume_word) == (
        "Compilers and Interpreters",
        "From automata to virtual machines",
        "Foundations of Computer Science",
        "Volume",
    )


@pytest.mark.unit
def test_published_title_of_a_translation_uses_translated_series(tmp_path: Path) -> None:
    root = _project(tmp_path, EN + 'collection = "Foundations of Computer Science"\nvolume_word = "Volume"\n', SERIES)
    cfg = load_book_toml(root / "book.toml")
    main = root / "livre-en.tex"
    assert translation_title(root, cfg, cfg.translations[0]) == (
        "Compilers and Interpreters",
        "From automata to virtual machines",
    )
    assert (
        compilation_title(root, cfg, main) == "Compilers and Interpreters – Foundations of Computer Science – Volume 3"
    )
    assert volume_series(root, cfg, main) == ("Foundations of Computer Science", "3")
    # l'original garde sa série
    assert volume_series(root, cfg, root / "livre.tex") == ("Fondements de l'informatique", "3")


@pytest.mark.unit
def test_translation_without_series_names_keeps_the_original_ones(tmp_path: Path) -> None:
    root = _project(tmp_path, EN, SERIES)
    cfg = load_book_toml(root / "book.toml")
    assert (
        compilation_title(root, cfg, root / "livre-en.tex")
        == "Compilers and Interpreters – Fondements de l'informatique – Tome 3"
    )


@pytest.mark.unit
def test_translation_title_falls_back_on_the_translated_document(tmp_path: Path) -> None:
    root = _project(tmp_path, '[[translations]]\nlang = "en"\nmain = "livre-en.tex"\n')
    (root / "livre-en.tex").write_text(
        "\\title{Compilers\\\\[0.5em]\\large From automata}\n\\begin{document}\\end{document}", encoding="utf-8"
    )
    cfg = load_book_toml(root / "book.toml")
    assert translation_title(root, cfg, cfg.translations[0]) == ("Compilers", "From automata")
    assert compilation_title(root, cfg, root / "livre-en.tex") == "Compilers"


@pytest.mark.unit
def test_generate_writes_the_declared_title_and_series_file(tmp_path: Path) -> None:
    root = _project(tmp_path, EN + 'collection = "Foundations of Computer Science"\n', SERIES)
    build_mod.build(Workspace(root, "en"), compile_pdf=False)
    text = (root / "livre-en.tex").read_text(encoding="utf-8")
    assert "\\title{Compilers and Interpreters\\\\[0.5em]\\large From automata to virtual machines}" in text
    assert "Compiler et interpréter" not in text
    assert "\\InputIfFileExists{livre-serie-en.tex}" in text
    serie = (root / "livre-serie-en.tex").read_text(encoding="utf-8")
    assert "\\LivreSerie{Foundations of Computer Science}{Tome}{3}" in serie
    assert serie.startswith(series.SERIES_FILE_MARKER)


@pytest.mark.unit
def test_generate_records_a_missing_title_from_the_document(tmp_path: Path) -> None:
    root = _project(tmp_path)
    build_mod.build(Workspace(root, "en"), compile_pdf=False)  # titre non traduit : celui de l'original
    entry = tomlkit.parse((root / "book.toml").read_text(encoding="utf-8"))["translations"][0]
    assert entry["title"] == "Compiler et interpréter"
    assert entry["subtitle"] == "Des automates aux machines virtuelles"
    # une fois déclaré, le titre n'est plus réécrit depuis le document
    text = (root / "book.toml").read_text(encoding="utf-8").replace("Compiler et interpréter", "Compilers")
    (root / "book.toml").write_text(text, encoding="utf-8")
    build_mod.build(Workspace(root, "en"), compile_pdf=False)
    assert load_book_toml(root / "book.toml").translations[0].title == "Compilers"
    assert "\\title{Compilers\\\\" in (root / "livre-en.tex").read_text(encoding="utf-8")


@pytest.mark.unit
def test_livre_make_title_and_coursnom_get_the_translated_title() -> None:
    text = "\\LivreMakeTitle{Titre}{Sous-titre}{R}{2026}\n\\coursnom{Cours}\n"
    out = build_mod.apply_title(text, "Title", "Subtitle")
    assert "\\LivreMakeTitle{Title}{Subtitle}{R}{2026}" in out
    assert build_mod.apply_title("\\coursnom{Cours}\n", "Course", None) == "\\coursnom{Course}\n"
    assert build_mod.apply_title("\\title{T}", "A & B", None) == "\\title{A \\& B}"


@pytest.mark.unit
def test_opf_of_a_translation_names_source_and_translators(tmp_path: Path) -> None:
    opf = '<package><metadata><dc:title id="t">x</dc:title><dc:language>fr</dc:language></metadata></package>'
    text, n = epub_postfix.set_translation_metadata(opf, "en", "Compiler et interpréter", ["claude-opus-5-5"])
    assert n == 1
    assert "<dc:language>en</dc:language>" in text
    assert "<dc:source>Compiler et interpréter</dc:source>" in text
    # décision 2026-12-08 : la mention ne cite pas les modèles
    assert '<dc:contributor id="bookai-trl">Traduction assistée par IA</dc:contributor>' in text
    assert '<meta refines="#bookai-trl" property="role" scheme="marc:relators">trl</meta>' in text
    again, n2 = epub_postfix.set_translation_metadata(text, "en", "Compiler et interpréter", ["claude-opus-5-5"])
    assert again == text and n2 == 0


@pytest.mark.unit
def test_postfix_epub_writes_translation_metadata(tmp_path: Path) -> None:
    src, dst = tmp_path / "a.epub", tmp_path / "b.epub"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr("mimetype", "application/epub+zip")
        z.writestr(
            "OEBPS/content.opf",
            '<package><metadata><dc:title id="t">x</dc:title><dc:language>fr</dc:language></metadata>'
            "<manifest></manifest></package>",
        )
    epub_postfix.postfix_epub(src, dst, title="T", translation=("en", "Original", ["m"]))
    with zipfile.ZipFile(dst) as z:
        opf = z.read("OEBPS/content.opf").decode()
    assert "<dc:source>Original</dc:source>" in opf and "<dc:language>en</dc:language>" in opf


@pytest.mark.unit
def test_compile_all_lists_translations_after_the_original(tmp_path: Path) -> None:
    from typer.testing import CliRunner

    from bookai.cli import app

    _project(tmp_path / "compiler", EN + "translated = 1\ntotal = 2\n", SERIES)
    (tmp_path / "compiler" / "livre-en.tex").write_text("\\documentclass{book}", encoding="utf-8")
    with patch("bookai.commands.compile_all_cmd.latexmk_available", return_value=False):
        result = CliRunner().invoke(app, ["compile-all", "--root", str(tmp_path), "--dry-run", "--epub"])
    assert result.exit_code == 0, result.output
    out = result.output.replace("\n", " ")
    assert out.index("Compiler et interpréter") < out.index("Compilers and Interpreters")
    assert "traduction en incomplète (1/2)" in out


@pytest.mark.unit
def test_library_card_lists_translations(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from bookai.web.server import create_app
    from bookai.web.settings import WebSettings

    root = _project(tmp_path / "compiler", EN + 'pdf = "livre-en.pdf"\ntranslated = 1\ntotal = 2\n')
    (root / "livre-en.pdf").write_bytes(b"%PDF")
    (root / "epub").mkdir()
    (root / "epub" / "Compilers and Interpreters.epub").write_bytes(b"PK")
    cards = TestClient(create_app(WebSettings(books_root=tmp_path))).get("/api/library").json()
    assert cards[0]["translations"] == [
        {
            "lang": "en",
            "title": "Compilers and Interpreters",
            "pdf": "livre-en.pdf",
            "epub": "epub/Compilers and Interpreters.epub",
            "translated": 1,
            "total": 2,
        }
    ]


@pytest.mark.unit
def test_compiled_translation_gets_a_titled_pdf_copy(tmp_path: Path) -> None:
    from bookai.compile_runner import CompileResult

    root = _project(tmp_path, EN)
    ws = Workspace(root, "en")
    result = build_mod.generate(ws)

    def fake_latexmk(main: Path, *args: object, **kwargs: object) -> CompileResult:
        main.with_suffix(".pdf").write_bytes(b"%PDF")
        return CompileResult(True, 0.1, 0, "")

    with patch("bookai.compile_runner.run_latexmk", side_effect=fake_latexmk):
        build_mod.compile_translation(ws, result)
    assert (root / "Compilers and Interpreters.pdf").read_bytes() == b"%PDF"


@pytest.mark.unit
def test_cli_export_epub_lang_uses_the_translation(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from typer.testing import CliRunner

    from bookai import epub
    from bookai.cli import app

    root = _project(tmp_path, EN)
    (root / "livre-en.tex").write_text("\\documentclass{book}", encoding="utf-8")
    seen: dict[str, object] = {}

    def fake_export(project_dir: Path, main: Path, **kwargs: object) -> epub.EpubResult:
        seen.update(kwargs, main=main)
        return epub.EpubResult(True, 1.0, 0, "", project_dir / "epub" / "x.epub", {}, None)

    monkeypatch.setattr(epub, "export_epub", fake_export)
    monkeypatch.setattr(epub, "tex4ebook_available", lambda: True)
    monkeypatch.chdir(root)
    result = CliRunner().invoke(app, ["export", "epub", "--lang", "en"])
    assert seen["main"] == root / "livre-en.tex", result.output
    assert seen["title"] == "Compilers and Interpreters"
    assert CliRunner().invoke(app, ["export", "epub", "--lang", "de"]).exit_code == 1


@pytest.mark.unit
def test_prepare_series_file_of_a_translation_writes_the_translated_one(tmp_path: Path) -> None:
    root = _project(tmp_path, EN + 'volume_word = "Volume"\n', SERIES)
    cfg = load_book_toml(root / "book.toml")
    series.prepare_series_file(root, cfg, root / "livre-en.tex")
    assert "{Volume}{3}" in (root / "livre-serie-en.tex").read_text(encoding="utf-8")
    assert not (root / "livre-serie.tex").exists()


@pytest.mark.unit
def test_series_files_are_not_translation_sources(tmp_path: Path) -> None:
    root = _project(tmp_path, EN, SERIES)
    series.write_series_file(root, load_book_toml(root / "book.toml"), root / "livre.tex")
    build_mod.build(Workspace(root, "en"), compile_pdf=False)
    assert (root / "livre-serie.tex").is_file() and (root / "livre-serie-en.tex").is_file()
    assert "livre-serie.tex" not in Workspace(root, "en").tex_files()
    assert "livre-serie-en.tex" not in Workspace(root, "en").tex_files()
    assert not (root / "traduction" / "en" / "livre-serie.tex").exists()
    assert not (root / "traduction" / "en" / "livre-serie-en.tex").exists()
