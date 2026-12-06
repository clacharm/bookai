"""Réécritures de l'XHTML d'un EPUB avant pandoc, et découpage du livre en chapitres.

Tout se fait sur l'arbre (ElementTree, sans espaces de noms) de chaque
document du spine. Ce que pandoc ne sait pas faire seul (notes appelées par
``<sup><a>``, légendes « Figure 1-1: » placées dans un paragraphe voisin,
encadrés, renvois « Figure 1-2 » → ``\\ref``) est remplacé par des marqueurs
texte ``BK…NNNNX`` que le post-traitement LaTeX remplace à son tour.
"""

from __future__ import annotations

import copy
import posixpath
import re
from collections import Counter
from dataclasses import dataclass, field
from xml.etree import ElementTree as ET

from bookai.epub_import.html_tree import (
    body_of,
    classes,
    parent_map,
    parse_xhtml,
    remove_keep_tail,
    replace_with_text,
    semantics,
    text_of,
    unwrap,
)
from bookai.epub_import.images import ImageStore, slugify
from bookai.epub_import.reader import EpubBook, is_external, resolve

HEADINGS = ("h1", "h2", "h3", "h4", "h5", "h6")
BLOCKS = {
    "p",
    "div",
    "section",
    "article",
    "aside",
    "header",
    "footer",
    "main",
    "nav",
    "figure",
    "table",
    "ul",
    "ol",
    "dl",
    "pre",
    "blockquote",
    "hr",
    "address",
    "hgroup",
    "details",
    "center",
    *HEADINGS,
}
CONTAINERS = {"section", "div", "article", "main", "header", "footer", "body", "center"}
NOTE_BLOCKS = {"p", "div", "li", "aside", "section", "dd", "blockquote", "footer"}
NOTE_SEMANTICS = {"footnote", "endnote", "rearnote", "note", "footnotes", "endnotes", "rearnotes"}
NOTE_CLASSES = re.compile(r"foot-?note|end-?note|\bfn\b|^fn[-_]|note[-_]?text|notetext")
BOX_SEMANTICS = {"sidebar", "tip", "warning", "caution", "important", "notice", "help", "danger", "example"}
BOX_CLASSES = re.compile(
    r"^(note|notes|warning|caution|tip|tips|important|sidebar|box|boxed|callout|attention|remarque|"
    r"encadre|encadré|aside|admonition|hint|danger|info|notice)$"
)
DROPPED_TAGS = {"script", "style", "noscript", "head", "title", "meta", "link", "template", "button", "input", "form"}
MEDIA_TAGS = {"video", "audio", "iframe", "embed", "canvas"}
KEEP_ATTRS = {"id", "href", "src", "alt", "colspan", "rowspan"}

NUMBER = r"(?:[0-9]{1,3}|[IVXLCDM]{1,7}|one|two|three|four|five|six|seven|eight|nine|ten)"
PART_WORDS = r"(?:part|partie|teil|parte|livre|book)"
CHAPTER_WORDS = r"(?:chapter|chapitre|kapitel|cap[ií]tulo|capitolo|hoofdstuk)"
APPENDIX_WORDS = r"(?:appendix|annexe|anhang|ap[ée]ndice|appendice)"
LABEL_ONLY = re.compile(
    rf"(?i)(?:(?P<word>{CHAPTER_WORDS}|{PART_WORDS}|{APPENDIX_WORDS})\s+)?(?P<num>{NUMBER}|[A-Z])[.:]?",
)
LABEL_PREFIX = re.compile(
    rf"(?i)^\s*(?P<word>{CHAPTER_WORDS}|{PART_WORDS}|{APPENDIX_WORDS})\s+(?P<num>{NUMBER}|[A-Z])"
    r"\s*(?:[:.\-–—]\s*|\s+)(?=\S)"
)
DIGIT_PREFIX = re.compile(r"^\s*(?P<num>[0-9]{1,3})\s*(?:[.:]|\s[-–—])\s*(?=\S)")
CAPTION_PREFIX = re.compile(
    r"(?i)^\s*(?:figure|figures|fig\.?|figura|abbildung|abb\.|illustration|image|photo|plate|planche|sch[ée]ma)\s+"
    r"(?:[0-9]+|[A-Z])(?:[.\-–‑][0-9A-Za-z]+)*\s*(?:[:.–—-]\s*|\s+(?=\S)|$)"
)
TABLE_PREFIX = re.compile(
    r"(?i)^\s*(?:table|tableau|tabla|tabelle|tab\.)\s+(?:[0-9]+|[A-Z])(?:[.\-–‑][0-9A-Za-z]+)*"
    r"\s*(?:[:.–—-]\s*|\s+(?=\S)|$)"
)
XREF = re.compile(
    r"(?i)^(?P<word>figures?|figs?\.|tables?|tableaux?|chapters?|chapitres?|appendix|appendices|annexes?|"
    r"listings?|sections?)\s+(?P<num>[0-9A-Z]+(?:[.\-–‑][0-9A-Za-z]+)*)$"
)
INDEX_TITLES = {"index", "general index", "subject index", "index général", "index des notions", "register"}
TOC_TITLES = {
    "contents",
    "table of contents",
    "contents in detail",
    "brief contents",
    "detailed contents",
    "contents at a glance",
    "table des matières",
    "sommaire",
    "inhalt",
    "inhaltsverzeichnis",
    "índice",
}
GENERIC_ALT = {"", "image", "img", "figure", "fig", "picture", "photo", "illustration", "graphic", "cover"}


def marker(kind: str, n: int) -> str:
    return f"BK{kind}{n:04d}X"


@dataclass
class RefInfo:
    target: tuple[str, str]
    word: str
    text: str


@dataclass
class Chapter:
    source: str
    heading: ET.Element | None
    blocks: list[ET.Element] = field(default_factory=list)
    kind: str = "plain"  # numbered | appendix | part | plain | untitled
    label_text: str = ""
    title: str = ""
    label: str = ""  # \label du chapitre
    matter: str = "main"  # front | main | appendix | back
    file: str = ""
    folder: str = ""


@dataclass
class Stats:
    footnotes: int = 0
    figures: int = 0
    tables: int = 0
    code_blocks: int = 0
    boxes: int = 0
    xrefs: int = 0
    links: int = 0


@dataclass
class Converted:
    chapters: list[Chapter]
    notes: dict[int, ET.Element]
    refs: dict[int, RefInfo]
    boxes: dict[int, str]
    gids: dict[tuple[str, str], str]
    label_kinds: dict[str, str]  # label → figure | table | heading-N (N : niveau relatif, 1 = chapitre)
    stats: Stats
    warnings: list[str]
    dropped: list[str]
    malformed: list[str]
    image_widths: dict[str, int] = field(default_factory=dict)  # figures/… → largeur en pixels


