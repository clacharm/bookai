"""Tests de l'export EPUB 3 (tex4ebook + post-correction + EPUBCheck)."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai import epub, epub_postfix
from bookai.epub_postfix import fix_opf, fix_xhtml, postfix_epub
from bookai.web.server import create_app
from bookai.web.settings import WebSettings

XHTML_HEAD = "<!DOCTYPE html>\n<html xmlns='http://www.w3.org/1999/xhtml'><head><title></title></head><body>"
XHTML_TAIL = "</body></html>"


def _xhtml(body: str) -> str:
    return XHTML_HEAD + body + XHTML_TAIL


def _make_epub(path: Path, files: dict[str, str], title: str = "Mon livre") -> Path:
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", "<container/>")
        z.writestr("OEBPS/content.opf", f"<package><metadata><dc:title>{title}</dc:title></metadata></package>")
        for name, text in files.items():
            z.writestr(name, text)
    return path


# --- post-correction : corrections unitaires -----------------------------------


@pytest.mark.unit
def test_fix_moves_figcaption_in_the_middle_of_figure_to_the_top() -> None:
    out, n = fix_xhtml(_xhtml("<figure><span id='a'></span><figcaption>T</figcaption><div>x</div></figure>"))
    assert n == 1
    assert "<figure><figcaption>T</figcaption>" in out


@pytest.mark.unit
def test_fix_keeps_figcaption_already_first_or_last() -> None:
    src = _xhtml("<figure><div>y</div><figcaption>ok</figcaption></figure>")
    out, n = fix_xhtml(src)
    assert n == 0
    assert "<div>y</div><figcaption>ok</figcaption>" in out


@pytest.mark.unit
def test_fix_renames_orphan_figcaption_to_div() -> None:
    out, n = fix_xhtml(_xhtml("<figcaption class='caption'>orpheline</figcaption>"))
    assert n == 1
    assert '<div class="figcaption caption">orpheline</div>' in out


@pytest.mark.unit
def test_fix_removes_html4_rules_attribute() -> None:
    out, n = fix_xhtml(_xhtml("<table rules='groups'><tr><td>1</td></tr></table>"))
    assert n == 1
    assert "rules" not in out


@pytest.mark.unit
def test_fix_removes_link_to_missing_local_file_with_separator() -> None:
    body = "<p>src <a href='https://arxiv.org/abs/1'>arXiv</a> ; <a href='./articles/a.pdf'>PDF local</a>.</p>"
    out, n = fix_xhtml(_xhtml(body), exists=lambda href: False)
    assert n == 1
    assert '<a href="https://arxiv.org/abs/1">arXiv</a>.</p>' in out


@pytest.mark.unit
def test_fix_unwraps_nested_link() -> None:
    out, n = fix_xhtml(_xhtml("<p><a href='#c'>encadré p. <a href='#d'>27</a></a></p><p id='c'/><p id='d'/>"))
    assert n == 1
    assert '<a href="#c">encadré p. 27</a>' in out


@pytest.mark.unit
def test_fix_repairs_composite_anchor_or_unwraps_dead_link() -> None:
    body = "<p id='c'>(cf. p. <a href='#c__z'>142</a>) <a href='#nulle'>ici</a></p>"
    out, n = fix_xhtml(_xhtml(body), anchor_ok=lambda href: href.endswith("#c"))
    assert n == 2
    assert '(cf. p. <a href="#c">142</a>) ici</p>' in out


@pytest.mark.unit
def test_fix_wraps_non_li_list_children_and_drops_br() -> None:
    body = "<ol> <span class='lofToc'>4.1 <a href='#f'>Fig</a></span><br /><span>5.1</span><br /> <li>Doc</li></ol>"
    out, n = fix_xhtml(_xhtml(body))
    assert n == 4
    assert "<br" not in out
    assert '<li><span class="lofToc">4.1 <a href="#f">Fig</a></span></li><li><span>5.1</span></li>' in out
    assert "<li>Doc</li></ol>" in out


@pytest.mark.unit
def test_fix_opf_recomputes_mathml_property_and_drops_empty_creator() -> None:
    opf = (
        "<metadata><dc:title>T</dc:title>\n<dc:creator></dc:creator>\n</metadata><manifest>"
        "<item href='a.xhtml' id='a' media-type='application/xhtml+xml' properties='mathml'></item>"
        "<item href='b.xhtml' id='b' media-type='application/xhtml+xml'/>"
        "<item href='nav.xhtml' id='n' media-type='application/xhtml+xml' properties='nav mathml'></item>"
        "<item href='c.css' id='c' media-type='text/css'/></manifest>"
    )
    out, n = fix_opf(opf, "OEBPS", {"OEBPS/b.xhtml", "OEBPS/nav.xhtml"})
    assert n == 3
    assert "dc:creator" not in out
    assert "<item href='a.xhtml' id='a' media-type='application/xhtml+xml'></item>" in out
    assert "<item href='b.xhtml' id='b' media-type='application/xhtml+xml' properties='mathml'/>" in out
    assert "properties='nav mathml'" in out


@pytest.mark.unit
def test_postfix_epub_removes_mathml4_attributes_and_fixes_manifest(tmp_path: Path) -> None:
    math = (
        "<math xmlns='http://www.w3.org/1998/Math/MathML'><mstyle intent=':unit'><mi>Hz</mi></mstyle>"
        "<mtext class='MathClass-bin' stretchy='false'>∗</mtext><mo stretchy='false'>=</mo></math>"
    )
    src = tmp_path / "in.epub"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr(
            "OEBPS/content.opf",
            "<package><metadata><dc:title>T</dc:title></metadata><manifest>"
            "<item href='ch1.xhtml' id='c1' media-type='application/xhtml+xml'/>"
            "<item href='ch2.xhtml' id='c2' media-type='application/xhtml+xml' properties='mathml'/>"
            "</manifest></package>",
        )
        z.writestr("OEBPS/ch1.xhtml", _xhtml(math))
        z.writestr("OEBPS/ch2.xhtml", _xhtml("<p>sans formule</p>"))
    dst = tmp_path / "out.epub"
    stats = postfix_epub(src, dst)
    assert stats["mathml"] == 2
    assert stats["opf"] == 2
    with zipfile.ZipFile(dst) as z:
        text = z.read("OEBPS/ch1.xhtml").decode()
        opf = z.read("OEBPS/content.opf").decode()
    assert "intent" not in text
    assert "<mtext class='MathClass-bin'>" in text
    assert "<mo stretchy='false'>=</mo>" in text
    assert "<item href='ch1.xhtml' id='c1' media-type='application/xhtml+xml' properties='mathml'/>" in opf
    assert "<item href='ch2.xhtml' id='c2' media-type='application/xhtml+xml'/>" in opf


@pytest.mark.unit
def test_fix_keeps_doctype_and_returns_invalid_xml_unchanged() -> None:
    out, _ = fix_xhtml(_xhtml("<p>ok</p>"))
    assert out.startswith("<!DOCTYPE html>")
    broken = "<html><p>non fermé</html>"
    assert fix_xhtml(broken) == (broken, 0)


@pytest.mark.unit
def test_postfix_epub_fills_title_removes_rowlines_and_keeps_mimetype_first(tmp_path: Path) -> None:
    src = _make_epub(
        tmp_path / "in.epub",
        {"OEBPS/ch1.xhtml": _xhtml("<math xmlns='http://www.w3.org/1998/Math/MathML'><mtable rowlines=''/></math>")},
    )
    dst = tmp_path / "out.epub"
    stats = postfix_epub(src, dst)
    assert stats["title"] == 1
    assert stats["rowlines"] == 1
    with zipfile.ZipFile(dst) as z:
        first = z.infolist()[0]
        assert first.filename == "mimetype"
        assert first.compress_type == zipfile.ZIP_STORED
        text = z.read("OEBPS/ch1.xhtml").decode()
    assert "<title>Mon livre</title>" in text
    assert "rowlines" not in text


@pytest.mark.unit
def test_postfix_epub_checks_local_links_and_anchors_across_files(tmp_path: Path) -> None:
    src = _make_epub(
        tmp_path / "in.epub",
        {
            "OEBPS/a.xhtml": _xhtml("<p><a href='b.xhtml#ici'>ok</a> <a href='b.xhtml#absente'>mort</a></p>"),
            "OEBPS/b.xhtml": _xhtml("<p id='ici'>cible</p>"),
        },
    )
    dst = tmp_path / "out.epub"
    postfix_epub(src, dst)
    with zipfile.ZipFile(dst) as z:
        text = z.read("OEBPS/a.xhtml").decode()
    assert '<a href="b.xhtml#ici">ok</a>' in text
    assert "mort</p>" in text and "absente" not in text


# --- EPUBCheck -----------------------------------------------------------------


EPUBCHECK_JSON = {
    "checker": {"nFatal": 0, "nError": 1, "nWarning": 2, "nUsage": 0},
    "messages": [
        {
            "ID": "RSC-005",
            "severity": "ERROR",
            "message": "l'élément « div » n'est pas autorisé ici",
            "locations": [{"path": "OEBPS/ch1.xhtml", "line": 12, "column": 3}],
        },
        {"ID": "OPF-085", "severity": "WARNING", "message": "uuid", "locations": []},
        {"ID": "ACC-001", "severity": "USAGE", "message": "info", "locations": []},
    ],
}


@pytest.mark.unit
def test_parse_epubcheck_json_counts_and_locations() -> None:
    report = epub.parse_epubcheck_json(EPUBCHECK_JSON)
    assert (report.fatals, report.errors, report.warnings) == (0, 1, 2)
    assert not report.valid
    assert report.messages[0].location == "OEBPS/ch1.xhtml:12:3"
    assert report.messages[0].id == "RSC-005"
    # les messages d'usage (informatifs) ne sont pas remontés
    assert [m.severity for m in report.messages] == ["ERROR", "WARNING"]


@pytest.mark.unit
def test_parse_epubcheck_json_valid_when_no_error() -> None:
    report = epub.parse_epubcheck_json({"checker": {"nFatal": 0, "nError": 0, "nWarning": 0}, "messages": []})
    assert report.valid


@pytest.mark.unit
def test_find_epubcheck_prefers_env_then_shared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    shared = tmp_path / "_shared" / "epub" / "epubcheck" / "epubcheck.jar"
    shared.parent.mkdir(parents=True)
    shared.write_text("jar")
    monkeypatch.delenv("BOOKAI_EPUBCHECK_JAR", raising=False)
    assert epub.find_epubcheck(tmp_path) == shared
    custom = tmp_path / "autre.jar"
    custom.write_text("jar")
    monkeypatch.setenv("BOOKAI_EPUBCHECK_JAR", str(custom))
    assert epub.find_epubcheck(tmp_path) == custom


@pytest.mark.unit
def test_find_epubcheck_none_when_absent(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BOOKAI_EPUBCHECK_JAR", raising=False)
    assert epub.find_epubcheck(tmp_path) is None


# --- arborescence de build et sortie ----------------------------------------------


@pytest.mark.unit
def test_epub_output_path_uses_tome_or_main_stem(tmp_path: Path) -> None:
    main = tmp_path / "livre-ia" / "livre-ia.tex"
    assert epub.epub_output_path(tmp_path, main) == tmp_path / "epub" / "livre-ia.epub"
    assert epub.epub_output_path(tmp_path, main, tome="tome-2") == tmp_path / "epub" / "tome-2.epub"
    # Un « / » dans le titre créait un sous-dossier dans epub/.
    titled = epub.epub_output_path(tmp_path, main, title="Fibre optique — BUT2 ESE / AII")
    assert titled == tmp_path / "epub" / "Fibre optique — BUT2 ESE AII.epub"


@pytest.mark.unit
def test_prepare_build_tree_copies_sources_resolving_symlinks(tmp_path: Path) -> None:
    project = tmp_path / "livre"
    (project / "chapitres").mkdir(parents=True)
    (project / "livre.tex").write_text("main")
    (project / "chapitres" / "ch1.tex").write_text("ch1")
    (project / "livre.pdf").write_text("pdf")
    (project / "livre.aux").write_text("aux")
    (project / "build").mkdir()
    (tmp_path / "commun.sty").write_text("style")
    # liens RELATIFS, comme dans Mes_Livres (../_shared/livre-commun.sty)
    (project / "commun.sty").symlink_to(Path("..") / "commun.sty")
    (project / "mort.sty").symlink_to(Path("..") / "absent.sty")

    main_copy = epub.prepare_build_tree(project / "livre.tex", project / "build" / "epub" / "livre")

    root = main_copy.parent
    assert main_copy.read_text() == "main"
    assert (root / "chapitres" / "ch1.tex").read_text() == "ch1"
    assert (root / "commun.sty").read_text() == "style"
    assert not (root / "commun.sty").is_symlink()
    assert not (root / "livre.pdf").exists()
    assert not (root / "livre.aux").exists()
    assert not (root / "build").exists()
    assert not (root / "mort.sty").exists()


@pytest.mark.unit
def test_prepare_build_tree_links_tome_siblings(tmp_path: Path) -> None:
    """Un tome qui charge ``../latex_styles/x.sty`` doit le trouver depuis sa copie de travail."""
    project = tmp_path / "collection"
    (project / "latex_styles").mkdir(parents=True)
    (project / "latex_styles" / "x.sty").write_text("style")
    (project / "tome-01").mkdir()
    (project / "tome-01" / "t1.tex").write_text("t1")
    (project / "tome-02").mkdir()
    (project / "tome-02" / "t2.tex").write_text("t2")
    (project / ".git").mkdir()
    epub_dir = project / "build" / "epub"

    main_copy = epub.prepare_build_tree(project / "tome-01" / "t1.tex", epub_dir / "tome-01", link_siblings=True)

    assert (main_copy.parent / ".." / "latex_styles" / "x.sty").read_text() == "style"
    assert (epub_dir / "tome-02").is_symlink()  # ../tome-02/… aussi accessible
    assert not (epub_dir / ".git").exists()
    assert not (epub_dir / "build").exists()

    # Le tome suivant remplace le lien qui porte son nom par sa propre copie.
    second = epub.prepare_build_tree(project / "tome-02" / "t2.tex", epub_dir / "tome-02", link_siblings=True)
    assert not second.parent.is_symlink()
    assert second.read_text() == "t2"
    assert (project / "tome-02" / "t2.tex").read_text() == "t2"  # l'original est intact


@pytest.mark.unit
def test_prepare_build_tree_without_links_for_a_whole_book(tmp_path: Path) -> None:
    project = tmp_path / "livre"
    project.mkdir()
    (project / "livre.tex").write_text("main")
    (tmp_path / "autre_livre").mkdir()
    epub.prepare_build_tree(project / "livre.tex", project / "build" / "epub" / "livre")
    assert not (project / "build" / "epub" / "autre_livre").exists()


@pytest.mark.unit
def test_tex4ebook_command_and_env() -> None:
    cmd = epub.tex4ebook_command("livre.tex")
    assert cmd[:3] == ["tex4ebook", "-f", "epub3"]
    assert "-c" in cmd and cmd[cmd.index("-c") + 1] == epub.CFG_NAME
    assert cmd[-1] == "livre.tex"
    env = epub.tex4ebook_env({"PATH": "/usr/bin"})
    assert env["extra_mem_bot"] == env["extra_mem_top"] == epub.EXTRA_MEM
    assert env["PATH"] == "/usr/bin"


@pytest.mark.unit
def test_cfg_declares_mathml_namespace_option() -> None:
    assert r"\Preamble{xhtml,mathml,mathmlxmlns}" in epub.TEX4EBOOK_CFG
    assert r"\label@hyperref" in epub.TEX4EBOOK_CFG


# --- API ---------------------------------------------------------------------------


def _project(root: Path) -> Path:
    d = root / "demo"
    d.mkdir()
    (d / "book.toml").write_text('[project]\nname = "demo"\n\n[latex]\nmain = "main.tex"\n', encoding="utf-8")
    (d / "main.tex").write_text(r"\documentclass{book}\begin{document}x\end{document}", encoding="utf-8")
    return d


@pytest.mark.api
def test_api_compile_epub_returns_path_and_report(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    project = _project(tmp_path)
    calls = {}

    def fake_export(project_dir: Path, main: Path, **kwargs: object) -> epub.EpubResult:
        calls["main"] = main
        out = project_dir / "epub" / "main.epub"
        out.parent.mkdir()
        out.write_bytes(b"epub")
        report = epub.parse_epubcheck_json({"checker": {"nFatal": 0, "nError": 0, "nWarning": 1}, "messages": []})
        return epub.EpubResult(True, 12.5, 0, "fin", out, {"title": 1}, report)

    monkeypatch.setattr(epub, "export_epub", fake_export)
    monkeypatch.setattr(epub, "tex4ebook_available", lambda: True)
    client = TestClient(create_app(WebSettings(books_root=tmp_path)))
    r = client.post("/api/projects/demo/compile", json={"variant": "epub"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["success"] is True
    assert body["epub_path"] == "epub/main.epub"
    assert body["pdf_path"] is None
    assert body["epubcheck"]["warnings"] == 1
    assert body["epubcheck"]["valid"] is True
    assert calls["main"] == project / "main.tex"


@pytest.mark.api
def test_api_compile_epub_500_when_tex4ebook_missing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _project(tmp_path)
    monkeypatch.setattr(epub, "tex4ebook_available", lambda: False)
    client = TestClient(create_app(WebSettings(books_root=tmp_path)))
    r = client.post("/api/projects/demo/compile", json={"variant": "epub"})
    assert r.status_code == 500
    assert "tex4ebook" in r.json()["detail"]


@pytest.mark.api
def test_api_compile_rejects_unknown_variant(tmp_path: Path) -> None:
    _project(tmp_path)
    client = TestClient(create_app(WebSettings(books_root=tmp_path)))
    r = client.post("/api/projects/demo/compile", json={"variant": "mobi"})
    assert r.status_code == 400


# --- intégration réelle (tex4ebook installé) ------------------------------------------


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(not epub.tex4ebook_available(), reason="tex4ebook absent")
def test_export_epub_end_to_end(tmp_path: Path) -> None:
    project = tmp_path / "livre"
    project.mkdir()
    main = project / "livre.tex"
    main.write_text(
        "\\documentclass{book}\n\\usepackage{amsmath}\n\\title{Test}\n\\begin{document}\n"
        "\\chapter{A}\nFormule $x_{\\text{in}} < 2$.\n\\end{document}\n",
        encoding="utf-8",
    )
    jar = epub.find_epubcheck(Path(os.environ.get("BOOKAI_BOOKS_ROOT", Path.home() / "Mes_Livres")))
    result = epub.export_epub(project, main, epubcheck_jar=jar, timeout=300)
    assert result.success, result.log_tail
    assert result.epub_path == project / "epub" / "livre.epub"
    assert result.epub_path.is_file()
    assert not (project / "livre.4ct").exists()  # dossier source laissé propre
    if jar is not None:
        assert result.report is not None and result.report.valid, result.report


@pytest.mark.api
def test_api_compile_chapter_does_not_accept_epub(tmp_path: Path) -> None:
    """L'EPUB porte sur le livre entier : la préview de chapitre le refuse."""
    _project(tmp_path)
    client = TestClient(create_app(WebSettings(books_root=tmp_path)))
    r = client.post("/api/projects/demo/compile-chapter", json={"chapter": "main.tex", "variant": "epub"})
    assert r.status_code in (400, 500)  # 500 si latexmk absent sur la machine de test
    assert r.status_code != 200


