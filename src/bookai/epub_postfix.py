"""Post-correction d'un EPUB 3 produit par tex4ebook.

Corrige des défauts connus de tex4ht/make4ht (TeX Live 2026), constatés sur les
livres de ~/Mes_Livres et validés avec EPUBCheck :

- ``rowlines=""`` vide sur ``<mtable>`` (filtre mathmlfixes de make4ht) ;
- ``<title>`` vide (livres sans ``\\maketitle``) : rempli avec le ``dc:title`` ;
- ``<figcaption>`` au milieu de son ``<figure>`` (légende au-dessus d'un tableau,
  listing légendé) : HTML impose premier ou dernier enfant -> remontée en tête ;
- ``<figcaption>`` orpheline, hors ``<figure>`` -> ``<div class="figcaption">`` ;
- attribut HTML 4 ``rules`` sur ``<table>`` (tableaux à filets) : supprimé ;
- lien vers un fichier local absent de l'EPUB (PDF d'un article cité) : supprimé,
  avec le séparateur « ; » qui le précède ;
- lien vers une ancre inexistante (renvoi biblatex « cf. p. N » dont tex4ht a
  composé l'ancre ``id1__id2``) : réparé vers ``id1`` si elle existe, sinon retiré ;
- lien imbriqué dans un lien (``\\hyperref`` contenant ``\\pageref``) : le lien
  intérieur est retiré, son texte conservé ;
- enfants autres que ``<li>`` dans ``<ol>``/``<ul>`` (liste des figures composée en
  ``<span>`` séparés par ``<br>``) : ``<br>`` supprimés, le reste enveloppé dans ``<li>`` ;
- attributs MathML 4 ``intent`` (siunitx) et ``stretchy`` hors ``<mo>`` (tex4ht le
  pose sur ``<mtext>``) : refusés par le schéma MathML 3 d'EPUBCheck, supprimés ;
- propriété ``mathml`` du manifeste OPF déclarée sur un fichier sans formule (ou
  absente d'un fichier qui en contient) : recalculée ;
- ``<dc:creator>`` vide (livre sans auteur déclaré) : supprimé.
- feuille de style pensée pour un navigateur (``body`` limité à ``80ch``, SVG de largeur fixe
  en points, lignes insécables) : complétée par des règles pour liseuse (Kobo…).
"""

from __future__ import annotations

import posixpath
import re
import zipfile
from collections.abc import Callable
from html import escape
from pathlib import Path
from typing import cast
from urllib.parse import unquote
from xml.dom import minidom
from xml.parsers.expat import ExpatError

XHTML_NS = "http://www.w3.org/1999/xhtml"
_EXTERNAL = ("#", "http:", "https:", "mailto:", "data:")
_HAS_MATH = re.compile(r"<(?:\w+:)?math\b")


def _element_children(node: minidom.Element) -> list[minidom.Element]:
    return [c for c in node.childNodes if c.nodeType == c.ELEMENT_NODE]


def _parent(node: minidom.Node) -> minidom.Element:
    """Parent d'un nœud du corps XHTML (toujours un élément ici)."""
    parent = node.parentNode
    assert parent is not None, "nœud détaché du document"
    return cast(minidom.Element, parent)


def _unwrap(node: minidom.Element) -> None:
    """Remplace un élément par son contenu."""
    parent = _parent(node)
    while node.firstChild is not None:
        parent.insertBefore(cast(minidom.Element, node.firstChild), node)
    parent.removeChild(node)