class Transformer:
    def __init__(self, book: EpubBook, store: ImageStore) -> None:
        self.book = book
        self.store = store
        self.docs: dict[str, ET.Element] = {}
        self.order: list[str] = []
        self.ids: dict[tuple[str, str], ET.Element] = {}
        self.parents: dict[str, dict[ET.Element, ET.Element]] = {}
        self.aliases: dict[tuple[str, str], tuple[str, str]] = {}
        self.targets: set[tuple[str, str]] = set()
        self.notes: dict[int, ET.Element] = {}
        self.refs: dict[int, RefInfo] = {}
        self.boxes: dict[int, str] = {}
        self.label_kinds: dict[tuple[str, str], str] = {}
        self.stats = Stats()
        self.warnings: list[str] = []
        self.dropped: list[str] = []
        self.malformed: list[str] = []

    # ------------------------------------------------------------------ chargement
    def load(self) -> None:
        md = self.book.metadata
        meta_words = set(re.findall(r"\w+", " ".join([md.title, md.subtitle, md.publisher, *md.creators]).lower()))
        for item in self.book.spine:
            if item.path in self.book.cover_pages:
                self.dropped.append(f"page de couverture ({item.path})")
                continue
            root, strict = parse_xhtml(self.book.files[item.path])
            if not strict:
                self.malformed.append(item.path)
            body = body_of(root)
            if {"cover", "titlepage", "halftitlepage"} & (semantics(body) | semantics(root)) or self._title_section(
                body
            ):
                self._harvest_title_page(body)
                self.dropped.append(f"page de titre ({item.path})")
                continue
            words = re.findall(r"\w+", " ".join(body.itertext()).lower())
            if words and len(words) <= 60 and set(words) <= meta_words | {"by", "par", "and", "et", "von", "the"}:
                self.dropped.append(f"page de titre ({item.path})")
                continue
            self.docs[item.path] = body
            self.order.append(item.path)

    @staticmethod
    def _title_section(body: ET.Element) -> bool:
        """Une section ``epub:type="titlepage"`` qui porte presque tout le texte du document."""
        total = len(text_of(body))
        for el in body.iter():
            if el is not body and {"titlepage", "halftitlepage"} & semantics(el):
                return len(text_of(el)) >= 0.8 * total
        return False

    def _harvest_title_page(self, body: ET.Element) -> None:
        md = self.book.metadata
        for el in body.iter():
            if not md.subtitle and "subtitle" in classes(el) | semantics(el) and text_of(el):
                md.subtitle = text_of(el)

    def _index(self) -> None:
        self.ids.clear()
        for path, body in self.docs.items():
            self.parents[path] = parent_map(body)
            for el in body.iter():
                if isinstance(el.tag, str) and el.get("id"):
                    self.ids.setdefault((path, el.get("id", "")), el)

    def resolve_alias(self, key: tuple[str, str]) -> tuple[str, str]:
        seen = set()
        while key in self.aliases and key not in seen:
            seen.add(key)
            key = self.aliases[key]
        return key

    def link_target(self, doc: str, href: str) -> tuple[str, str] | None:
        if not href or is_external(href):
            return None
        path, frag = resolve(doc, href)
        if path not in self.docs:
            return None
        return path, frag

    # ------------------------------------------------------------------ nettoyage
    def clean(self) -> None:
        for path, body in self.docs.items():
            parents = parent_map(body)
            for el in list(body.iter()):
                if el is body or not isinstance(el.tag, str):
                    continue
                parent = parents.get(el)
                if parent is None:
                    continue
                sem = semantics(el)
                if el.tag in DROPPED_TAGS or (
                    el.tag == "nav" and sem & {"toc", "landmarks", "page-list", "lot", "loi"}
                ):
                    if el in list(parent):
                        remove_keep_tail(parent, el)
                    continue
                if "pagebreak" in sem:
                    el.text = None
                    for child in list(el):
                        el.remove(child)
                    if not el.get("id"):
                        remove_keep_tail(parent, el)
            self._media(path, body)

    def _media(self, path: str, body: ET.Element) -> None:
        parents = parent_map(body)
        for el in list(body.iter()):
            parent = parents.get(el)
            if parent is None or el not in list(parent):
                continue
            if el.tag == "svg":
                image = next((c for c in el.iter() if c.tag == "image"), None)
                href = image.get("xlink:href") or image.get("href") if image is not None else None
                index = list(parent).index(el)
                if href:
                    img = ET.Element("img", {"src": href, "alt": el.get("aria-label", "")})
                else:
                    name = f"__inline__/{posixpath.basename(path)}-{index}-{len(self.book.files)}.svg"
                    svg = copy.deepcopy(el)
                    svg.set("xmlns", "http://www.w3.org/2000/svg")
                    if any(":" in k for n in svg.iter() for k in n.attrib):
                        svg.set("xmlns:xlink", "http://www.w3.org/1999/xlink")
                    self.book.files[name] = ET.tostring(svg, encoding="utf-8")
                    img = ET.Element("img", {"src": "/" + name, "alt": ""})
                img.tail = el.tail
                parent.remove(el)
                parent.insert(index, img)
            elif el.tag == "object":
                unwrap(parent, el)
            elif el.tag in MEDIA_TAGS:
                self.dropped.append(f"média <{el.tag}> ({path})")
                em = ET.Element("em")
                em.text = "[média non repris]"
                em.tail = el.tail
                index = list(parent).index(el)
                parent.remove(el)
                parent.insert(index, em)

    # ------------------------------------------------------------------ notes
    def _note_block(self, doc: str, target: ET.Element) -> ET.Element | None:
        parents = self.parents[doc]
        block: ET.Element | None = target
        while block is not None and block.tag not in NOTE_BLOCKS:
            block = parents.get(block)
        return block

    def _explicit_note(self, doc: str, block: ET.Element) -> bool:
        parents = self.parents[doc]
        el: ET.Element | None = block
        for _ in range(3):
            if el is None:
                break
            if semantics(el) & NOTE_SEMANTICS or any(NOTE_CLASSES.search(c) for c in classes(el)):
                return True
            el = parents.get(el)
        return False

    def _is_noteref(self, a: ET.Element, parent: ET.Element | None) -> bool:
        if "noteref" in semantics(a):
            return True
        text = text_of(a)
        if not re.fullmatch(r"[\[\(]?[0-9*†‡§¶a-z]{1,3}[\]\)]?", text):
            return False
        return (
            (parent is not None and parent.tag == "sup")
            or any(c.tag == "sup" for c in a)
            or any(NOTE_CLASSES.search(c) for c in classes(a))
        )

    def footnotes(self) -> None:
        self._index()
        to_remove: dict[int, tuple[str, ET.Element]] = {}
        numbers: dict[int, int] = {}
        for doc in self.order:
            parents = self.parents[doc]
            for a in [el for el in self.docs[doc].iter("a") if el.get("href")]:
                parent = parents.get(a)
                if parent is None or not self._is_noteref(a, parent):
                    continue
                key = self.link_target(doc, a.get("href", ""))
                if key is None or key not in self.ids:
                    continue
                target = self.ids[key]
                block = self._note_block(key[0], target)
                if block is None or block is self.docs[key[0]] or len(text_of(block)) > 4000:
                    continue
                ref_ids = {(doc, i) for i in (a.get("id"), parent.get("id") if parent.tag == "sup" else None) if i}
                backlinks = [
                    b for b in block.iter("a") if (lt := self.link_target(key[0], b.get("href", ""))) and lt in ref_ids
                ]
                if not backlinks and not self._explicit_note(key[0], block):
                    continue
                n = numbers.get(id(block))
                if n is None:
                    n = len(numbers) + 1
                    numbers[id(block)] = n
                    self.notes[n] = self._note_content(key[0], block, ref_ids)
                    to_remove[id(block)] = (key[0], block)
                self.stats.footnotes += 1
                holder = parent if parent.tag == "sup" and len(parent) == 1 and not (parent.text or "").strip() else a
                holder_parent = parents[holder]
                replace_with_text(holder_parent, holder, marker("FN", n))
        for doc, block in to_remove.values():
            self._remove_upwards(doc, block)

    def _note_content(self, doc: str, block: ET.Element, ref_ids: set[tuple[str, str]]) -> ET.Element:
        note = copy.deepcopy(block)
        note_parents = parent_map(note)
        for b in list(note.iter("a")):
            lt = self.link_target(doc, b.get("href", ""))
            if lt in ref_ids:
                p = note_parents.get(b)
                if p is not None:
                    holder = p if p.tag == "sup" and len(p) == 1 else b
                    hp = note_parents.get(holder, note)
                    if holder in list(hp):
                        replace_with_text(hp, holder, "")
        for el in note.iter():
            el.attrib.pop("id", None)
        container = ET.Element("div")
        if any(c.tag in BLOCKS - {"div"} or c.tag in {"p", "div"} for c in note):
            container.extend(list(note))
            if (note.text or "").strip():
                p = ET.Element("p")
                p.text = note.text
                container.insert(0, p)
        else:
            p = ET.Element("p")
            p.text = note.text
            p.extend(list(note))
            container.append(p)
        first = next((el for el in container.iter() if (el.text or "").strip()), None)
        if first is not None and first.text:
            first.text = re.sub(r"^\s*[\[\(]?[0-9*†‡§¶]{0,3}[\]\)]?\s*[.:)\]–-]?\s*", "", first.text, count=1)
        return container

    def _remove_upwards(self, doc: str, el: ET.Element) -> None:
        parents = self.parents[doc]
        parent = parents.get(el)
        while parent is not None:
            if el in list(parent):
                remove_keep_tail(parent, el)
            if parent is self.docs[doc] or text_of(parent) or parent.find(".//img") is not None:
                return
            if parent.tag not in {"ol", "ul", "section", "div", "aside", "footer", "dl"}:
                return
            el, parent = parent, parents.get(parent)

    # ------------------------------------------------------------------ figures, légendes de tableaux
    def _is_image_block(self, el: ET.Element) -> bool:
        if el.tag not in {"p", "div"} or text_of(el):
            return False
        imgs = list(el.iter("img"))
        allowed = {"img", "span", "a", "br", "div", "p", "center"}
        return len(imgs) == 1 and all(c.tag in allowed for c in el.iter() if c is not el)

    @staticmethod
    def _is_caption(el: ET.Element | None, pattern: re.Pattern[str]) -> bool:
        if el is None or el.tag not in {"p", "div"} or el.find(".//img") is not None:
            return False
        text = text_of(el)
        return 0 < len(text) < 600 and (
            bool(pattern.match(text)) or bool({"caption", "figcaption", "fig-caption"} & classes(el))
        )

    @staticmethod
    def _strip_prefix(el: ET.Element, pattern: re.Pattern[str]) -> None:
        """Retire « Figure 1-1: » en tête de ``el``, même réparti sur plusieurs éléments.

        Exemple : ``<strong>Table 2-1:</strong> titre``."""
        slots: list[tuple[ET.Element, str]] = []

        def walk(node: ET.Element) -> None:
            slots.append((node, "text"))
            for child in node:
                walk(child)
                slots.append((child, "tail"))

        walk(el)
        full = "".join(getattr(n, a) or "" for n, a in slots)
        m = pattern.match(full)
        if not m:
            return
        left = m.end()
        for node, attr in slots:
            if left <= 0:
                break
            value = getattr(node, attr) or ""
            cut = min(left, len(value))
            setattr(node, attr, value[cut:])
            left -= cut

    @staticmethod
    def _unwrap_styling(el: ET.Element) -> None:
        """Retire les éléments vides et un ``<em>``/``<strong>`` qui enveloppe tout le contenu (style de la légende)."""
        for _ in range(3):
            empties = [
                (p, c)
                for p in el.iter()
                for c in p
                if c.tag in {"em", "i", "strong", "b", "span", "a", "small"}
                and not text_of(c)
                and not c.get("id")
                and c.find(".//img") is None
            ]
            for p, c in empties:
                if c in list(p):
                    remove_keep_tail(p, c)
        el.text = (el.text or "").lstrip() or None
        while len(el) == 1 and el[0].tag in {"em", "i", "strong", "b", "span"} and not (el.text or "").strip():
            if (el[0].tail or "").strip():
                return
            unwrap(el, el[0])
            el.text = (el.text or "").lstrip() or None

    def _move_ids(self, doc: str, sources: list[ET.Element], dest: ET.Element) -> None:
        found = [n.get("id", "") for s in sources for n in s.iter() if n.get("id")]
        if dest.get("id"):
            found.insert(0, dest.get("id", ""))
        if not found:
            return
        main = found[0]
        dest.set("id", main)
        for other in found[1:]:
            if other != main:
                self.aliases[(doc, other)] = (doc, main)

    def figures(self) -> None:
        for doc, body in self.docs.items():
            parents = parent_map(body)
            for fig in list(body.iter("figure")):
                cap = fig.find("figcaption")
                parent = parents.get(fig)
                if cap is None or not text_of(cap):
                    if parent is not None:
                        imgs = list(fig.iter("img"))
                        p = ET.Element("p")
                        p.extend(imgs)
                        p.tail = fig.tail
                        index = list(parent).index(fig)
                        parent.remove(fig)
                        parent.insert(index, p)
                    continue
                self._move_ids(doc, [cap, *fig.iter("img")], fig)
                _drop_ids(cap)
                self._strip_prefix(cap, CAPTION_PREFIX)
                self._unwrap_styling(cap)
                if fig.get("id"):
                    self.label_kinds[(doc, fig.get("id", ""))] = "figure"
                self.stats.figures += 1
                if parent is not None and parent.tag == "p":  # <p><figure> : la figure sort du paragraphe
                    grand = parents.get(parent)
                    if grand is not None:
                        parent.remove(fig)
                        grand.insert(list(grand).index(parent) + 1, fig)
            for parent in list(body.iter()):
                kids = list(parent)
                i = 0
                while i < len(kids):
                    el = kids[i]
                    if self._is_image_block(el):
                        nxt = kids[i + 1] if i + 1 < len(kids) else None
                        prev = kids[i - 1] if i > 0 else None
                        cap_el = nxt if self._is_caption(nxt, CAPTION_PREFIX) else None
                        if (
                            cap_el is None
                            and prev is not None
                            and self._is_caption(prev, CAPTION_PREFIX)
                            and CAPTION_PREFIX.match(text_of(prev))
                        ):
                            cap_el = prev
                        if cap_el is not None:
                            self._make_figure(doc, parent, el, cap_el)
                            kids = list(parent)
                            i = kids.index(next(f for f in kids if f.tag == "figure" and f.get("_new") == "1"))
                            kids[i].attrib.pop("_new", None)
                    elif el.tag == "table":
                        self._table_caption(doc, parent, el, kids[i - 1] if i > 0 else None)
                        kids = list(parent)
                        i = kids.index(el)
                    i += 1

    def _make_figure(self, doc: str, parent: ET.Element, block: ET.Element, cap_el: ET.Element) -> None:
        fig = ET.Element("figure", {"_new": "1"})
        img = next(block.iter("img"))
        fig.append(copy.deepcopy(img))
        cap = ET.Element("figcaption")
        cap.text = cap_el.text
        cap.extend(copy.deepcopy(c) for c in cap_el)
        self._move_ids(doc, [cap_el, block], fig)
        _drop_ids(cap)
        self._strip_prefix(cap, CAPTION_PREFIX)
        self._unwrap_styling(cap)
        fig.append(cap)
        index = min(list(parent).index(block), list(parent).index(cap_el))
        fig.tail = (cap_el if list(parent).index(cap_el) > list(parent).index(block) else block).tail
        parent.remove(block)
        parent.remove(cap_el)
        parent.insert(index, fig)
        if fig.get("id"):
            self.label_kinds[(doc, fig.get("id", ""))] = "figure"
        self.stats.figures += 1

    def _table_caption(self, doc: str, parent: ET.Element, table: ET.Element, prev: ET.Element | None) -> None:
        self.stats.tables += 1
        existing = table.find("caption")
        if existing is not None:
            self._move_ids(doc, [existing], table)
            _drop_ids(existing)
            self._strip_prefix(existing, TABLE_PREFIX)
            self._unwrap_styling(existing)
        elif prev is not None and self._is_caption(prev, TABLE_PREFIX) and TABLE_PREFIX.match(text_of(prev)):
            cap = ET.Element("caption")
            cap.text = prev.text
            cap.extend(copy.deepcopy(c) for c in prev)
            self._move_ids(doc, [prev], table)
            _drop_ids(cap)
            self._strip_prefix(cap, TABLE_PREFIX)
            self._unwrap_styling(cap)
            table.insert(0, cap)
            parent.remove(prev)
        if table.get("id"):
            self.label_kinds[(doc, table.get("id", ""))] = "table"

    # ------------------------------------------------------------------ encadrés
    def _is_box(self, el: ET.Element) -> bool:
        if el.tag not in {"aside", "div", "section", "blockquote"}:
            return False
        sem = semantics(el)
        if sem & NOTE_SEMANTICS - {"note"}:
            return False
        if el.tag == "aside":
            return True
        if el.tag == "blockquote":
            return bool(sem & BOX_SEMANTICS)
        return bool(sem & BOX_SEMANTICS) or any(BOX_CLASSES.match(c) for c in classes(el))

    def boxes_pass(self) -> None:
        for _doc, body in self.docs.items():
            parents = parent_map(body)
            candidates = [el for el in body.iter() if el is not body and self._is_box(el)]
            for box in reversed(candidates):
                parent = parents.get(box)
                if parent is None or box not in list(parent) or not text_of(box):
                    continue
                title = ""
                first = next(iter(box), None)
                if first is not None and not (box.text or "").strip():
                    strong = "".join(text_of(s) for s in first.iter() if s.tag in {"strong", "b"})
                    ft = text_of(first)
                    if first.tag in HEADINGS or (first.tag == "p" and ft and strong.strip() == ft and len(ft) <= 60):
                        title = ft
                        box.remove(first)
                for h in [h for h in box.iter() if h.tag in HEADINGS]:
                    h.tag = "p"
                    strong_el = ET.Element("strong")
                    strong_el.text, h.text = h.text, None
                    strong_el.extend(list(h))
                    for c in list(h):
                        h.remove(c)
                    h.append(strong_el)
                n = len(self.boxes) + 1
                self.boxes[n] = title
                self.stats.boxes += 1
                begin, end = ET.Element("p"), ET.Element("p")
                begin.text, end.text = marker("BOXBEGIN", n), marker("BOXEND", n)
                content: list[ET.Element] = []
                if (box.text or "").strip():
                    lead = ET.Element("p")
                    lead.text = box.text
                    content.append(lead)
                for child in list(box):
                    content.append(child)
                    if (child.tail or "").strip() and child.tag in BLOCKS:
                        tail_p = ET.Element("p")
                        tail_p.text, child.tail = child.tail, None
                        content.append(tail_p)
                index = list(parent).index(box)
                parent.remove(box)
                for offset, item in enumerate([begin, *content, end]):
                    parent.insert(index + offset, item)
                end.tail = box.tail

    # ------------------------------------------------------------------ ancres et liens
    def anchors(self) -> None:
        """Ids de conteneurs reportés sur leur titre ; ancres de début de document ; liste des cibles."""
        self._index()
        for doc, body in self.docs.items():
            for el in list(body.iter()):
                if el.tag in CONTAINERS and el.get("id") and el is not body:
                    heading = next((h for h in el.iter() if h.tag in HEADINGS), None)
                    if heading is None:
                        continue
                    before = self._text_before(el, heading)
                    if before:
                        continue
                    if heading.get("id"):
                        self.aliases[(doc, el.get("id", ""))] = (doc, heading.get("id", ""))
                    else:
                        heading.set("id", el.get("id", ""))
                    el.attrib.pop("id", None)
            for h in [h for h in body.iter() if h.tag in HEADINGS]:
                inner = [a for a in h.iter() if a is not h and a.get("id")]
                for a in inner:
                    if h.get("id"):
                        self.aliases[(doc, a.get("id", ""))] = (doc, h.get("id", ""))
                    else:
                        h.set("id", a.get("id", ""))
                    a.attrib.pop("id", None)
        self._index()
        for doc, body in self.docs.items():
            for a in body.iter("a"):
                key = self.link_target(doc, a.get("href", ""))
                if key is None:
                    continue
                if not key[1]:
                    key = self._doc_anchor(key[0])
                self.targets.add(self.resolve_alias(key))

    @staticmethod
    def _text_before(container: ET.Element, heading: ET.Element) -> bool:
        if (container.text or "").strip():
            return True
        for node in container.iter():
            if node is heading:
                return False
            if node is not container and (
                (node.text or "").strip() or (node.tail or "").strip() or node.tag in {"img", "table", "pre"}
            ):
                return True
        return False

    def _doc_anchor(self, doc: str) -> tuple[str, str]:
        key = (doc, "__doc")
        if key in self.aliases or key in self.ids:
            return key
        body = self.docs[doc]
        first = next((el for el in body.iter() if el.tag in HEADINGS or (el.tag == "p" and text_of(el))), None)
        if first is None:
            return key
        if first.tag in HEADINGS:
            if not first.get("id"):
                first.set("id", "__doc")
                self.ids[key] = first
                return key
            self.aliases[key] = (doc, first.get("id", ""))
            return key
        span = ET.Element("span", {"id": "__doc"})
        span.tail, first.text = first.text, None
        first.insert(0, span)
        self.ids[key] = span
        return key

    def xrefs(self) -> None:
        for doc, body in self.docs.items():
            parents = parent_map(body)
            for a in list(body.iter("a")):
                key = self.link_target(doc, a.get("href", ""))
                parent = parents.get(a)
                if key is None or parent is None:
                    continue
                if not key[1]:
                    key = self._doc_anchor(key[0])
                key = self.resolve_alias(key)
                m = XREF.match(text_of(a))
                if (
                    m is None
                    or key not in self.ids
                    or any(c.tag not in {"em", "i", "strong", "b"} for c in a.iter() if c is not a)
                ):
                    continue
                n = len(self.refs) + 1
                self.refs[n] = RefInfo(target=key, word=m.group("word"), text=text_of(a))
                replace_with_text(parent, a, m.group("word") + marker("REF", n))
                self.stats.xrefs += 1

    def globalize(self, extra_targets: set[tuple[str, str]]) -> dict[tuple[str, str], str]:
        """Ids rendus uniques dans le livre ; seuls les ids visés (ou étiquettes de chapitre) sont gardés."""
        keep = {self.resolve_alias(t) for t in self.targets} | extra_targets
        gids: dict[tuple[str, str], str] = {}
        used: set[str] = set()
        for doc in self.order:
            stem = slugify(posixpath.splitext(posixpath.basename(doc))[0], 24) or "doc"
            for el in self.docs[doc].iter():
                ident = el.get("id")
                if not ident:
                    continue
                key = (doc, ident)
                if key not in keep:
                    del el.attrib["id"]
                    continue
                base = f"{stem}-{slugify(ident, 40) or 'id'}" if ident != "__doc" else stem
                gid, n = base, 2
                while gid in used:
                    gid, n = f"{base}-{n}", n + 1
                used.add(gid)
                gids[key] = gid
                el.set("id", gid)
        for doc in self.order:
            body = self.docs[doc]
            parents = parent_map(body)
            for a in list(body.iter("a")):
                href = a.get("href", "")
                parent = parents.get(a)
                if parent is None:
                    continue
                if href and is_external(href):
                    self.stats.links += 1
                    continue
                target = self.link_target(doc, href)
                if target is not None and not target[1]:
                    target = (target[0], "__doc")
                link_gid = gids.get(self.resolve_alias(target)) if target is not None else None
                if link_gid is None:
                    unwrap(parent, a)
                else:
                    a.set("href", "#" + link_gid)
        return gids

    # ------------------------------------------------------------------ titres
    def _word_forms(self) -> dict[str, Counter[str]]:
        """Graphies des mots du texte courant (hors titres) : « socketcan » → {"SocketCAN": 12}."""
        forms: dict[str, Counter[str]] = {}
        for body in self.docs.values():
            parents = parent_map(body)
            for el in body.iter():
                if el.tag in HEADINGS or el.tag in {"pre", "code"}:
                    continue
                inside = parents.get(el)
                skip = False
                while inside is not None:
                    if inside.tag in HEADINGS:
                        skip = True
                        break
                    inside = parents.get(inside)
                if skip:
                    continue
                for chunk in (el.text, *(c.tail for c in el)):
                    for word in WORD.findall(chunk or ""):
                        forms.setdefault(word.lower(), Counter())[word] += 1
        return forms

    def clean_headings(self) -> None:
        forms = self._word_forms()
        for body in self.docs.values():
            for h in [h for h in body.iter() if h.tag in HEADINGS]:
                _decapitalize(h, forms)
                for _ in range(5):
                    inner = [
                        (p, c) for p in h.iter() for c in p if c.tag in {"strong", "b", "span", "font", "small", "big"}
                    ]
                    inner += [(p, c) for p in h.iter() for c in p if c.tag == "a" and not c.get("href")]
                    if not inner:
                        break
                    for p, c in inner:
                        if c in list(p):
                            unwrap(p, c)
                for holder, img in [(p, c) for p in h.iter() for c in p if c.tag == "img"]:
                    remove_keep_tail(holder, img)
                while (
                    len(h) == 1
                    and h[0].tag in {"em", "i"}
                    and not (h.text or "").strip()
                    and not (h[0].tail or "").strip()
                ):
                    unwrap(h, h[0])  # titre entièrement en italique : style CSS de l'EPUB
                h.attrib.pop("class", None)

    @staticmethod
    def heading_label(h: ET.Element) -> tuple[str, str]:
        """(étiquette retirée du titre, genre : numbered | appendix | part | ""), le titre est modifié sur place."""
        kids = list(h)
        br = next((i for i, c in enumerate(kids) if c.tag == "br"), None)
        if br is not None:
            before = (h.text or "") + "".join(text_of(c) + (c.tail or "") for c in kids[:br])
            m = LABEL_ONLY.fullmatch(before.strip())
            if m and text_of(h)[len(before.strip()) :].strip():
                h.text = kids[br].tail
                for c in kids[: br + 1]:
                    h.remove(c)
                return before.strip(), _label_kind(m.group("word"), m.group("num"))
        _replace_brs(h)
        text = h.text or ""
        m = LABEL_PREFIX.match(text)
        if m:
            h.text = text[m.end() :]
            return m.group(0).strip(), _label_kind(m.group("word"), m.group("num"))
        m = DIGIT_PREFIX.match(text)
        if m:
            h.text = text[m.end() :]
            return m.group("num"), "numbered"
        whole = text_of(h)
        m = LABEL_ONLY.fullmatch(whole)
        if m and m.group("word"):
            return "", _label_kind(m.group("word"), m.group("num"))
        return "", ""

    # ------------------------------------------------------------------ découpage
    def flatten(self, el: ET.Element) -> list[ET.Element]:
        out: list[ET.Element] = []
        pending: list[ET.Element] = []
        lead = el.text if el.text and el.text.strip() else ""

        def flush() -> None:
            nonlocal lead
            if pending or lead:
                p = ET.Element("p")
                p.text = lead
                p.extend(pending)
                if text_of(p) or p.find(".//img") is not None:
                    out.append(p)
                pending.clear()
                lead = ""

        for child in list(el):
            tail = child.tail if child.tail and child.tail.strip() else ""
            if child.tag in BLOCKS or child.tag in {"li", "dt", "dd"}:
                flush()
                if child.tag in CONTAINERS and any(h.tag in HEADINGS for h in child.iter()):
                    out.extend(self.flatten(child))
                elif child.tag == "hgroup":
                    out.append(_merge_hgroup(child))
                else:
                    out.append(child)
                if tail:
                    child.tail = None
                    lead = tail
            else:
                pending.append(child)
        flush()
        return out

    def split(self) -> list[Chapter]:
        per_doc = {doc: self.flatten(self.docs[doc]) for doc in self.order}
        counts: dict[int, int] = {}
        for blocks in per_doc.values():
            for b in blocks:
                if b.tag in HEADINGS and text_of(b):
                    counts[int(b.tag[1])] = counts.get(int(b.tag[1]), 0) + 1
        chapter_level = min((lvl for lvl, c in counts.items() if c >= 2), default=min(counts, default=1))
        chapters: list[Chapter] = []
        for doc in self.order:
            current: Chapter | None = None
            for b in per_doc[doc]:
                level = int(b.tag[1]) if b.tag in HEADINGS and text_of(b) else 0
                if level and level <= chapter_level:
                    label_text, kind = self.heading_label(b)
                    if (
                        not label_text
                        and current is not None
                        and current.blocks
                        and current.blocks[-1].tag in {"p", "div"}
                        and (m := LABEL_ONLY.fullmatch(text_of(current.blocks[-1])))
                    ):
                        label_text, kind = text_of(current.blocks.pop()), _label_kind(m.group("word"), m.group("num"))
                    if level < chapter_level and kind != "part":
                        kind = "part" if re.match(rf"(?i){PART_WORDS}\b", text_of(b)) else kind
                    if current is not None and current.heading is None and not current.blocks:
                        chapters.remove(current)
                    current = Chapter(source=doc, heading=b, kind=kind or "plain", label_text=label_text)
                    current.title = " ".join(text_of(b).split())
                    chapters.append(current)
                    continue
                if level:
                    b.tag = f"h{min(6, level - chapter_level + 1)}"
                if current is None:
                    split_name = re.search(r"(?i)split_?\d+|_\d{3}\.x?html?$", doc)
                    if split_name and chapters and chapters[-1].heading is not None:
                        current = chapters[-1]
                    else:
                        current = Chapter(source=doc, heading=None, kind="untitled")
                        chapters.append(current)
                current.blocks.append(b)
        for ch in chapters:
            if ch.heading is not None:
                ch.heading.tag = "h1"
        return self._classify(self._drop_empty(chapters))

    def _drop_empty(self, chapters: list[Chapter]) -> list[Chapter]:
        kept: list[Chapter] = []
        for ch in chapters:
            ch.blocks = _without_empty_sections(ch.blocks)
            key = ch.title.lower().strip(" :.")
            linky = _link_density(ch.blocks)
            if key in INDEX_TITLES or (key.startswith("index") and len(key) <= 20 and linky > 0.4):
                self.dropped.append(f"index « {ch.title} » ({len(ch.blocks)} entrées) : non repris, aucun \\index")
                continue
            if key in TOC_TITLES and linky > 0.3:
                self.dropped.append(f"sommaire « {ch.title} » : remplacé par \\tableofcontents")
                continue
            if not any(_has_content(b) for b in ch.blocks) and ch.kind != "part":
                if ch.heading is not None:
                    self.dropped.append(f"chapitre vide « {ch.title} »")
                continue
            kept.append(ch)
        return kept

    def _classify(self, chapters: list[Chapter]) -> list[Chapter]:
        numbered = [i for i, c in enumerate(chapters) if c.kind == "numbered"]
        appendix = [i for i, c in enumerate(chapters) if c.kind == "appendix" and (not numbered or i > numbered[0])]
        if numbered:
            first, last = numbered[0], max(numbered + appendix)
            app_start = appendix[0] if appendix else len(chapters)
            for i, c in enumerate(chapters):
                if i < first and c.kind != "part":
                    c.matter = "front"
                elif i > last:
                    c.matter = "back"
                elif i >= app_start:
                    c.matter = "appendix"
                else:
                    c.matter = "main"
            # Les parties qui précèdent immédiatement le premier chapitre en font partie
        else:
            for c in chapters:
                c.matter = "front" if c.kind == "untitled" and c is chapters[0] else "main"
        book_title = _norm_title(self.book.metadata.title)
        for c in chapters:
            # demi-titre repris en tête du livre (titre + page de copyright) : page sans titre, hors sommaire
            if c.matter == "front" and c.heading is not None and book_title and _norm_title(c.title) == book_title:
                c.heading, c.kind, c.title = None, "untitled", ""
        counters = {"front": 0, "main": 0, "appendix": 0, "back": 0}
        main_no = 0
        used: set[str] = set()
        for c in chapters:
            counters[c.matter] += 1
            n = counters[c.matter]
            slug = slugify(c.title, 40) or ("page" if c.kind == "untitled" else "chapitre")
            if c.matter == "main":
                if c.kind == "numbered" or c.kind == "plain":
                    main_no += 1
                c.folder = f"ch{main_no:02d}" if c.kind != "part" else f"partie{n:02d}"
                c.file = f"chapitres/{n:02d}-{slug}.tex"
            elif c.matter == "appendix":
                letter = c.label_text[-1:].upper() if c.label_text[-1:].isalpha() else chr(ord("A") + n - 1)
                c.folder = f"annexe-{letter.lower()}"
                c.file = f"annexes/{letter.lower()}-{slug}.tex"
            elif c.matter == "front":
                c.folder = "front"
                c.file = f"frontmatter/{n:02d}-{slug}.tex"
            else:
                c.folder = "back"
                c.file = f"backmatter/{n:02d}-{slug}.tex"
            base, k = c.file, 2
            while c.file in used:
                c.file = base.replace(".tex", f"-{k}.tex")
                k += 1
            used.add(c.file)
        return chapters

    # ------------------------------------------------------------------ images, tableaux, attributs
    def images(self, chapters: list[Chapter]) -> None:
        for ch in chapters:
            for block in ([ch.heading] if ch.heading is not None else []) + ch.blocks:
                parents = parent_map(block)
                for img in list(block.iter("img")):
                    src = img.get("src", "")
                    path = src.lstrip("/") if src.startswith("/__inline__/") else resolve(ch.source, src)[0]
                    hint = ""
                    fig = next((f for f in block.iter("figure") if img in list(f.iter("img"))), None)
                    if fig is not None and fig.find("figcaption") is not None:
                        hint = text_of(fig.find("figcaption"))  # type: ignore[arg-type]
                    if not hint and img.get("alt", "").strip().lower() not in GENERIC_ALT:
                        hint = img.get("alt", "")
                    record = self.store.add(path, ch.folder, hint)
                    if record.target:
                        img.set("src", record.target)
                        continue
                    self.warnings.append(f"{posixpath.basename(path) or src} : {record.error}")
                    parent = parents.get(img)
                    em = ET.Element("em")
                    em.text = f"[image absente : {posixpath.basename(path) or src}]"
                    em.tail = img.tail
                    if parent is not None:
                        index = list(parent).index(img)
                        parent.remove(img)
                        parent.insert(index, em)

    def finish_blocks(self, chapters: list[Chapter]) -> None:
        for ch in chapters:
            for block in ([ch.heading] if ch.heading is not None else []) + ch.blocks:
                for el in block.iter():
                    if el.tag == "pre":
                        self.stats.code_blocks += 1
                    if el.tag == "table":
                        _column_widths(el)
                    for attr in list(el.attrib):
                        if attr not in KEEP_ATTRS and not (el.tag == "col" and attr in {"style", "width"}):
                            del el.attrib[attr]

    # ------------------------------------------------------------------ ensemble
    def run(self) -> Converted:
        self.load()
        if not self.docs:
            from bookai.epub_import.errors import EpubImportError

            raise EpubImportError("L'EPUB ne contient aucun document de texte à importer")
        self.clean()
        self.footnotes()
        self.figures()
        self.boxes_pass()
        self.anchors()
        self.xrefs()
        self.clean_headings()
        chapters = self.split()
        chapter_keys: set[tuple[str, str]] = set()
        for ch in chapters:
            if ch.heading is None:
                continue
            if not ch.heading.get("id"):
                ch.heading.set("id", f"ch-{slugify(ch.title, 30) or 'chapitre'}")
            chapter_keys.add((ch.source, ch.heading.get("id", "")))
        heading_levels: dict[tuple[str, str], int] = {}
        for ch in chapters:
            for b in ([ch.heading] if ch.heading is not None else []) + ch.blocks:
                if b.tag in HEADINGS and b.get("id"):
                    heading_levels[(ch.source, b.get("id", ""))] = int(b.tag[1])
        gids = self.globalize(chapter_keys)
        for ch in chapters:
            if ch.heading is not None:
                ch.label = ch.heading.get("id", "")
        self.images(chapters)
        self.finish_blocks(chapters)
        label_kinds: dict[str, str] = {}
        for key, kind in self.label_kinds.items():
            gid = gids.get(self.resolve_alias(key))
            if gid:
                label_kinds[gid] = kind
        numbered_chapters = {
            ch.label for ch in chapters if ch.matter in {"main", "appendix"} and ch.kind in {"numbered", "appendix"}
        }
        chapter_of: dict[str, Chapter] = {}
        for ch in chapters:
            for b in ([ch.heading] if ch.heading is not None else []) + ch.blocks:
                for el in b.iter():
                    if el.get("id"):
                        chapter_of[el.get("id", "")] = ch
        for key, level in heading_levels.items():
            gid = gids.get(key)
            if not gid:
                continue
            owner = chapter_of.get(gid)
            numbered = owner is not None and owner.label in numbered_chapters
            label_kinds[gid] = f"heading-{level}" if numbered else "heading-unnumbered"
        refs = {
            n: RefInfo(target=(gids.get(self.resolve_alias(r.target), ""), ""), word=r.word, text=r.text)
            for n, r in self.refs.items()
        }
        return Converted(
            chapters=chapters,
            notes=self.notes,
            refs=refs,
            boxes=self.boxes,
            gids=gids,
            label_kinds=label_kinds,
            stats=self.stats,
            warnings=self.warnings,
            dropped=self.dropped,
            malformed=self.malformed,
            image_widths={r.target: r.width_px for r in self.store.records.values() if r.target and r.width_px},
        )


