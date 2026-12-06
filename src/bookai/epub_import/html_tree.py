"""Arbre XHTML sans espaces de noms : XML strict d'abord, repli tolérant (html.parser) si le fichier est mal formé.

Les EPUB réels ne sont pas toujours du XML valide (attributs cassés par une
conversion, entités HTML non déclarées) : on essaie ElementTree, puis on
reconstruit l'arbre avec ``html.parser``, qui accepte tout.
"""

from __future__ import annotations

import html.entities
import re
from collections.abc import Iterator
from html.parser import HTMLParser
from xml.etree import ElementTree as ET

NS_PREFIX = {
    "http://www.idpf.org/2007/ops": "epub",
    "http://www.w3.org/1999/xlink": "xlink",
}
VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
XML_ENTITIES = {"amp", "lt", "gt", "quot", "apos"}
_ENTITY = re.compile(r"&([A-Za-z][A-Za-z0-9]{1,31});")
_DOCTYPE = re.compile(r"<!DOCTYPE[^>\[]*(\[.*?\])?\s*>", re.DOTALL | re.IGNORECASE)
_XML_DECL_ENC = re.compile(rb"""^\s*<\?xml[^>]*encoding\s*=\s*["']([A-Za-z0-9._-]+)["']""")
_META_CHARSET = re.compile(rb"""<meta[^>]+charset\s*=\s*["']?([A-Za-z0-9._-]+)""", re.IGNORECASE)


def local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if isinstance(tag, str) else ""


def decode(data: bytes) -> str:
    if data.startswith(b"\xef\xbb\xbf"):
        return data[3:].decode("utf-8", "replace")
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    m = _XML_DECL_ENC.search(data[:200]) or _META_CHARSET.search(data[:2000])
    encoding = m.group(1).decode() if m else "utf-8"
    try:
        return data.decode(encoding, "replace")
    except LookupError:
        return data.decode("utf-8", "replace")


def _numeric_entities(text: str) -> str:
    """Entités HTML nommées (``&nbsp;``) → références numériques, que le XML strict accepte."""

    def sub(m: re.Match[str]) -> str:
        name = m.group(1)
        if name in XML_ENTITIES:
            return m.group(0)
        char = html.entities.html5.get(name + ";")
        return "".join(f"&#{ord(c)};" for c in char) if char else "&amp;" + name + ";"

    return _ENTITY.sub(sub, text)


_ATTR_NAME = re.compile(r"^[A-Za-z_][-A-Za-z0-9_.:]*$")


def _clean_attrs(attrs: list[tuple[str, str | None]]) -> dict[str, str]:
    """Attributs du mode tolérant, sans les noms invalides (``data-ops}type`` d'une conversion ratée)."""
    return {k.lower(): v or "" for k, v in attrs if k and _ATTR_NAME.match(k)}


class _Builder(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.root = ET.Element("html")
        self.stack = [self.root]

    def _append(self, tag: str, attrs: list[tuple[str, str | None]]) -> ET.Element:
        return ET.SubElement(self.stack[-1], tag.lower(), _clean_attrs(attrs))

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag == "html" and len(self.stack) == 1 and not len(self.root):
            self.root.attrib.update(_clean_attrs(attrs))
            return
        el = self._append(tag, attrs)
        if tag not in VOID:
            self.stack.append(el)

    def handle_startendtag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "html":
            self._append(tag, attrs)

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data: str) -> None:
        parent = self.stack[-1]
        if len(parent):
            last = parent[-1]
            last.tail = (last.tail or "") + data
        else:
            parent.text = (parent.text or "") + data


def _tolerant(text: str) -> ET.Element:
    builder = _Builder()
    builder.feed(text)
    builder.close()
    return builder.root


def _normalize(el: ET.Element) -> None:
    for node in el.iter():
        if not isinstance(node.tag, str):
            continue
        node.tag = local(node.tag).lower()
        if any("}" in k for k in node.attrib):
            attrs: dict[str, str] = {}
            for key, value in node.attrib.items():
                if key.startswith("{") and "}" in key:
                    ns, name = key[1:].split("}", 1)
                    prefix = NS_PREFIX.get(ns)
                    key = f"{prefix}:{name}" if prefix else name
                attrs[key] = value
            node.attrib.clear()
            node.attrib.update(attrs)