def _fix_figures(dom: minidom.Document) -> int:
    n = 0
    for fig in dom.getElementsByTagNameNS(XHTML_NS, "figure"):
        kids = _element_children(fig)
        caps = [k for k in kids if k.localName == "figcaption"]
        if len(caps) != 1 or kids[0] is caps[0] or kids[-1] is caps[0]:
            continue
        fig.removeChild(caps[0])
        fig.insertBefore(caps[0], fig.firstChild)
        n += 1
    for cap in list(dom.getElementsByTagNameNS(XHTML_NS, "figcaption")):
        if _parent(cap).localName == "figure":
            continue
        div = dom.createElementNS(XHTML_NS, "div")
        for name, value in cap.attributes.items():
            div.setAttribute(name, value)
        div.setAttribute("class", ("figcaption " + cap.getAttribute("class")).strip())
        while cap.firstChild:
            div.appendChild(cap.firstChild)
        _parent(cap).replaceChild(div, cap)
        n += 1
    for table in dom.getElementsByTagNameNS(XHTML_NS, "table"):
        if table.hasAttribute("rules"):
            table.removeAttribute("rules")
            n += 1
    return n


def _fix_lists(dom: minidom.Document) -> int:
    """Dans ``<ol>``/``<ul>``, supprime les ``<br>`` et enveloppe les autres contenus dans ``<li>``."""
    n = 0
    lists = [*dom.getElementsByTagNameNS(XHTML_NS, "ol"), *dom.getElementsByTagNameNS(XHTML_NS, "ul")]
    for lst in lists:
        item: minidom.Element | None = None
        for child in list(lst.childNodes):
            if child.nodeType == child.ELEMENT_NODE:
                if child.localName in ("li", "script", "template", "br"):
                    item = None  # un <br> sépare deux entrées
                    if child.localName == "br":
                        lst.removeChild(child)
                        n += 1
                    continue
            elif child.nodeType != child.TEXT_NODE or not child.data.strip():
                continue
            if item is None:
                item = dom.createElementNS(XHTML_NS, "li")
                lst.insertBefore(item, child)
                n += 1
            item.appendChild(lst.removeChild(child))
    return n


def _fix_links(dom: minidom.Document, exists: Callable[[str], bool], anchor_ok: Callable[[str], bool]) -> int:
    n = 0
    for a in list(dom.getElementsByTagNameNS(XHTML_NS, "a")):
        target = a.getAttribute("href").split("#")[0]
        if target and not target.startswith(_EXTERNAL) and not exists(target):
            prev = a.previousSibling
            if prev is not None and prev.nodeType == prev.TEXT_NODE:
                prev.data = re.sub(r"\s*;\s*$", "", prev.data)
            _parent(a).removeChild(a)
            n += 1
    for a in list(dom.getElementsByTagNameNS(XHTML_NS, "a")):
        href = a.getAttribute("href")
        if "#" not in href or href.startswith(("http:", "https:", "mailto:")) or anchor_ok(href):
            continue
        target, frag = href.split("#", 1)
        first = f"{target}#{frag.split('__')[0]}"
        if "__" in frag and anchor_ok(first):
            a.setAttribute("href", first)
        else:
            _unwrap(a)
        n += 1
    for a in list(dom.getElementsByTagNameNS(XHTML_NS, "a")):
        parent = a.parentNode
        while parent is not None and parent.nodeType == parent.ELEMENT_NODE:
            if parent.localName == "a":
                _unwrap(a)
                n += 1
                break
            parent = parent.parentNode
    return n


def fix_xhtml(
    text: str,
    exists: Callable[[str], bool] = lambda href: True,
    anchor_ok: Callable[[str], bool] = lambda href: True,
) -> tuple[str, int]:
    """Corrections structurelles d'un fichier XHTML. Retourne (texte, nb de corrections).

    ``exists(href)`` dit si un fichier local visé existe dans l'EPUB ;
    ``anchor_ok(href)`` si l'ancre visée existe. Un XML invalide est rendu tel quel.
    """
    m = re.match(r"\s*(<\?xml[^>]*\?>\s*)?(<!DOCTYPE[^>]*>)", text)
    doctype = m.group(2) if m else ""
    try:
        dom = minidom.parseString(text.encode("utf-8"))
    except ExpatError:
        return text, 0
    n = _fix_figures(dom) + _fix_lists(dom) + _fix_links(dom, exists, anchor_ok)
    if n == 0:
        return text, 0
    root = dom.documentElement
    assert root is not None
    out = root.toxml()
    return (f"{doctype}\n" if doctype else "") + out, n