WORD = re.compile(r"[^\W\d_][\w'’]*")
SMALL_WORDS = {
    "a",
    "an",
    "and",
    "as",
    "at",
    "but",
    "by",
    "for",
    "from",
    "in",
    "into",
    "nor",
    "of",
    "on",
    "or",
    "over",
    "the",
    "to",
    "up",
    "via",
    "vs",
    "with",
    "à",
    "au",
    "aux",
    "avec",
    "dans",
    "de",
    "des",
    "du",
    "en",
    "et",
    "la",
    "le",
    "les",
    "ou",
    "par",
    "pour",
    "sur",
    "un",
    "une",
    "der",
    "die",
    "das",
    "und",
    "von",
    "mit",
}


def _decapitalize(h: ET.Element, forms: dict[str, Counter[str]]) -> None:
    """Titre tout en capitales (style CSS de l'EPUB) → casse du texte courant (sigles gardés), en « Title Case »."""
    letters = [c for c in "".join(h.itertext()) if c.isalpha()]
    if len(letters) < 5 or any(c.islower() for c in letters):
        return
    position = 0

    def fix(text: str | None) -> str | None:
        nonlocal position
        if not text:
            return text

        def word(m: re.Match[str]) -> str:
            nonlocal position
            w = m.group(0)
            position += 1
            low = w.lower()
            best = _preferred_form(forms.get(low))
            if best:
                return best  # sigle ou nom propre tel qu'écrit dans le texte (CAN, SocketCAN, PIDs)
            if position > 1 and low in SMALL_WORDS:
                return low
            return low[:1].upper() + low[1:]

        return WORD.sub(word, text)

    def walk(node: ET.Element) -> None:  # ordre du document : texte, enfants, queue de chaque enfant
        if node.tag not in {"code", "kbd", "samp"}:
            node.text = fix(node.text)
            for child in node:
                walk(child)
                child.tail = fix(child.tail)

    walk(h)