# --- CLI : bookai export epub ----------------------------------------------------------


@pytest.mark.unit
def test_find_epubcheck_for_project_walks_up_to_shared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("BOOKAI_EPUBCHECK_JAR", raising=False)
    jar = tmp_path / "_shared" / "epub" / "epubcheck" / "epubcheck.jar"
    jar.parent.mkdir(parents=True)
    jar.write_text("jar")
    nested = tmp_path / "Pedagogie" / "fascicule"
    nested.mkdir(parents=True)
    assert epub.find_epubcheck_for_project(nested) == jar


@pytest.mark.unit
def test_cli_export_epub_reports_result(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from typer.testing import CliRunner

    from bookai.cli import app

    project = _project(tmp_path)

    def fake_export(project_dir: Path, main: Path, **kwargs: object) -> epub.EpubResult:
        out = project_dir / "epub" / "main.epub"
        report = epub.parse_epubcheck_json(
            {
                "checker": {"nFatal": 0, "nError": 1, "nWarning": 0},
                "messages": [{"ID": "RSC-005", "severity": "ERROR", "message": "div interdit", "locations": []}],
            }
        )
        return epub.EpubResult(False, 3.0, 1, "log", out, {}, report)

    monkeypatch.setattr(epub, "export_epub", fake_export)
    monkeypatch.setattr(epub, "tex4ebook_available", lambda: True)
    monkeypatch.chdir(project)
    result = CliRunner().invoke(app, ["export", "epub"])
    assert result.exit_code == 2, result.output
    assert "main.epub" in result.output
    assert "1 erreur" in result.output
    assert "RSC-005" in result.output


@pytest.mark.unit
def test_cli_export_epub_passes_project_env_and_finds_volume_main(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    from bookai.cli import app

    project = tmp_path / "coll"
    (project / "tome-9").mkdir(parents=True)
    (project / "book.toml").write_text(
        '[project]\nname = "Ma collection"\n[structure]\nmode = "multi-volume"\n'
        'volumes = [{ dir = "tome-9", volume = 9 }]\n[latex]\nmain = "livre.tex"\ntexinputs = ["."]\n',
        encoding="utf-8",
    )
    (project / "tome-9" / "cours.tex").write_text("\\documentclass{book}\\title{Neuf}", encoding="utf-8")
    seen: dict[str, object] = {}

    def fake_export(project_dir: Path, main: Path, **kwargs: object) -> epub.EpubResult:
        seen.update(kwargs, main=main)
        return epub.EpubResult(True, 1.0, 0, "", project_dir / "epub" / "x.epub", {}, None)

    monkeypatch.setattr(epub, "export_epub", fake_export)
    monkeypatch.setattr(epub, "tex4ebook_available", lambda: True)
    monkeypatch.chdir(project)
    result = CliRunner().invoke(app, ["export", "epub", "tome-9"])
    assert seen["main"] == project / "tome-9" / "cours.tex", result.output
    base_env = seen["base_env"]
    assert isinstance(base_env, dict) and str(project) in base_env["TEXINPUTS"]
    assert seen["title"] == "Neuf – Ma collection – Tome 9"
    assert (project / "tome-9" / "livre-serie.tex").is_file()


@pytest.mark.api
def test_api_serves_epub_file_as_binary(tmp_path: Path) -> None:
    project = _project(tmp_path)
    (project / "epub").mkdir()
    (project / "epub" / "main.epub").write_bytes(b"PK\x03\x04epub")
    client = TestClient(create_app(WebSettings(books_root=tmp_path)))
    r = client.get("/api/projects/demo/files/epub/main.epub/raw")
    assert r.status_code == 200
    assert r.content == b"PK\x03\x04epub"
    assert r.headers["content-type"].startswith("application/epub+zip")


# --- Analyse rapide du journal LaTeX par make4ht ---------------------------------------


@pytest.mark.unit
def test_build_file_written_next_to_main(tmp_path: Path) -> None:
    epub.install_build_file(tmp_path, "livre")
    content = (tmp_path / "livre.mk4").read_text(encoding="utf-8")
    assert "Make.testlogfile" in content


@pytest.mark.unit
def test_build_file_appended_to_project_build_file(tmp_path: Path) -> None:
    (tmp_path / "livre.mk4").write_text('Make:match("html$", "tidy")\n', encoding="utf-8")
    epub.install_build_file(tmp_path, "livre")
    content = (tmp_path / "livre.mk4").read_text(encoding="utf-8")
    assert content.startswith('Make:match("html$", "tidy")')
    assert "Make.testlogfile" in content


_LUA_HARNESS = r"""
Make = {}
logging = {new = function() return {warning = print, error = print, status = print, info = print} end}
package.preload["mkutils"] = function()
  return {file_in_builddir = function(name) return name end}
end
package.preload["make4ht-errorlogparser"] = function()
  return {parse = function() return {} end, get_missing_4ht_files = function() return {} end}
end
dofile(arg[1])
local t = os.clock()
local status = Make.testlogfile({input = arg[2], interaction = "batchmode"})
io.write(status, " ", string.format("%.2f", os.clock() - t))
"""


@pytest.mark.integration
@pytest.mark.skipif(shutil.which("texlua") is None, reason="texlua absent")
@pytest.mark.parametrize(
    ("ending", "expected"),
    [("Output written on livre.dvi (1219 pages).\n", "0"), ("! Emergency stop.\n", "1")],
)
def test_fast_logcheck_is_linear_and_detects_fatal_errors(tmp_path: Path, ending: str, expected: str) -> None:
    """Le motif « [^:]+:%d+:.+ » de make4ht est quadratique : 30 min sur un journal de 2 Mo."""
    epub.install_build_file(tmp_path, "livre")
    (tmp_path / "harness.lua").write_text(_LUA_HARNESS, encoding="utf-8")
    line = "Overfull \\hbox (12.3pt too wide) in paragraph at lines 10--12 [] \\T1/lmr/m/n/10 texte sans deux-points\n"
    (tmp_path / "livre.log").write_text(line * 20_000 + ending, encoding="utf-8")
    out = subprocess.run(
        ["texlua", "harness.lua", "livre.mk4", "livre"], cwd=tmp_path, capture_output=True, text=True, check=True
    ).stdout.split()
    assert out[-2] == expected
    assert float(out[-1]) < 2.0


@pytest.mark.unit
def test_postfix_epub_adds_ereader_css_once(tmp_path: Path) -> None:
    """Kobo : body limité à 80ch et SVG en points débordaient de l'écran."""
    css = "body{ margin:1em auto; max-width:80ch; padding:0 .62em; }\n"
    src = _make_epub(tmp_path / "in.epub", {"OEBPS/ch1.xhtml": _xhtml("<p>x</p>"), "OEBPS/livre.css": css})
    once = tmp_path / "once.epub"
    stats = postfix_epub(src, once)
    assert stats["css"] == 1
    twice = tmp_path / "twice.epub"
    assert postfix_epub(once, twice)["css"] == 0  # idempotent : un EPUB déjà corrigé reste tel quel
    with zipfile.ZipFile(twice) as z:
        text = z.read("OEBPS/livre.css").decode()
    assert text.startswith(css)
    assert text.count(epub_postfix.EREADER_CSS_MARK) == 1
    assert "max-width:none" in text.replace(" ", "")
    assert "img,svg{max-width:100%;height:auto;}" in text.replace(" ", "").replace("\n", "")


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(not epub.tex4ebook_available(), reason="tex4ebook absent")
def test_export_epub_tikz_line_break_with_colortbl(tmp_path: Path) -> None:
    """tex4ht bouclait (TeX capacity exceeded) : « \\\\ » dans un nœud TikZ avec xcolor[table],
    et \\color dans un dessin TikZ imbriqué (pgfsys-dvisvgm)."""
    project = tmp_path / "fascicule"
    project.mkdir()
    main = project / "livre.tex"
    main.write_text(
        "\\documentclass{article}\n\\usepackage[T1]{fontenc}\n\\usepackage[table]{xcolor}\n\\usepackage{tikz}\n"
        "\\begin{document}\nTexte.\n\\begin{tikzpicture}\n"
        "\\node[draw,align=center] {\\textbf{Problème}\\\\{\\scriptsize aire}};\n"
        "\\end{tikzpicture}\nEn ligne \\tikz\\node[align=center] {idéal\\\\$m$};.\n"
        "\\begin{tikzpicture}\\node {\\tikz\\node[font=\\color{white}]{!}; Arrêt};\\end{tikzpicture}\n"
        "\\end{document}\n",
        encoding="utf-8",
    )
    result = epub.export_epub(project, main, timeout=300)
    assert result.success, result.log_tail
    assert "capacity exceeded" not in result.log_tail
    # Chaque dessin a son image : dvisvgm refusait un SVG aux groupes <g> mal fermés.
    assert result.epub_path is not None
    with zipfile.ZipFile(result.epub_path) as z:
        names = {Path(n).name for n in z.namelist()}
        pages = "".join(z.read(n).decode() for n in z.namelist() if n.endswith(".xhtml"))
    images = set(re.findall(r"src=['\"]([^'\"]+\.svg)", pages))
    assert images
    assert images <= names, images - names


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(not epub.tex4ebook_available(), reason="tex4ebook absent")
def test_export_epub_amsmath_alignments_with_colortbl(tmp_path: Path) -> None:
    """xcolor[table] + aligned, align*, cases, pmatrix : tex4ht bouclait sur \\everycr."""
    project = tmp_path / "cours"
    project.mkdir()
    main = project / "livre.tex"
    main.write_text(
        "\\documentclass{article}\n\\usepackage[T1]{fontenc}\n\\usepackage[table]{xcolor}\n"
        "\\usepackage{amsmath}\n\\begin{document}\n"
        "\\[\\begin{aligned} A &= 1 \\\\ B &= 2 \\end{aligned}\\]\n"
        "\\begin{align*} C &= 3 \\\\ D &= 4 \\end{align*}\n"
        "\\[ f = \\begin{cases} 0 & x<0 \\\\ 1 & x \\geq 0 \\end{cases}"
        " \\quad \\begin{pmatrix} 1 & 2 \\\\ 3 & 4 \\end{pmatrix} \\]\n\\end{document}\n",
        encoding="utf-8",
    )
    result = epub.export_epub(project, main, timeout=300)
    assert result.success, result.log_tail
    assert "capacity exceeded" not in result.log_tail


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(not epub.tex4ebook_available(), reason="tex4ebook absent")
def test_export_epub_underline_in_caption_with_hyperref(tmp_path: Path) -> None:
    """hyperref + \\underline ou V_{\\max} dans une légende : « Undefined control sequence » au \\label."""
    project = tmp_path / "cours"
    project.mkdir()
    main = project / "livre.tex"
    main.write_text(
        "\\documentclass{article}\n\\usepackage[T1]{fontenc}\n\\usepackage[french]{babel}\n\\usepackage{hyperref}\n"
        "\\begin{document}\n\\begin{figure}\\centering X\n\\caption{Impédance $\\underline{Z}=R$.}\\label{fig:z}\n"
        "\\end{figure}\n\\begin{figure}\\centering Y\n\\caption{Crête $V_{\\max}=17$.}\\label{fig:v}\n"
        "\\end{figure}\n\\begin{table}Z\\caption{Couleurs (noir, rouge\\dots{} blanc) : code.}\\label{tab:c}\n"
        "\\end{table}\n"
        "Voir~\\ref{fig:z}.\n\\end{document}\n",
        encoding="utf-8",
    )
    result = epub.export_epub(project, main, timeout=300)
    assert result.success, result.log_tail
    assert result.epub_path is not None
    with zipfile.ZipFile(result.epub_path) as z:
        pages = "".join(z.read(n).decode() for n in z.namelist() if n.endswith(".xhtml"))
    assert "mml-underline" in pages


@pytest.mark.unit
def test_postfix_epub_sets_title_and_series_metadata(tmp_path: Path) -> None:
    """Kobo affichait « Unnamed » : titre complet et série (EPUB 3 + calibre) dans l'OPF."""
    src = tmp_path / "in.epub"
    with zipfile.ZipFile(src, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr(
            "OEBPS/content.opf",
            "<package><metadata xmlns:dc='http://purl.org/dc/elements/1.1/'>"
            "<dc:title id='t'>Unnamed</dc:title></metadata></package>",
        )
        z.writestr(
            "OEBPS/ch1.xhtml",
            XHTML_HEAD.replace("<title></title>", "<title>Unnamed</title>") + "<p>x</p></body></html>",
        )
    title = "Chaînes de Markov – Penser l'IA en matériel – Tome 9"
    once = tmp_path / "once.epub"
    stats = postfix_epub(src, once, title=title, series=("Penser l'IA en matériel", "9"))
    assert stats["metadata"] == 1
    twice = tmp_path / "twice.epub"
    postfix_epub(once, twice, title=title, series=("Penser l'IA en matériel", "9"))
    with zipfile.ZipFile(twice) as z:
        opf = z.read("OEBPS/content.opf").decode()
        page = z.read("OEBPS/ch1.xhtml").decode()
    assert "<dc:title id='t'>Chaînes de Markov – Penser l&#x27;IA en matériel – Tome 9</dc:title>" in opf
    assert opf.count("belongs-to-collection") == 1  # idempotent
    assert 'property="group-position">9<' in opf
    assert '<meta name="calibre:series" content="Penser l&#x27;IA en matériel"/>' in opf
    assert '<meta name="calibre:series_index" content="9"/>' in opf
    assert "Unnamed" not in page
    kept = tmp_path / "kept.epub"
    postfix_epub(twice, kept)  # post-correction sans série : la série posée reste
    with zipfile.ZipFile(kept) as z:
        assert "calibre:series_index" in z.read("OEBPS/content.opf").decode()


@pytest.mark.unit
def test_book_metadata_for_a_collection_volume(tmp_path: Path) -> None:
    (tmp_path / "book.toml").write_text(
        '[project]\nname = "Radio et transmission"\n[structure]\nmode = "multi-volume"\nvolumes = ["tome-2"]\n'
        '[latex]\nmain = "tome-2/livre.tex"\n',
        encoding="utf-8",
    )
    (tmp_path / "tome-2").mkdir()
    main = tmp_path / "tome-2" / "livre.tex"
    main.write_text("\\LivreMakeTitle{Radio numérique}{x}{a}{b}", encoding="utf-8")
    assert epub.book_metadata(tmp_path, main, None) == (
        "Radio numérique – Radio et transmission – Tome 2",
        ("Radio et transmission", "2"),
    )
    assert epub.book_metadata(tmp_path / "absent", main, "Titre") == ("Titre", None)


@pytest.mark.unit
def test_bare_text_in_math_is_wrapped() -> None:
    """tex4ht laissait du texte nu dans une formule (« <math>32</math> », « <mrow> U = … »)."""
    m = "<math display='inline' xmlns='http://www.w3.org/1998/Math/MathML'>"
    assert epub_postfix.wrap_bare_math(f"de {m}\n     32</math> bits") == (f"de {m}<mn>32</mn></math> bits", 1)
    fixed, n = epub_postfix.wrap_bare_math(
        f"{m}<mrow> U = <mstyle class='text'><mtext>brut</mtext></mstyle>× 5</mrow></math>"
    )
    assert n == 2
    assert "<mi>U</mi><mo>=</mo><mstyle class='text'><mtext>brut</mtext></mstyle><mo>×</mo><mn>5</mn>" in fixed
    kept = f"{m}<mn>2</mn><mspace width='1em'/></math>"
    assert epub_postfix.wrap_bare_math(kept) == (kept, 0)
    assert epub_postfix.wrap_bare_math(f"{m}<mrow>a &lt; 2</mrow></math>")[0] == (
        f"{m}<mrow><mi>a</mi><mo>&lt;</mo><mn>2</mn></mrow></math>"
    )


@pytest.mark.unit
def test_epub_source_prefers_epub_main_for_the_book(tmp_path: Path) -> None:
    """Fascicule qui assemble des PDF : l'EPUB part d'une source en texte ([latex] epub_main)."""
    (tmp_path / "book.toml").write_text(
        '[project]\nname = "x"\n[latex]\nmain = "complet.tex"\nepub_main = "complet_texte.tex"\n', encoding="utf-8"
    )
    for name in ("complet.tex", "complet_texte.tex", "cours.tex"):
        (tmp_path / name).write_text("x", encoding="utf-8")
    from bookai.config import load_book_toml

    cfg = load_book_toml(tmp_path / "book.toml")
    assert epub.epub_source(tmp_path, cfg, tmp_path / "complet.tex") == tmp_path / "complet_texte.tex"
    assert epub.epub_source(tmp_path, cfg, tmp_path / "cours.tex") == tmp_path / "cours.tex"
    cfg.latex.epub_main = "absent.tex"
    assert epub.epub_source(tmp_path, cfg, tmp_path / "complet.tex") == tmp_path / "complet.tex"


@pytest.mark.unit
def test_tex4ebook_cfg_loads_book_epub_settings() -> None:
    assert "\\InputIfFileExists{livre-epub.cfg}" in epub.TEX4EBOOK_CFG


@pytest.mark.unit
def test_tex4ebook_cfg_uses_hline_for_booktabs_rules_in_longtable() -> None:
    # Les filets de booktabs dans un longtable cassent tex4ht (Misplaced \noalign) : les lignes
    # d'en-tête et de pied perdent leur numéro de table et leurs identifiants se répètent.
    # Même panne avec \addlinespace avant un \multicolumn : vidé. \par, lui, ne doit pas être
    # vidé (tex4ht boucle ensuite sur \clearpage).
    hook = epub.TEX4EBOOK_CFG.split("\\AddToHook{env/longtable/begin}{", 1)[1].split("}}", 1)[0]
    assert "\\let\\toprule\\hline\\let\\midrule\\hline\\let\\bottomrule\\hline" in hook
    assert "\\def\\addlinespace{" in hook
    assert "\\par" not in hook


@pytest.mark.unit
def test_html_span_inside_math_becomes_mtext() -> None:
    m = "<math display='inline' xmlns='http://www.w3.org/1998/Math/MathML'>"
    fixed, _ = epub_postfix.wrap_bare_math(
        f"{m}<mrow><mi>x</mi><span class='ec-lmtt-10'>brut</span>"
        f"<mtext><span class='ui'>OK</span></mtext></mrow></math>"
    )
    assert fixed == f"{m}<mrow><mi>x</mi><mtext>brut</mtext><mtext>OK</mtext></mrow></math>"
    fixed, _ = epub_postfix.wrap_bare_math(f"{m}<mrow><span class='x'><mi>a</mi> = </span></mrow></math>")
    assert fixed == f"{m}<mrow><mi>a</mi><mo>=</mo></mrow></math>"


@pytest.mark.unit
def test_tex4ebook_cfg_replaces_braket_mathinner() -> None:
    # \bra{k}_B : tex4ht ne sait pas indicer un \mathinner (msub vide, formule ouverte)
    cfg = epub.TEX4EBOOK_CFG
    assert "\\IfPackageLoadedTF{braket}" in cfg
    assert "\\renewcommand\\bra[1]{{\\langle #1|}}" in cfg
    # avant les réglages propres au livre, qui peuvent encore les redéfinir
    assert cfg.index("IfPackageLoadedTF{braket}") < cfg.index("livre-epub.cfg}")


@pytest.mark.unit
def test_postfix_unwraps_mtext_inside_mo() -> None:
    # \mathbin{\text{div}} : tex4ht met un <mtext> dans un <mo>, interdit en MathML
    text = "<mo class='MathClass-bin' stretchy='false'><mtext>div</mtext></mo>"
    assert epub_postfix.unwrap_mtext_in_mo(text) == ("<mo class='MathClass-bin' stretchy='false'>div</mo>", 1)
    kept = "<mo>+</mo><mtext>div</mtext>"
    assert epub_postfix.unwrap_mtext_in_mo(kept) == (kept, 0)


@pytest.mark.unit
def test_postfix_puts_a_stray_multicolumn_back_in_its_cell() -> None:
    # \multicolumn{8} : tex4ht ferme la cellule (colspan faux) et laisse le contenu hors de <td>
    table = (
        "<table class='tabular' id='TBL-1'><colgroup id='TBL-1-1g'>"
        + "".join(f"<col id='TBL-1-{i}' />" for i in range(1, 10))
        + "</colgroup>\n<tr id='TBL-1-1-'><td class='td01' id='TBL-1-1-1'> </td>"
        "<td class='td11' colspan='6' id='TBL-1-1-2' style='text-align:center;'></td> "
        "<div class='multicolumn' style='text-align:center;'>Capacité</div> </tr>\n"
        "<tr id='TBL-1-2-'><td>a</td>" + "<td>0</td>" * 8 + "</tr></table>"
    )
    fixed, n = epub_postfix.fix_stray_multicolumn(table)
    assert n == 1
    assert (
        "<td class='td11' colspan='8' id='TBL-1-1-2' style='text-align:center;'>"
        "<div class='multicolumn' style='text-align:center;'>Capacité</div></td> </tr>" in fixed
    )
    assert epub_postfix.fix_stray_multicolumn(fixed) == (fixed, 0)
    # forme déjà sérialisée (cellule vide auto-fermante, guillemets doubles)
    closed = table.replace("style='text-align:center;'></td>", 'style="text-align:center;"/>')
    fixed, n = epub_postfix.fix_stray_multicolumn(closed)
    assert n == 1 and "colspan='8'" in fixed and "Capacité</div></td>" in fixed