EREADER_CSS_MARK = "/* bookai : liseuses */"
# tex4ht compose pour un navigateur. Sur une liseuse (moteur Adobe de la Kobo notamment),
# « max-width:80ch » et les SVG de 400 pt de large font déborder le texte de l'écran.
EREADER_CSS = f"""
{EREADER_CSS_MARK}
body {{ max-width: none; margin: 0; padding: 0 0.3em; }}
img, svg {{ max-width: 100%; height: auto; }}
table {{ max-width: 100%; }}
div.lstlisting, pre {{ white-space: pre-wrap; overflow-wrap: break-word; word-wrap: break-word; }}
.obeylines-h, td.displaylines {{ white-space: normal; }}
"""


def _fix_css(text: str) -> tuple[str, int]:
    if EREADER_CSS_MARK in text:
        return text, 0
    return text.rstrip("\n") + "\n" + EREADER_CSS, 1


_SERIES_BLOCK = re.compile(
    r"""\s*<meta\b[^>]*(?:id="bookai-(?:series|set)"|refines="\#bookai-(?:series|set)"|name="calibre:series(?:_index)?")[^>]*"""
    r"""(?:/>|>[^<]*</meta>)"""
)


def set_metadata(
    opf: str, title: str | None, series: tuple[str, str] | None, collection: str | None = None
) -> tuple[str, int]:
    """Titre complet (``dc:title``) et série (EPUB 3 + calibre, lus par Kobo et Livres).

    ``collection`` : collection mère d'une sous-collection, déclarée en EPUB 3 comme ensemble
    (``collection-type`` « set », sans rang) ; calibre ne connaît que la série.
    """
    before = opf
    if title:
        opf = re.sub(
            r"(<dc:title\b[^>]*>)[^<]*(</dc:title>)",
            lambda m: m.group(1) + escape(title) + m.group(2),
            opf,
            count=1,
        )
    if series is not None:  # sans série connue, celle déjà posée reste
        opf = _SERIES_BLOCK.sub("", opf)
        name, position = escape(series[0]), escape(series[1])
        block = (
            (
                f'\n<meta property="belongs-to-collection" id="bookai-set">{escape(collection)}</meta>'
                '\n<meta refines="#bookai-set" property="collection-type">set</meta>'
                if collection
                else ""
            )
            + f'\n<meta property="belongs-to-collection" id="bookai-series">{name}</meta>'
            '\n<meta refines="#bookai-series" property="collection-type">series</meta>'
            f'\n<meta refines="#bookai-series" property="group-position">{position}</meta>'
            f'\n<meta name="calibre:series" content="{name}"/>'
            f'\n<meta name="calibre:series_index" content="{position}"/>\n'
        )
        opf = re.sub(r"\s*</metadata>", lambda _m: block + "</metadata>", opf, count=1)
    return opf, int(opf != before)