def _preferred_form(seen: Counter[str] | None) -> str:
    """Graphie à garder dans un titre : un sigle fréquent (CAN, même si « can » existe), une casse mixte
    dominante (SocketCAN, iPhone) ; sinon "" (le mot suit la casse de titre)."""
    if not seen:
        return ""
    total = sum(seen.values())
    acronyms = [(n, f) for f, n in seen.items() if len(f) >= 2 and f.isupper()]
    if acronyms:
        n, form = max(acronyms)
        if n >= max(3, 0.1 * total):
            return form
    mixed = [(n, f) for f, n in seen.items() if not f.islower() and not f.isupper() and f != f.capitalize()]
    if mixed:
        n, form = max(mixed)
        if n >= 0.5 * total:
            return form
    return ""


def _norm_title(text: str) -> str:
    return " ".join(re.findall(r"\w+", text.lower().replace("’", "'")))


def _drop_ids(el: ET.Element) -> None:
    for node in el.iter():
        if node is not el:
            node.attrib.pop("id", None)


def _label_kind(word: str | None, num: str) -> str:
    w = (word or "").lower()
    if re.fullmatch(PART_WORDS, w):
        return "part"
    if re.fullmatch(APPENDIX_WORDS, w):
        return "appendix"
    if not w and re.fullmatch(r"[A-Z]", num) and num not in "IVX":
        return "appendix"
    return "numbered"


