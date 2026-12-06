"""Lecture d'un EPUB : conteneur, OPF (métadonnées, manifeste, spine), couverture.

L'archive est lue en mémoire, entrée par entrée et par nom : rien n'est extrait
tel quel sur le disque (les images sont renommées à l'écriture), ce qui écarte
les chemins hostiles ; la taille décompressée totale est plafonnée.
"""

from __future__ import annotations

import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET

from bookai.epub_import.errors import EpubImportError
from bookai.epub_import.html_tree import local, parse_xml_tolerant

MAX_ENTRIES = 20000
MAX_TOTAL_BYTES = 1024 * 1024 * 1024  # 1 Gio décompressé
XHTML_TYPES = {"application/xhtml+xml", "text/html", "application/xml", "text/xml"}


@dataclass
class Metadata:
    title: str = ""
    subtitle: str = ""
    creators: list[str] = field(default_factory=list)
    language: str = ""
    date: str = ""
    publisher: str = ""
    rights: str = ""
    identifier: str = ""
    isbn: str = ""
    description: str = ""
    subjects: list[str] = field(default_factory=list)

    @property
    def year(self) -> int | None:
        m = re.search(r"\b(1[5-9]\d\d|2\d\d\d)\b", self.date)
        return int(m.group(1)) if m else None


@dataclass
class ManifestItem:
    id: str
    path: str  # chemin complet dans l'archive
    media_type: str
    properties: set[str] = field(default_factory=set)


@dataclass
class EpubBook:
    source: Path
    files: dict[str, bytes]
    metadata: Metadata
    manifest: dict[str, ManifestItem]
    spine: list[ManifestItem]  # documents linéaires, dans l'ordre de lecture
    nav_path: str | None = None
    cover_image: str | None = None
    cover_pages: set[str] = field(default_factory=set)  # documents qui ne sont que la couverture
    skipped_nonlinear: list[str] = field(default_factory=list)

    def read(self, path: str) -> bytes | None:
        return self.files.get(path)


def resolve(base_doc: str, href: str) -> tuple[str, str]:
    """(chemin dans l'archive, fragment) d'un lien relatif au document ``base_doc``."""
    parts = urlsplit(href)
    path = unquote(parts.path)
    target = posixpath.normpath(posixpath.join(posixpath.dirname(base_doc), path)) if path else base_doc
    return target.lstrip("/"), unquote(parts.fragment)