def postfix_epub(
    src: Path,
    dst: Path,
    *,
    title: str | None = None,
    series: tuple[str, str] | None = None,
    translation: tuple[str, str, list[str]] | None = None,
    collection: str | None = None,
) -> dict[str, int]:
    """Réécrit ``src`` corrigé dans ``dst``. Retourne les compteurs de corrections.

    ``title`` et ``series`` (nom, rang) : métadonnées du livre, sinon celles de tex4ebook.
    ``translation`` (langue, titre de l'original, modèles) : métadonnées d'une traduction.
    """
    stats = {"rowlines": 0, "title": 0, "structure": 0, "mathml": 0, "opf": 0, "css": 0, "metadata": 0}
    with zipfile.ZipFile(src) as zin:
        names = set(zin.namelist())
        opf = next(name for name in names if name.endswith(".opf"))
        m = re.search(r"<dc:title[^>]*>([^<]*)</dc:title>", zin.read(opf).decode("utf-8"))
        title = title or (m.group(1).strip() if m else "")
        texts = {name: zin.read(name).decode("utf-8") for name in names if name.endswith(".xhtml")}
        ids = {name: set(re.findall(r"""\bid=["']([^"']+)["']""", text)) for name, text in texts.items()}
        with_math = {name for name, text in texts.items() if _HAS_MATH.search(text)}
        with zipfile.ZipFile(dst, "w") as zout:
            # mimetype en premier, non compressé (exigence EPUB)
            zout.writestr(zipfile.ZipInfo("mimetype"), zin.read("mimetype"), compress_type=zipfile.ZIP_STORED)
            for info in zin.infolist():
                if info.filename == "mimetype":
                    continue
                data = zin.read(info.filename)
                if info.filename.endswith(".xhtml"):
                    data = _fix_file(info.filename, texts[info.filename], title, names, ids, stats).encode("utf-8")
                elif info.filename.endswith(".css"):
                    css, k = _fix_css(data.decode("utf-8"))
                    stats["css"] += k
                    data = css.encode("utf-8")
                elif info.filename == opf:
                    text, k = fix_opf(data.decode("utf-8"), posixpath.dirname(opf), with_math)
                    stats["opf"] += k
                    text, k = set_metadata(text, title, series, collection)
                    stats["metadata"] += k
                    if translation is not None:
                        text, k = set_translation_metadata(text, *translation)
                        stats["metadata"] += k
                    data = text.encode("utf-8")
                zout.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)
    return stats


def set_translation_metadata(opf: str, lang: str, source: str, models: list[str]) -> tuple[str, int]:
    """Langue de la traduction, titre de l'original (``dc:source``) et traducteur (rôle MARC ``trl``) :
    « Traduction assistée par IA »."""
    before = opf
    language = f"<dc:language>{escape(lang)}</dc:language>"
    if re.search(r"<dc:language\b[^>]*>[^<]*</dc:language>", opf):
        opf = re.sub(r"<dc:language\b[^>]*>[^<]*</dc:language>", language, opf, count=1)
    else:
        opf = opf.replace("</metadata>", language + "\n</metadata>", 1)
    opf = re.sub(r"\s*<dc:source\b[^>]*>[^<]*</dc:source>", "", opf)
    opf = re.sub(
        r"""\s*<(?:dc:contributor|meta)\b[^>]*(?:id="bookai-trl"|refines="\#bookai-trl")[^>]*>[^<]*</(?:dc:contributor|meta)>""",
        "",
        opf,
    )
    del models  # gardés dans book.toml ; la mention publiée ne les cite pas (décision 2026-12-08)
    who = "Traduction assistée par IA"
    block = (
        f"\n<dc:source>{escape(source)}</dc:source>"
        f'\n<dc:contributor id="bookai-trl">{escape(who)}</dc:contributor>'
        '\n<meta refines="#bookai-trl" property="role" scheme="marc:relators">trl</meta>'
    )
    opf = opf.replace("</metadata>", block + "</metadata>", 1)
    return opf, int(opf != before)


def fix_opf(text: str, base: str, with_math: set[str]) -> tuple[str, int]:
    """Recalcule la propriété ``mathml`` du manifeste et retire un ``<dc:creator>`` vide.

    ``base`` est le dossier de l'OPF dans l'archive, ``with_math`` les fichiers
    XHTML (chemins dans l'archive) qui contiennent du MathML.
    """
    n = 0

    def item(m: re.Match[str]) -> str:
        nonlocal n
        tag = m.group(0)
        href = re.search(r"""\bhref=(['"])(.*?)\1""", tag)
        if href is None or not href.group(2).endswith(".xhtml"):
            return tag
        props_m = re.search(r"""\sproperties=(['"])(.*?)\1""", tag)
        props = props_m.group(2).split() if props_m else []
        has_math = posixpath.normpath(posixpath.join(base, unquote(href.group(2)))) in with_math
        if has_math == ("mathml" in props):
            return tag
        n += 1
        props = [*props, "mathml"] if has_math else [p for p in props if p != "mathml"]
        attr = f" properties='{' '.join(props)}'" if props else ""
        if props_m:
            return tag[: props_m.start()] + attr + tag[props_m.end() :]
        end = -2 if tag.endswith("/>") else -1
        return tag[:end] + attr + tag[end:]

    text = re.sub(r"<item\b[^>]*>", item, text)
    text, k = re.subn(r"\s*<dc:creator\b[^>]*?(?:/>|>\s*</dc:creator>)", "", text)
    return text, n + k


