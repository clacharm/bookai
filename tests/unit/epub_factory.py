"""Construction d'EPUB de test (EPUB 3 avec nav, ou EPUB 2 avec NCX), images réelles comprises."""

from __future__ import annotations

import io
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

XHTML_HEAD = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="{lang}">
<head><title>{title}</title><link rel="stylesheet" href="../styles/book.css"/></head>
<body>
"""
XHTML_TAIL = "\n</body>\n</html>\n"

SVG = """<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" width="120" height="60" viewBox="0 0 120 60">
  <rect x="5" y="5" width="110" height="50" fill="none" stroke="black"/>
  <text x="20" y="35" font-size="14">CAN bus</text>
</svg>
"""


def png_bytes(size: tuple[int, int] = (40, 30), color: str = "red") -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, "PNG")
    return buf.getvalue()


def jpeg_bytes(size: tuple[int, int] = (40, 30)) -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", size, "blue").save(buf, "JPEG")
    return buf.getvalue()


def gif_bytes() -> bytes:
    from PIL import Image

    buf = io.BytesIO()
    Image.new("P", (20, 20), 3).save(buf, "GIF")
    return buf.getvalue()


@dataclass
class Doc:
    name: str  # chemin relatif au dossier du paquet, ex. "text/ch01.xhtml"
    body: str
    title: str = ""
    linear: bool = True
    properties: str = ""


@dataclass
class EpubSpec:
    title: str = "The Test Book"
    creators: list[str] = field(default_factory=lambda: ["Ada Lovelace"])
    language: str = "en"
    date: str = "2016"
    publisher: str = "Test Press"
    rights: str = "CC BY-SA 4.0"
    identifier: str = "urn:isbn:9781593277031"
    docs: list[Doc] = field(default_factory=list)
    media: dict[str, tuple[bytes, str]] = field(default_factory=dict)  # nom -> (octets, media-type)
    cover: str | None = None  # nom d'une entrée de media
    epub2: bool = False
    nav: str | None = None  # corps du document nav (EPUB 3)
    raw_docs: dict[str, str] = field(default_factory=dict)  # nom -> XHTML complet (mal formé possible)


def _media_type(name: str) -> str:
    ext = name.rsplit(".", 1)[-1].lower()
    return {
        "png": "image/png",
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "gif": "image/gif",
        "svg": "image/svg+xml",
        "webp": "image/webp",
    }.get(ext, "application/octet-stream")


def build_epub(path: Path, spec: EpubSpec) -> Path:
    """Écrit l'EPUB décrit par ``spec`` (manifeste dans un ordre différent du spine, exprès)."""
    manifest: list[str] = []
    spine: list[str] = []
    files: dict[str, bytes] = {}
    for i, doc in enumerate(spec.docs):
        item_id = f"doc{i}"
        content = spec.raw_docs.get(doc.name)
        if content is None:
            content = XHTML_HEAD.format(lang=spec.language, title=doc.title or doc.name) + doc.body + XHTML_TAIL
        files[doc.name] = content.encode("utf-8")
        props = f' properties="{doc.properties}"' if doc.properties else ""
        manifest.append(f'<item id="{item_id}" href="{doc.name}" media-type="application/xhtml+xml"{props}/>')
        spine.append(f'<itemref idref="{item_id}"' + ("" if doc.linear else ' linear="no"') + "/>")
    for j, (name, (data, mtype)) in enumerate(spec.media.items()):
        files[name] = data
        props = ' properties="cover-image"' if name == spec.cover and not spec.epub2 else ""
        manifest.append(f'<item id="img{j}" href="{name}" media-type="{mtype or _media_type(name)}"{props}/>')
    files["styles/book.css"] = b"body { font-family: serif; } .note { border: 1px solid; }"
    manifest.append('<item id="css" href="styles/book.css" media-type="text/css"/>')
    if not spec.epub2:
        nav = spec.nav or '<nav epub:type="toc"><ol><li><a href="text/ch01.xhtml">Start</a></li></ol></nav>'
        files["nav.xhtml"] = (XHTML_HEAD.format(lang=spec.language, title="nav") + nav + XHTML_TAIL).encode()
        manifest.append('<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>')
    else:
        files["toc.ncx"] = (
            b'<?xml version="1.0"?><ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">'
            b'<navMap><navPoint id="n1"><navLabel><text>Start</text></navLabel>'
            b'<content src="text/ch01.xhtml"/></navPoint></navMap></ncx>'
        )
        manifest.append('<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>')
    creators = "".join(f"<dc:creator>{c}</dc:creator>" for c in spec.creators)
    cover_meta = ""
    if spec.cover:
        cover_id = f"img{list(spec.media).index(spec.cover)}"
        cover_meta = f'<meta name="cover" content="{cover_id}"/>'
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="{"2.0" if spec.epub2 else "3.0"}" unique-identifier="id">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="id">{spec.identifier}</dc:identifier>
    <dc:title>{spec.title}</dc:title>
    {creators}
    <dc:language>{spec.language}</dc:language>
    <dc:date>{spec.date}</dc:date>
    <dc:publisher>{spec.publisher}</dc:publisher>
    <dc:rights>{spec.rights}</dc:rights>
    <dc:description>A small book for tests.</dc:description>
    {cover_meta}
  </metadata>
  <manifest>
    {"".join(reversed(manifest))}
  </manifest>
  <spine{' toc="ncx"' if spec.epub2 else ""}>
    {"".join(spine)}
  </spine>
