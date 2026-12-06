"""Import d'un EPUB en projet Bookai : lecture, réécritures, LaTeX, images, projet, compilation."""

from __future__ import annotations

import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from bookai.config import load_book_toml
from bookai.epub_import import EpubImportError, default_slug, import_epub
from bookai.epub_import.html_tree import parse_xhtml, text_of
from bookai.epub_import.images import ImageStore, slugify, sniff
from bookai.epub_import.reader import read_epub
from tests.unit.epub_factory import SVG, Doc, EpubSpec, build_epub, gif_bytes, png_bytes, technical_book

needs_pandoc = pytest.mark.skipif(shutil.which("pandoc") is None, reason="pandoc absent")


@pytest.fixture
def book(tmp_path: Path) -> Path:
    return technical_book(tmp_path)


@pytest.fixture
def imported(tmp_path: Path, book: Path) -> Path:
    if shutil.which("pandoc") is None:
        pytest.skip("pandoc absent")
    dest = tmp_path / "projet"
    import_epub(book, dest, git_init=False)
    return dest


def chapter(dest: Path, pattern: str) -> str:
    files = sorted(dest.glob(pattern))
    assert files, f"aucun fichier {pattern}"
    return files[0].read_text(encoding="utf-8")


# ----------------------------------------------------------------------------- lecture
@pytest.mark.unit
class TestReader:
    def test_metadata_spine_and_cover(self, book: Path) -> None:
        epub = read_epub(book)
        md = epub.metadata
        assert (md.title, md.creators, md.language, md.year) == ("The Test Book", ["Ada Lovelace"], "en", 2016)
        assert md.isbn == "9781593277031"
        assert md.publisher == "Test Press"
        names = [i.path.rsplit("/", 1)[-1] for i in epub.spine]
        # ordre du spine, pas celui du manifeste (inversé dans la fabrique)
        assert names[:4] == ["cover.xhtml", "title.xhtml", "copyright.xhtml", "foreword.xhtml"]
        assert epub.cover_image == "OEBPS/images/cover.jpg"
        assert "OEBPS/text/cover.xhtml" in epub.cover_pages

    def test_non_linear_items_are_skipped(self, tmp_path: Path) -> None:
        spec = EpubSpec(
            docs=[Doc("text/ch01.xhtml", "<h1>One</h1><p>x</p>"), Doc("text/extra.xhtml", "<p>y</p>", linear=False)]
        )
        epub = read_epub(build_epub(tmp_path / "b.epub", spec))
        assert [i.path for i in epub.spine] == ["OEBPS/text/ch01.xhtml"]
        assert epub.skipped_nonlinear == ["OEBPS/text/extra.xhtml"]

    def test_epub2_with_ncx(self, tmp_path: Path) -> None:
        spec = EpubSpec(epub2=True, docs=[Doc("text/ch01.xhtml", "<h1>One</h1><p>x</p>")])
        assert read_epub(build_epub(tmp_path / "b.epub", spec)).metadata.title == "The Test Book"

    def test_not_an_epub(self, tmp_path: Path) -> None:
        bad = tmp_path / "x.epub"
        bad.write_bytes(b"not a zip")
        with pytest.raises(EpubImportError, match="illisible"):
            read_epub(bad)
        with zipfile.ZipFile(tmp_path / "y.epub", "w") as z:
            z.writestr("hello.txt", "x")
        with pytest.raises(EpubImportError, match="container.xml"):
            read_epub(tmp_path / "y.epub")


@pytest.mark.unit
class TestHtmlTree:
    def test_malformed_xhtml_falls_back_to_tolerant_parser(self) -> None:
        # Attributs cassés tels que produits par une conversion calibre → pandoc (Car Hacker's Handbook)
        data = (
            b'<html xmlns="http://www.w3.org/1999/xhtml"><body><p><span id="a" data-ops}type="pagebreak" '
            b'{http:=""></span>Text &nbsp;here</p></body></html>'
        )
        root, strict = parse_xhtml(data)
        assert strict is False
        assert "Text" in text_of(root)
        span = next(root.iter("span"))
        assert span.attrib == {"id": "a"}

    def test_html_entities_in_strict_xml(self) -> None:
        root, strict = parse_xhtml(b"<html><body><p>a&nbsp;b &eacute; &amp;</p></body></html>")
        assert strict is True
        assert "".join(root.itertext()) == "a\xa0b é &"


