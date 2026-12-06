"""Rendu lisible du LaTeX d'un chapitre (lecture côte à côte) et API du document en deux colonnes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from bookai.translation.render import render

pytestmark = pytest.mark.unit


def test_headings_emphasis_and_escaping() -> None:
    html = render(r"\chapter{Understanding \emph{Threat} Models}\label{ch:x}")
    assert html == '<h2 class="tex-chapter">Understanding <em>Threat</em> Models</h2>'
    html = render(r"Use \texttt{candump -l} with \textbf{care} \& 50\% of \$5 <b>x</b> --- ok~now.")
    assert "<code>candump -l</code>" in html and "<strong>care</strong>" in html
    assert "&amp; 50% of $5 &lt;b&gt;x&lt;/b&gt; — ok\xa0now." in html
    assert render(r"\section*{Résumé}") == '<h3 class="tex-section">Résumé</h3>'


def test_paragraphs_lists_and_quotes() -> None:
    html = render("First para.\n\nSecond\npara.")
    assert html == "<p>First para.</p><p>Second para.</p>"
    html = render("\\begin{itemize}\n\\tightlist\n\\item\n  One \\emph{x}\n\\item Two\n\\end{itemize}")
    assert html == "<ul><li>One <em>x</em></li><li>Two</li></ul>"
    html = render("\\begin{enumerate}\n\\item A\n\\end{enumerate}")
    assert html == "<ol><li>A</li></ol>"
    html = render("\\begin{description}\n\\item[ECU] Control unit\n\\end{description}")
    assert html == "<dl><dt>ECU</dt><dd>Control unit</dd></dl>"
    assert render("\\begin{quote}\nWise.\n\\end{quote}") == "<blockquote><p>Wise.</p></blockquote>"


def test_unbalanced_fragments_are_tolerated() -> None:
    # une unité peut ouvrir une liste sans la fermer (ou l'inverse) : rien ne doit casser
    assert render("\\begin{itemize}\n\\item Open") == "<ul><li>Open</li></ul>"
    assert render("\\item Last\n\\end{itemize}") == "<ul><li>Last</li></ul>"
    assert render("Text with {unclosed group") == "<p>Text with unclosed group</p>"
    assert render("") == ""


def test_footnotes_links_refs_math_and_noise() -> None:
    html = render(
        r"See Figure~\ref{fig:a}.\footnote{A \emph{note}.} Visit \href{https://ex.org/a_b}{the site} "
        r"or \href{javascript:alert(1)}{bad}. \protect\phantomsection\label{x}{}Math \(x^2\) and $y$."
    )
    assert '<span class="tex-note">A <em>note</em>.</span>' in html
    assert 'Figure\xa0<span class="tex-ref">↗</span>' in html
    assert '<a href="https://ex.org/a_b" target="_blank" rel="noreferrer">the site</a>' in html
    assert "javascript" not in html and "bad" in html
    assert '<span class="tex-math">x^2</span>' in html and '<span class="tex-math">y</span>' in html
    assert "label" not in html and "phantomsection" not in html


def test_code_figures_tables_and_boxes() -> None:
    code = render("\\begin{codeblock}\n$ candump can0 <x>\n\\end{codeblock}")
    assert code == "<pre>$ candump can0 &lt;x&gt;</pre>"
    figure = render(
        "\\begin{figure}\n\\centering\n\\pandocbounded{\\includegraphics[width=0.5\\linewidth,alt={i}]"
        "{figures/ch01/01-a.png}}\n\\caption{Level 0 inputs}\\label{f}\n\\end{figure}",
        asset=lambda p: f"/files/{p}" if p.endswith(".png") else None,
    )
    assert figure == (
        '<figure><img src="/files/figures/ch01/01-a.png" alt="" loading="lazy">'
        "<figcaption>Level 0 inputs</figcaption></figure>"
    )
    missing = render("\\includegraphics{figures/x.pdf}", asset=lambda _p: None)
    assert missing == '<p><span class="tex-image">[image : x.pdf]</span></p>'
    table = render(
        "\\begin{longtable}[]{@{}ll@{}}\n\\caption{DREAD}\\tabularnewline\n\\toprule\\noalign{}\nA & B \\\\\n"
        "\\midrule\\noalign{}\n\\endfirsthead\n\\toprule\\noalign{}\nA & B \\\\\n\\midrule\\noalign{}\n\\endhead\n"
        "\\bottomrule\\noalign{}\n\\endlastfoot\nx \\& y & \\textbf{z} \\\\\n\\end{longtable}"
    )
    assert table == (
        "<table><caption>DREAD</caption><tr><td>A</td><td>B</td></tr>"
        "<tr><td>x &amp; y</td><td><strong>z</strong></td></tr></table>"
    )
    box = render("\\begin{encadre}[title={WARNING}]\n\nBe careful.\n\n\\end{encadre}")
    assert box == '<div class="tex-box"><div class="tex-box-title">WARNING</div><p>Be careful.</p></div>'
    assert render("\\BookaiVO{}Old text\\BookaiVOfin{}") == "<p>Old text</p>"


# ----------------------------------------------------------------------------- API : document en deux colonnes
@pytest.fixture
def client(tmp_path: Path) -> Any:
    from fastapi.testclient import TestClient

    from bookai.web.server import create_app
    from bookai.web.settings import WebSettings

    root = tmp_path / "livre"
    (root / "chapitres").mkdir(parents=True)
    (root / "figures").mkdir()
    (root / "figures" / "a.png").write_bytes(b"\x89PNG")
    (root / "book.toml").write_text('[project]\nname = "Car"\nlanguage = "en"\n\n[latex]\nmain = "livre.tex"\n')
    (root / "livre.tex").write_text(
        "\\documentclass{book}\n\\begin{document}\n\\include{chapitres/01}\n\\include{chapitres/02}\n\\end{document}\n"
    )
    (root / "chapitres" / "01.tex").write_text(
        "\\chapter{Threats}\\label{ch:t}\n\nFirst \\emph{one}.\n\n\\begin{codeblock}\n$ ls\n\\end{codeblock}\n\n"
        "\\includegraphics{figures/a.png}\n\nSecond.\n"
    )
    (root / "chapitres" / "02.tex").write_text("\\chapter{Buses}\n\nText.\n")
    return TestClient(create_app(WebSettings(books_root=tmp_path))), root


def test_api_document_rows_aligned_with_static_segments(client: Any) -> None:
    from bookai.translation.units import units_of
    from bookai.translation.workspace import Workspace

    client, root = client
    r = client.get("/api/projects/livre/translation/document", params={"file": "chapitres/01.tex", "lang": "fr"})
    assert r.status_code == 200, r.text
    d = r.json()
    kinds = [row["kind"] for row in d["rows"]]
    # code et image seule (sans texte à traduire) : une ligne commune aux deux colonnes
    assert kinds == ["unit", "unit", "static", "unit"]
    first = d["rows"][0]
    assert first["source_html"] == '<h2 class="tex-chapter">Threats</h2>' and first["translation_html"] is None
    assert first["status"] is None and first["key"]
    assert d["rows"][2]["html"].startswith("<pre>$ ls</pre>")
    assert '<img src="/api/projects/livre/files/figures/a.png/raw"' in d["rows"][2]["html"]
    assert (d["previous"], d["next"]) == (None, "chapitres/02.tex")  # fichiers qui ont du texte à traduire
    assert d["title"] == "Threats"

    # une traduction enregistrée apparaît rendue dans la colonne de droite
    ws = Workspace(root, "fr")
    unit = units_of((root / "chapitres/01.tex").read_text())[1]
    ws.record("chapitres/01.tex", unit.key, "Premier \\emph{un}.", "ia", "claude-fable-5-2")
    row = client.get("/api/projects/livre/translation/document", params={"file": "chapitres/01.tex"}).json()["rows"][1]
    assert row["translation_html"] == "<p>Premier <em>un</em>.</p>"
    assert (row["status"], row["model"], row["translation"]) == ("ia", "claude-fable-5-2", "Premier \\emph{un}.")
    assert client.get("/api/projects/livre/translation/document", params={"file": "../x.tex"}).status_code == 404