def is_external(href: str) -> bool:
    return bool(re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*:", href)) and not href.lower().startswith("file:")


def _read_zip(path: Path) -> dict[str, bytes]:
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise EpubImportError(f"Fichier EPUB illisible ({exc})") from exc
    with archive:
        infos = [i for i in archive.infolist() if not i.is_dir()]
        if len(infos) > MAX_ENTRIES:
            raise EpubImportError(f"Archive trop grande : {len(infos)} entrées")
        if sum(i.file_size for i in infos) > MAX_TOTAL_BYTES:
            raise EpubImportError("Archive trop grande une fois décompressée (plus de 1 Gio)")
        files: dict[str, bytes] = {}
        for info in infos:
            try:
                files[info.filename.lstrip("/")] = archive.read(info)
            except (zipfile.BadZipFile, OSError, NotImplementedError) as exc:
                raise EpubImportError(f"Entrée illisible dans l'EPUB : {info.filename} ({exc})") from exc
    return files


def _text(el: ET.Element | None) -> str:
    return " ".join("".join(el.itertext()).split()) if el is not None else ""


def _metadata(meta: ET.Element | None) -> Metadata:
    md = Metadata()
    if meta is None:
        return md
    refines: dict[str, dict[str, str]] = {}
    for el in meta:
        if local(el.tag) == "meta" and el.get("refines") and el.get("property"):
            refines.setdefault(el.get("refines", "").lstrip("#"), {})[el.get("property", "")] = _text(el)
    titles: list[tuple[str, str]] = []
    for el in meta:
        name, value = local(el.tag), _text(el)
        if not value:
            continue
        if name == "title":
            kind = refines.get(el.get("id", ""), {}).get("title-type", "")
            titles.append((kind, value))
        elif name == "creator":
            role = refines.get(el.get("id", ""), {}).get("role", "") or _attr(el, "role")
            if role in ("", "aut", "author"):
                md.creators.append(value)
        elif name == "language" and not md.language:
            md.language = value
        elif name == "date" and not md.date:
            md.date = value
        elif name == "publisher" and not md.publisher:
            md.publisher = value
        elif name == "rights" and not md.rights:
            md.rights = value
        elif name == "description" and not md.description:
            md.description = " ".join(re.sub(r"<[^>]+>", " ", value).split())
        elif name == "subject":
            md.subjects.append(value)
        elif name == "identifier":
            if not md.identifier:
                md.identifier = value
            digits = re.sub(r"[^0-9Xx]", "", value)
            if ("isbn" in value.lower() or _attr(el, "scheme").lower() == "isbn" or len(digits) in (10, 13)) and len(
                digits
            ) in (10, 13):
                md.isbn = md.isbn or digits
    main = [v for k, v in titles if k in ("", "main")]
    md.title = main[0] if main else (titles[0][1] if titles else "")
    md.subtitle = next((v for k, v in titles if k == "subtitle"), "")
    return md


def _attr(el: ET.Element, name: str) -> str:
    """Attribut sans tenir compte de l'espace de noms (``opf:role``, ``role``)."""
    for key, value in el.attrib.items():
        if local(key) == name:
            return value
    return ""


def _image_only(doc: bytes) -> str | None:
    """Pour une page de couverture : l'image qu'elle affiche si elle n'a presque pas de texte."""
    text = re.sub(rb"<[^>]+>", b" ", re.sub(rb"(?s)<head.*?</head>", b"", doc))
    if len(b"".join(text.split())) > 40:
        return None
    m = re.search(rb"""<(?:img|image)\b[^>]*?(?:src|href)\s*=\s*["']([^"']+)["']""", doc)
    return m.group(1).decode("utf-8", "replace") if m else None


def read_epub(path: Path) -> EpubBook:
    files = _read_zip(path)
    container = files.get("META-INF/container.xml")
    if container is None:
        raise EpubImportError("Ce fichier n'est pas un EPUB (META-INF/container.xml absent)")
    root = parse_xml_tolerant(container)
    opf_path = next((el.get("full-path", "") for el in root.iter() if local(el.tag) == "rootfile"), "")
    opf_bytes = files.get(opf_path)
    if opf_bytes is None:
        raise EpubImportError(f"Paquet OPF introuvable : {opf_path or '(non déclaré)'}")
    opf = parse_xml_tolerant(opf_bytes)
    meta_el = next((el for el in opf if local(el.tag) == "metadata"), None)
    metadata = _metadata(meta_el)

    manifest: dict[str, ManifestItem] = {}
    for el in opf.iter():
        if local(el.tag) == "item" and el.get("id") and el.get("href"):
            target, _ = resolve(opf_path, el.get("href", ""))
            manifest[el.get("id", "")] = ManifestItem(
                id=el.get("id", ""),
                path=target,
                media_type=el.get("media-type", ""),
                properties=set(el.get("properties", "").split()),
            )
    spine: list[ManifestItem] = []
    skipped: list[str] = []
    for el in opf.iter():
        if local(el.tag) != "itemref":
            continue
        item = manifest.get(el.get("idref", ""))
        if item is None or item.path not in files:
            continue
        if item.media_type not in XHTML_TYPES and not item.path.lower().endswith((".xhtml", ".html", ".htm")):
            continue
        if el.get("linear", "yes").lower() == "no":
            skipped.append(item.path)
            continue
        spine.append(item)
    if not spine:
        raise EpubImportError("L'EPUB ne contient aucun document lisible dans son ordre de lecture (spine vide)")

    nav = next((i.path for i in manifest.values() if "nav" in i.properties), None)
    cover = next((i.path for i in manifest.values() if "cover-image" in i.properties), None)
    if cover is None and meta_el is not None:
        for el in meta_el:
            if local(el.tag) == "meta" and el.get("name") == "cover":
                item = manifest.get(el.get("content", ""))
                if item is not None:
                    cover = item.path
    cover_pages: set[str] = set()
    guide_cover = [
        resolve(opf_path, el.get("href", ""))[0]
        for el in opf.iter()
        if local(el.tag) == "reference" and el.get("type", "").lower() == "cover"
    ]
    for item in spine[:3]:  # la couverture est au début du livre
        shown = _image_only(files[item.path])
        if shown is None:
            continue
        shown_path, _ = resolve(item.path, shown)
        if item.path in guide_cover or shown_path == cover or "cover" in item.path.lower() or cover is None:
            cover_pages.add(item.path)
            cover = cover or shown_path
    if cover is not None and cover not in files:
        cover = None
    return EpubBook(
        source=path,
        files=files,
        metadata=metadata,
        manifest=manifest,
        spine=[i for i in spine if i.path != nav or len(spine) == 1],
        nav_path=nav,
        cover_image=cover,
        cover_pages=cover_pages,
        skipped_nonlinear=skipped,
    )