@pytest.mark.unit
class TestImages:
    def test_sniff_by_bytes(self) -> None:
        assert sniff(png_bytes()) == "png"
        assert sniff(gif_bytes()) == "gif"
        assert sniff(SVG.encode()) == "svg"
        assert sniff(b"%PDF-1.4") == "pdf"
        assert sniff(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "webp"

    def test_png_named_jpg_keeps_its_real_extension(self, tmp_path: Path) -> None:
        store = ImageStore(tmp_path, {"img/photo.jpg": png_bytes()})
        record = store.add("img/photo.jpg", "ch01", "Level 0 inputs")
        assert record.target == "figures/ch01/01-level-0-inputs.png"
        assert (tmp_path / record.target).read_bytes().startswith(b"\x89PNG")

    def test_gif_converted_to_png_and_reused(self, tmp_path: Path) -> None:
        store = ImageStore(tmp_path, {"a.gif": gif_bytes()})
        first = store.add("a.gif", "ch02", "")
        assert first.converted and first.target.endswith(".png")
        assert store.add("a.gif", "ch03", "") is first  # une image utilisée deux fois n'est écrite qu'une fois

    def test_missing_and_unknown_images(self, tmp_path: Path) -> None:
        store = ImageStore(tmp_path, {"x.bin": b"garbage"})
        assert store.add("absent.png", "ch01").error
        assert store.add("x.bin", "ch01").error == "format d'image inconnu"

    @pytest.mark.skipif(
        shutil.which("rsvg-convert") is None and shutil.which("inkscape") is None, reason="pas de convertisseur SVG"
    )
    def test_svg_to_pdf(self, tmp_path: Path) -> None:
        record = ImageStore(tmp_path, {"d.svg": SVG.encode()}).add("d.svg", "ch01", "diagram")
        assert record.target == "figures/ch01/01-diagram.pdf"
        assert (tmp_path / record.target).read_bytes().startswith(b"%PDF")

    def test_slugify(self) -> None:
        assert slugify("Figure 1-1 : Vue d’ensemble — été") == "figure-1-1-vue-d-ensemble-ete"


# ----------------------------------------------------------------------------- import complet
@needs_pandoc
@pytest.mark.integration
class TestImport:
    def test_project_layout_and_book_toml(self, imported: Path) -> None:
        cfg = load_book_toml(imported / "book.toml")
        assert cfg.project.name == "The Test Book"
        assert cfg.project.author == "Ada Lovelace"
        assert cfg.project.year == 2016
        assert cfg.latex.main == "livre.tex"
        assert "-lualatex" in cfg.latex.command
        assert cfg.library.cover == "figures/couverture.jpg"
        assert cfg.meta["isbn"] == "9781593277031"
        for rel in (
            "livre.tex",
            "livre-import.sty",
            ".gitignore",
            "import/rapport-import.md",
            "figures/couverture.jpg",
        ):
            assert (imported / rel).is_file(), rel

    def test_structure_front_main_appendix(self, imported: Path) -> None:
        main = (imported / "livre.tex").read_text(encoding="utf-8")
        assert "\\usepackage[english]{babel}" in main
        assert "\\LivreCouverture{figures/couverture.jpg}" in main
        order = [
            main.index(k)
            for k in ("\\frontmatter", "frontmatter/", "\\mainmatter", "chapitres/01-", "\\appendix", "annexes/a-")
        ]
        assert order == sorted(order)
        # page de titre et de couverture écartées (refaites par \maketitle)
        assert "title" not in "".join(p.name for p in (imported / "frontmatter").iterdir())

    def test_headings_labels_and_numbers(self, imported: Path) -> None:
        ch1 = chapter(imported, "chapitres/01-*.tex")
        # « 1 ⏎ UNDERSTANDING THREAT MODELS » : numéro retiré, capitales ramenées à la casse du texte
        assert "\\chapter{Understanding Threat Models}" in ch1
        assert "\\section{Threat Modeling}" in ch1
        assert "\\subsection{Level 0: Bird" in ch1
        assert "\\subsubsection{Cellular}" in ch1
        ch2 = chapter(imported, "chapitres/02-*.tex")
        assert "\\chapter{Bus Protocols}" in ch2  # « Chapter 2: » retiré
        app = chapter(imported, "annexes/a-*.tex")
        assert "\\chapter{Tools for Car Hacking}" in app

    def test_footnotes_both_styles(self, imported: Path) -> None:
        ch1 = chapter(imported, "chapitres/01-*.tex")
        assert "Threat models matter.\\footnote{A note about \\emph{threats}.}" in ch1
        ch2 = chapter(imported, "chapitres/02-*.tex")
        assert "An EPUB 3 note.\\footnote{Second note, with a \\href{https://example.org/a_b?x=1&y=2}{link}.}" in ch2
        # la section « Footnotes » vidée de ses notes disparaît
        assert not any("footnotes" in p.name for p in imported.rglob("*.tex"))

    def test_figures_captions_and_crossrefs(self, imported: Path) -> None:
        ch1 = chapter(imported, "chapitres/01-*.tex")
        assert "\\caption{Level 0 inputs}\\label{ch01-fig-anchor}" in ch1
        assert "See Figure~\\ref{ch01-fig-anchor} and Table~\\ref{ch02-tab-anchor}" in ch1
        assert "\\hyperref[ch02-sec-can]{the CAN section}" in ch1
        assert "figures/ch01/01-level-0-inputs.png" in ch1
        ch2 = chapter(imported, "chapitres/02-*.tex")
        assert "\\caption{A bus}" in ch2
        app = chapter(imported, "annexes/a-*.tex")
        assert "Go back to Chapter~\\ref{" in app

    def test_tables_code_boxes_lists(self, imported: Path) -> None:
        ch1 = chapter(imported, "chapitres/01-*.tex")
        assert "\\begin{codeblock}" in ch1 and "49➊ 02➋" in ch1
        assert "\\begin{encadre}[title={WARNING}]" in ch1 and "\\end{encadre}" in ch1
        assert ch1.count("\\begin{itemize}") == 2
        assert "\\texttt{candump}" in ch1
        assert "50\\% of \\$5 \\{braces\\}" in ch1
        ch2 = chapter(imported, "chapitres/02-*.tex")
        assert "\\begin{longtable}" in ch2
        assert "\\caption{DREAD Rating System}\\label{ch02-tab-anchor}" in ch2
        assert "p{(\\linewidth" in ch2  # colonnes à largeur calculée : pas de débordement
        assert "\\multicolumn{2}" in ch2
        assert "\\begin{description}" in ch2 and "\\begin{quote}" in ch2
        assert "\\(x^{2}\\)" in ch2

    def test_images_converted(self, imported: Path) -> None:
        assert (imported / "figures/ch02/01-a-bus.png").read_bytes().startswith(b"\x89PNG")
        report = (imported / "import/rapport-import.md").read_text(encoding="utf-8")
        assert "bus.gif (gif) → figures/ch02/01-a-bus.png" in report
        assert "index « Index »" in report

    def test_index_and_empty_notes_dropped(self, tmp_path: Path, book: Path) -> None:
        report = import_epub(book, tmp_path / "p2", git_init=False)
        assert any("index" in d for d in report.dropped)
        assert any("Footnotes" in d for d in report.dropped)
        assert report.footnotes == 2 and report.tables == 1 and report.code_blocks == 1
        assert [c.matter for c in report.chapters] == ["front", "front", "main", "main", "appendix"]

    def test_destination_must_be_empty(self, tmp_path: Path, book: Path) -> None:
        dest = tmp_path / "taken"
        dest.mkdir()
        (dest / "file").write_text("x")
        with pytest.raises(EpubImportError, match="pas vide"):
            import_epub(book, dest, git_init=False)

    def test_failure_cleans_destination(self, tmp_path: Path, book: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        def boom(_conv: object) -> dict[str, str]:
            raise EpubImportError("pandoc a échoué : test")

        monkeypatch.setattr("bookai.epub_import.convert", boom)
        with pytest.raises(EpubImportError):
            import_epub(book, tmp_path / "gone", git_init=False)
        assert not (tmp_path / "gone").exists()

    def test_git_repository_created(self, tmp_path: Path, book: Path) -> None:
        if shutil.which("git") is None:
            pytest.skip("git absent")
        import_epub(book, tmp_path / "withgit")
        assert (tmp_path / "withgit" / ".git").is_dir()

    def test_french_epub_uses_french_babel(self, tmp_path: Path) -> None:
        spec = EpubSpec(language="fr", title="Livre", docs=[Doc("text/ch01.xhtml", "<h1>Un</h1><p>Texte.</p>")])
        report = import_epub(build_epub(tmp_path / "fr.epub", spec), tmp_path / "fr", git_init=False)
        assert report.babel == "french"
        assert "\\usepackage[french]{babel}" in (tmp_path / "fr" / "livre.tex").read_text(encoding="utf-8")

    def test_book_without_numbered_chapters(self, tmp_path: Path) -> None:
        docs = [Doc(f"text/c{i}.xhtml", f"<h2>Part {i} title</h2><p>Body {i}.</p><h3>Sub</h3><p>x</p>") for i in (1, 2)]
        report = import_epub(build_epub(tmp_path / "n.epub", EpubSpec(docs=docs)), tmp_path / "n", git_init=False)
        assert [c.matter for c in report.chapters] == ["main", "main"]
        assert "\\section{Sub}" in chapter(tmp_path / "n", "chapitres/01-*.tex")


@pytest.mark.unit
def test_missing_pandoc_is_reported(tmp_path: Path, book: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("bookai.epub_import.latex.shutil.which", lambda _name: None)
    with pytest.raises(EpubImportError, match="pandoc est introuvable"):
        import_epub(book, tmp_path / "p", git_init=False)
    assert not (tmp_path / "p").exists()


@pytest.mark.unit
def test_default_slug() -> None:
    assert default_slug(Path("x.epub"), "The Car Hacker’s Handbook") == "the-car-hackers-handbook"


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(
    shutil.which("latexmk") is None or shutil.which("lualatex") is None or shutil.which("pandoc") is None,
    reason="TeX Live (latexmk, lualatex) ou pandoc absent",
)
def test_imported_book_compiles(imported: Path) -> None:
    from bookai.compile_runner import run_latexmk

    cfg = load_book_toml(imported / "book.toml")
    result = run_latexmk(imported / cfg.latex.main, cfg.latex.command, timeout=600)
    assert result.success, result.log_tail
    assert (imported / "livre.pdf").is_file()
    info = subprocess.run(["pdfinfo", str(imported / "livre.pdf")], capture_output=True, text=True, check=False)
    if info.returncode == 0:
        assert "Pages:" in info.stdout


# ----------------------------------------------------------------------------- CLI et API
@needs_pandoc
@pytest.mark.integration
def test_cli_import_epub(tmp_path: Path, book: Path) -> None:
    from typer.testing import CliRunner

    from bookai.cli import app

    result = CliRunner().invoke(app, ["import-epub", str(book), "--root", str(tmp_path), "--no-git"])
    assert result.exit_code == 0, result.output
    assert (tmp_path / "the-test-book" / "book.toml").is_file()
    assert "Projet créé" in result.output
    again = CliRunner().invoke(app, ["import-epub", str(book), "--root", str(tmp_path), "--no-git"])
    assert again.exit_code == 1
    assert "pas vide" in again.output


@needs_pandoc
@pytest.mark.api
def test_api_import_epub(tmp_path: Path, book: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from fastapi.testclient import TestClient

    from bookai.web.server import create_app
    from bookai.web.settings import WebSettings

    monkeypatch.setattr("bookai.templates.registry._git_init", lambda _root: None)
    client = TestClient(create_app(WebSettings(books_root=tmp_path / "root")))
    data = book.read_bytes()
    r = client.post("/api/projects/import-epub?slug=essai&filename=book.epub", content=data)
    assert r.status_code == 201, r.text
    assert r.json()["slug"] == "essai"
    assert r.json()["report"]["footnotes"] == 2
    assert client.get("/api/projects/essai").status_code == 200
    assert client.post("/api/projects/import-epub?slug=essai", content=data).status_code == 409
    assert client.post("/api/projects/import-epub?slug=Bad Slug", content=data).status_code == 400
    assert client.post("/api/projects/import-epub?slug=vide", content=b"").status_code == 400
    bad = client.post("/api/projects/import-epub?slug=pasunepub", content=b"PK not really a zip")
    assert bad.status_code == 422