_MATH_BLOCK = re.compile(r"<math\b[^>]*>.*?</math>", re.DOTALL)
_MATH_TOKEN_ELEMENTS = {"mi", "mn", "mo", "mtext", "ms", "annotation", "annotation-xml"}
_MATH_PIECE = re.compile(r"&#?\w+;|\d+(?:[.,]\d+)?|[^\W\d_]|\S")


def _tokenize_math_text(text: str) -> str:
    """« U = 5 » -> <mi>U</mi><mo>=</mo><mn>5</mn> (nombres, lettres, opérateurs)."""
    out = []
    for piece in _MATH_PIECE.findall(text):
        tag = "mn" if piece[0].isdigit() else "mi" if piece.isalpha() else "mo"
        out.append(f"<{tag}>{piece}</{tag}>")
    return "".join(out)


def _span_holds_math(parts: list[str], start: int) -> bool:
    """Le <span> ouvert en ``parts[start]`` contient-il des éléments MathML (alors il est retiré) ?"""
    depth = 0
    for part in parts[start:]:
        if part.startswith("<span"):
            depth += 1
        elif part.startswith("</span"):
            depth -= 1
            if depth == 0:
                return False
        elif part.startswith("<") and not part.startswith(("</", "<!--")):
            return True
    return False


def wrap_bare_math(text: str) -> tuple[str, int]:
    """Texte nu dans une formule (``<math>32</math>``, ``<mrow> U = …``) : refusé par le schéma
    MathML, enveloppé dans ``<mn>``, ``<mi>`` ou ``<mo>``."""
    count = 0

    def fix_block(block: re.Match[str]) -> str:
        nonlocal count
        parts = re.split(r"(<[^>]+>)", block.group(0))
        stack: list[str] = []

        def parent() -> str | None:
            # Un <span> retiré est transparent : le parent est l'élément MathML au-dessus.
            return next((name for name in reversed(stack) if name != "span-drop"), None)

        for i, part in enumerate(parts):
            if part.startswith("<"):
                name = re.match(r"</?([\w:-]+)", part)
                if name is None or part.startswith("<!--"):
                    continue
                closing = part.startswith("</")
                if name.group(1) == "span":
                    # HTML dans une formule (\texttt, \ui en mode math) : refusé par MathML.
                    count += 1
                    if closing:
                        kind = stack.pop() if stack else "span-drop"
                        parts[i] = "</mtext>" if kind == "mtext" else ""
                    elif parent() in _MATH_TOKEN_ELEMENTS or _span_holds_math(parts, i):
                        stack.append("span-drop")
                        parts[i] = ""
                    else:
                        stack.append("mtext")
                        parts[i] = "<mtext>"
                elif closing:
                    if stack:
                        stack.pop()
                elif not part.endswith("/>"):
                    stack.append(name.group(1))
            elif part.strip() and parent() not in _MATH_TOKEN_ELEMENTS:
                parts[i] = _tokenize_math_text(part)
                count += 1
        return "".join(parts)

    fixed = _MATH_BLOCK.sub(fix_block, text)
    return fixed, count


def _fix_mathml_attrs(text: str) -> tuple[str, int]:
    """Retire ``intent`` (MathML 4) et ``stretchy`` hors ``<mo>`` des balises MathML."""
    n = 0

    def tag(m: re.Match[str]) -> str:
        nonlocal n
        drop = r"intent" if m.group(1) == "mo" else r"(?:intent|stretchy)"
        out, k = re.subn(rf"""\s{drop}=(['"]).*?\1""", "", m.group(0))
        n += k
        return out

    text = re.sub(r"<(m[a-z]*)\b[^<>]*\b(?:intent|stretchy)=[^<>]*>", tag, text)
    return text, n