def _replace_brs(h: ET.Element) -> None:
    for parent in list(h.iter()):
        for c in [c for c in parent if c.tag == "br"]:
            replace_with_text(parent, c, " ")
    h.text = " ".join((h.text or "").split()) + (" " if (h.text or "").endswith(" ") and len(h) else "")


def _merge_hgroup(group: ET.Element) -> ET.Element:
    heads = [h for h in group if h.tag in HEADINGS]
    if not heads:
        div = ET.Element("div")
        div.extend(list(group))
        return div
    level = min(int(h.tag[1]) for h in heads)
    main = max(heads, key=lambda h: len(text_of(h)))
    labels = [text_of(h) for h in heads if h is not main and LABEL_ONLY.fullmatch(text_of(h))]
    new = ET.Element(f"h{level}", {"id": group.get("id") or main.get("id") or ""})
    if not new.get("id"):
        del new.attrib["id"]
    if labels:
        new.text = labels[0]
        new.append(ET.Element("br"))
        new[-1].tail = main.text
    else:
        new.text = main.text
    new.extend(list(main))
    return new


def _has_content(el: ET.Element) -> bool:
    if el.tag in HEADINGS:
        return False
    return bool(text_of(el)) or any(c.tag in {"img", "table", "pre", "hr", "math"} for c in el.iter())