def _strip_comments(el: ET.Element) -> None:
    for parent in el.iter():
        for child in list(parent):
            if not isinstance(child.tag, str):  # commentaire ou instruction de traitement
                _remove_keep_tail(parent, child)


def _remove_keep_tail(parent: ET.Element, child: ET.Element) -> None:
    index = list(parent).index(child)
    if child.tail:
        if index > 0:
            prev = parent[index - 1]
            prev.tail = (prev.tail or "") + child.tail
        else:
            parent.text = (parent.text or "") + child.tail
    parent.remove(child)


def parse_xml_tolerant(data: bytes) -> ET.Element:
    """Document XML (OPF, NCX, container) : strict, sinon tolérant ; balises sans espace de noms conservées."""
    text = _DOCTYPE.sub("", decode(data), count=1)
    try:
        return ET.fromstring(_numeric_entities(text))
    except ET.ParseError:
        return _tolerant(re.sub(r"^\s*<\?xml[^>]*\?>", "", text))


def parse_xhtml(data: bytes) -> tuple[ET.Element, bool]:
    """(élément ``html`` normalisé, True si le XML était bien formé)."""
    text = _DOCTYPE.sub("", decode(data), count=1)
    strict = True
    try:
        root = ET.fromstring(_numeric_entities(text))
    except ET.ParseError:
        strict = False
        root = _tolerant(re.sub(r"^\s*<\?xml[^>]*\?>", "", text))
    _normalize(root)
    _strip_comments(root)
    return root, strict


def body_of(root: ET.Element) -> ET.Element:
    body = next((el for el in root.iter("body")), None)
    return body if body is not None else root


def text_of(el: ET.Element) -> str:
    return " ".join("".join(el.itertext()).split())


def parent_map(root: ET.Element) -> dict[ET.Element, ET.Element]:
    return {child: parent for parent in root.iter() for child in parent}


def remove_keep_tail(parent: ET.Element, child: ET.Element) -> None:
    _remove_keep_tail(parent, child)


def unwrap(parent: ET.Element, child: ET.Element) -> None:
    """Remplace ``child`` par son contenu (texte, enfants, queue)."""
    index = list(parent).index(child)
    kids = list(child)
    lead = child.text or ""
    if lead:
        if index > 0:
            prev = parent[index - 1]
            prev.tail = (prev.tail or "") + lead
        else:
            parent.text = (parent.text or "") + lead
    parent.remove(child)
    for offset, kid in enumerate(kids):
        parent.insert(index + offset, kid)
    tail = child.tail or ""
    if tail:
        if kids:
            kids[-1].tail = (kids[-1].tail or "") + tail
        elif index > 0:
            prev = parent[index - 1]
            prev.tail = (prev.tail or "") + tail
        else:
            parent.text = (parent.text or "") + tail


def replace_with_text(parent: ET.Element, child: ET.Element, text: str) -> None:
    """Remplace ``child`` (et tout son contenu) par du texte, en gardant sa queue."""
    index = list(parent).index(child)
    joined = text + (child.tail or "")
    parent.remove(child)
    if index > 0:
        prev = parent[index - 1]
        prev.tail = (prev.tail or "") + joined
    else:
        parent.text = (parent.text or "") + joined


def iter_elements(el: ET.Element, tag: str | None = None) -> Iterator[ET.Element]:
    for node in el.iter(tag):
        if isinstance(node.tag, str):
            yield node


def classes(el: ET.Element) -> set[str]:
    return set(el.get("class", "").lower().split())


def semantics(el: ET.Element) -> set[str]:
    """Types sémantiques (``epub:type`` et ``role`` sans préfixe ``doc-``)."""
    values = set(el.get("epub:type", "").lower().split())
    values |= {r.removeprefix("doc-") for r in el.get("role", "").lower().split()}
    return values