_MTEXT_IN_MO = re.compile(r"(<mo\b[^<>]*>)\s*<mtext\b[^<>]*>([^<]*)</mtext>\s*(</mo>)")


def unwrap_mtext_in_mo(text: str) -> tuple[str, int]:
    """``<mo><mtext>div</mtext></mo>`` (``\\mathbin{\\text{div}}``) → ``<mo>div</mo>`` : un ``<mo>``
    ne contient que du texte."""
    return _MTEXT_IN_MO.subn(lambda m: m.group(1) + m.group(2) + m.group(3), text)


_TABLE = re.compile(r"<table\b[^>]*>.*?</table>", re.DOTALL)
_TR = re.compile(r"<tr\b[^>]*>.*?</tr>", re.DOTALL)
_STRAY_MULTICOLUMN = re.compile(
    r"""(<td\b[^>]*?)\scolspan=(['"])\d+\2([^>]*?)\s*(?:/>|>\s*</td>)\s*"""
    r"""(<div class=(['"])multicolumn\5[^>]*>.*?</div>)""",
    re.DOTALL,
)
_SPAN = re.compile(r"""<t[dh]\b[^>]*?(?:\scolspan=(['"])(\d+)\1)?[^>]*>""")


def fix_stray_multicolumn(text: str) -> tuple[str, int]:
    """``\\multicolumn`` de plus de 6 colonnes : tex4ht ferme la cellule (``colspan`` faux) et laisse
    son contenu hors de ``<td>``. On le remet dans la cellule, qui couvre les colonnes restantes
    (nombre de ``<col>`` du tableau moins les autres cellules de la ligne)."""
    n = 0

    def table(t: re.Match[str]) -> str:
        cols = len(re.findall(r"<col\b", t.group(0)))

        def row(r: re.Match[str]) -> str:
            nonlocal n
            stray = _STRAY_MULTICOLUMN.search(r.group(0))
            if stray is None or cols == 0:
                return r.group(0)
            rest = r.group(0)[: stray.start()] + r.group(0)[stray.end() :]
            others = sum(int(m.group(2) or 1) for m in _SPAN.finditer(rest))
            span = cols - others
            if span < 1:
                return r.group(0)
            n += 1
            q = stray.group(2)
            cell = f"{stray.group(1)} colspan={q}{span}{q}{stray.group(3)}>{stray.group(4)}</td>"
            return r.group(0)[: stray.start()] + cell + r.group(0)[stray.end() :]

        return _TR.sub(row, t.group(0))

    return _TABLE.sub(table, text), n


def _fix_file(
    filename: str, text: str, title: str, names: set[str], ids: dict[str, set[str]], stats: dict[str, int]
) -> str:
    base = posixpath.dirname(filename)

    def resolve(target: str) -> str:
        return posixpath.normpath(posixpath.join(base, unquote(target))) if target else filename

    def exists(href: str) -> bool:
        return resolve(href) in names

    def anchor_ok(href: str) -> bool:
        target, _, frag = href.partition("#")
        return frag in ids.get(resolve(target), set())

    text, k = re.subn(r""" rowlines=(['"])\1""", "", text)
    stats["rowlines"] += k
    text, k = _fix_mathml_attrs(text)
    stats["mathml"] += k
    text, k = wrap_bare_math(text)
    stats["mathml"] += k
    text, k = unwrap_mtext_in_mo(text)
    stats["mathml"] += k
    text, k = fix_stray_multicolumn(text)
    stats["structure"] += k
    if title:
        text, k = re.subn(r"<title>\s*(?:Unnamed)?\s*</title>", f"<title>{escape(title)}</title>", text, count=1)
        stats["title"] += k
    text, k = fix_xhtml(text, exists, anchor_ok)
    stats["structure"] += k
    return text