def _without_empty_sections(blocks: list[ET.Element]) -> list[ET.Element]:
    keep = [True] * len(blocks)
    for i, b in enumerate(blocks):
        if b.tag not in HEADINGS:
            continue
        level = int(b.tag[1])
        content = False
        for nxt in blocks[i + 1 :]:
            if nxt.tag in HEADINGS and int(nxt.tag[1]) <= level:
                break
            if _has_content(nxt):
                content = True
                break
        keep[i] = content
    return [b for b, k in zip(blocks, keep, strict=True) if k]


def _link_density(blocks: list[ET.Element]) -> float:
    lines = [b for b in blocks if b.tag not in HEADINGS]
    items: list[ET.Element] = []
    for b in lines:
        lis = list(b.iter("li"))
        items.extend(lis or [b])
    if not items:
        return 0.0
    linked = sum(1 for it in items if it.find(".//a") is not None or re.search(r"\d+\s*$", text_of(it)))
    return linked / len(items)


def _column_widths(table: ET.Element) -> None:
    """Largeurs relatives (``<col style="width: …%">``) d'après la longueur du texte des cellules."""
    if table.find("colgroup") is not None or table.find("col") is not None:
        return
    rows = list(table.iter("tr"))
    lengths: dict[int, list[int]] = {}
    longest: dict[int, int] = {}
    ncols = 0
    for tr in rows:
        col = 0
        for cell in [c for c in tr if c.tag in {"td", "th"}]:
            span = int(cell.get("colspan", "1") or 1) if (cell.get("colspan", "1") or "1").isdigit() else 1
            if span == 1:
                text = text_of(cell)
                lengths.setdefault(col, []).append(len(text))
                longest[col] = max(longest.get(col, 0), *(len(w) for w in text.split()), 0)
            col += span
        ncols = max(ncols, col)
    if ncols < 2:
        return
    weights = []
    for c in range(ncols):
        values = lengths.get(c, [4]) or [4]
        weights.append(max(4.0, 0.5 * max(values) + 0.5 * sum(values) / len(values)))
    if sum(max(lengths.get(c, [0]) or [0]) for c in range(ncols)) <= 80:
        return
    total = sum(min(w, 80.0) for w in weights)
    # une colonne garde au moins la largeur de son mot le plus long (~95 caractères par ligne)
    shares = [max(0.06, min(longest.get(c, 0), 30) / 85, min(w, 80.0) / total) for c, w in enumerate(weights)]
    norm = sum(shares)
    group = ET.Element("colgroup")
    for s in shares:
        ET.SubElement(group, "col", {"style": f"width: {100 * s / norm:.1f}%"})
    index = 1 if len(table) and table[0].tag == "caption" else 0
    table.insert(index, group)