</package>
"""
    files["content.opf"] = opf.encode()
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr(
            "META-INF/container.xml",
            '<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
            '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>'
            "</rootfiles></container>",
        )
        for name, data in files.items():
            z.writestr("OEBPS/" + name, data, compress_type=zipfile.ZIP_DEFLATED)
    return path


def technical_book(tmp_path: Path, **overrides: object) -> Path:
    """Un petit livre technique : couverture, copyright, avant-propos, 2 chapitres, annexe, notes, index."""
    title_page = Doc("text/title.xhtml", "<h1>The Test Book</h1><p>Ada Lovelace</p><p>Test Press</p>")
    cover_page = Doc("text/cover.xhtml", '<div><img src="../images/cover.jpg" alt="cover"/></div>')
    copyright_page = Doc(
        "text/copyright.xhtml",
        "<p>Copyright © 2016 Ada Lovelace. Licensed CC BY-SA 4.0.</p><p>ISBN 978-1-59327-703-1</p>",
    )
    foreword = Doc("text/foreword.xhtml", '<h1 id="fw">FOREWORD</h1><p>Cars are computers on wheels.</p>')
    ch1 = Doc(
        "text/ch01.xhtml",
        """<section id="c1"><h1><strong><span class="big">1</span></strong><br/><strong>UNDERSTANDING THREAT MODELS</strong></h1>
<p>Threat models matter.<sup><a href="#fn1" id="ref1">1</a></sup> See <a href="#fig-anchor">Figure 1-1</a>
and <a href="ch02.xhtml#tab-anchor">Table 2-1</a> or <a href="ch02.xhtml#sec-can">the CAN section</a>.</p>
<h2 id="s11">Threat Modeling</h2>
<p>Use the <code>candump</code> tool with <em>care</em> &amp; patience: 50% of $5 {braces} ~ ^ \\.</p>
<div class="image1"><img src="../images/level0.png" alt="image"/></div>
<p><span id="fig-anchor"></span><em>Figure 1-1: Level 0 inputs</em></p>
<h3>Level 0: Bird’s-Eye View</h3>
<pre><code>$ candump can0
  can0  7E8  [20]  49➊ 02➋ 01➌ 31 47 31 5A 54 35 33 38 32 36 46 31 30 39 31 34 39 0123456789ABCDEF0123456789ABCDEF</code></pre>
<ul><li>First item<ul><li>Nested item</li></ul></li><li>Second item</li></ul>
<div class="note"><p><strong>WARNING</strong></p><p><em>Be careful with your car.</em></p></div>
<h4>Cellular</h4><p>Cell modems.</p>
</section>
<div class="footnote"><a href="#ref1" id="fn1">1</a>. A note about <em>threats</em>.</div>""",
    )
    ch2 = Doc(
        "text/ch02.xhtml",
        """<h1>Chapter 2: Bus Protocols</h1>
<h2 id="sec-can">The CAN Bus</h2>
<p>The bus is shown in the diagram below.</p>
<figure id="fig-bus"><img src="../images/bus.gif" alt="bus"/><figcaption>Figure 2-1: A bus</figcaption></figure>
<p><figure><img src="../images/diagram.svg" alt="diagram"/></figure></p>
<p><span id="tab-anchor"></span><strong>Table 2-1:</strong> DREAD Rating System</p>
<table><thead><tr><th>Rating</th><th>High (3)</th><th>Low (1)</th></tr></thead>
<tbody><tr><td><p>Damage potential</p></td><td><p>Could subvert the security system and gain full trust, ultimately taking over the environment</p></td><td><p>Could leak trivial information</p></td></tr>
<tr><td>Reproducibility</td><td colspan="2">Always reproducible by anyone, anywhere, with no special tools at all</td></tr></tbody></table>
<p>An EPUB 3 note.<a epub:type="noteref" href="#n2">2</a></p>
<aside epub:type="footnote" id="n2"><p>Second note, with a <a href="https://example.org/a_b?x=1&amp;y=2">link</a>.</p></aside>
<dl><dt>ECU</dt><dd>Electronic control unit</dd></dl>
<blockquote><p>Quoted wisdom.</p></blockquote>
<p>Math: <math xmlns="http://www.w3.org/1998/Math/MathML"><msup><mi>x</mi><mn>2</mn></msup></math>.</p>""",
    )
    appendix = Doc(
        "text/appa.xhtml",
        '<h1><span class="big">A</span><br/>TOOLS FOR CAR HACKING</h1><p>Go back to <a href="ch01.xhtml">Chapter 1</a>.</p>',
    )
    notes = Doc(
        "text/notes.xhtml",
        "<h1>Footnotes</h1><h2>Chapter 10: Something</h2>",
    )
    index = Doc(
        "text/index.xhtml",
        '<h1>INDEX</h1><p><strong>A</strong></p><p>ACM, <a href="ch01.xhtml#s11">61</a></p>'
        '<p>ALSA, <a href="ch02.xhtml#sec-can">26</a>, <a href="ch02.xhtml#sec-can">27</a></p>',
    )
    spec = EpubSpec(
        docs=[cover_page, title_page, copyright_page, foreword, ch1, ch2, appendix, notes, index],
        media={
            "images/cover.jpg": (jpeg_bytes((60, 90)), "image/jpeg"),
            "images/level0.png": (png_bytes(), "image/png"),
            "images/bus.gif": (gif_bytes(), "image/gif"),
            "images/diagram.svg": (SVG.encode(), "image/svg+xml"),
        },
        cover="images/cover.jpg",
    )
    for key, value in overrides.items():
        setattr(spec, key, value)
    return build_epub(tmp_path / "book.epub", spec)
