"""Images d'un EPUB : format réel, nom lisible dans ``figures/``, conversion vers un format que LaTeX lit.

LuaLaTeX lit PNG, JPEG et PDF. Le format est lu dans les octets (une image
« .jpg » peut être un PNG) ; SVG → PDF (rsvg-convert, sinon inkscape),
WebP, GIF, BMP, TIFF… → PNG (Pillow, sinon magick ou sips).
"""

from __future__ import annotations

import io
import re
import shutil
import subprocess
import tempfile
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

KEPT = {"png", "jpg", "pdf"}


def sniff(data: bytes) -> str:
    """Format d'après les premiers octets : png, jpg, gif, webp, svg, pdf, bmp, tiff, avif ou inconnu."""
    head = data[:512]
    if head.startswith(b"\x89PNG"):
        return "png"
    if head.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if head.startswith((b"GIF87a", b"GIF89a")):
        return "gif"
    if head.startswith(b"RIFF") and head[8:12] == b"WEBP":
        return "webp"
    if head.startswith(b"%PDF"):
        return "pdf"
    if head.startswith(b"BM"):
        return "bmp"
    if head.startswith((b"II*\x00", b"MM\x00*")):
        return "tiff"
    if head[4:12] in (b"ftypavif", b"ftypheic", b"ftypmif1"):
        return "avif"
    if b"<svg" in data[:4096].lower():
        return "svg"
    return "unknown"


def slugify(text: str, max_len: int = 40) -> str:
    text = re.sub(r"\b(\w)['’]", r"\1 ", text)  # élision (d’ensemble) ; « Hacker’s » → hackers
    text = re.sub(r"['’]", "", text)
    text = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:max_len].rstrip("-")


def _run(cmd: list[str]) -> bool:
    try:
        result = subprocess.run(cmd, capture_output=True, timeout=120, check=False)  # noqa: S603
    except (OSError, subprocess.TimeoutExpired):
        return False
    return result.returncode == 0


def svg_to_pdf(data: bytes, out: Path) -> bool:
    with tempfile.TemporaryDirectory(prefix="bookai-svg-") as tmp:
        src = Path(tmp) / "image.svg"
        src.write_bytes(data)
        if shutil.which("rsvg-convert") and _run(["rsvg-convert", "-f", "pdf", "-o", str(out), str(src)]):
            return out.is_file() and out.stat().st_size > 0
        if shutil.which("inkscape") and _run(["inkscape", str(src), "--export-type=pdf", f"--export-filename={out}"]):
            return out.is_file()
    return False


def raster_to_png(data: bytes, out: Path) -> bool:
    try:
        from PIL import Image
    except ImportError:  # pragma: no cover - Pillow est une dépendance
        Image = None  # type: ignore[assignment]  # noqa: N806
    if Image is not None:
        try:
            with Image.open(io.BytesIO(data)) as img:
                img.seek(0)  # première image d'un GIF animé
                frame = img.convert("RGBA") if img.mode in ("P", "LA", "PA") or "transparency" in img.info else img
                if frame.mode not in ("RGB", "RGBA", "L"):
                    frame = frame.convert("RGB")
                frame.save(out, "PNG")
            return True
        except (OSError, ValueError, SyntaxError):
            pass
    with tempfile.TemporaryDirectory(prefix="bookai-img-") as tmp:
        src = Path(tmp) / "image.bin"
        src.write_bytes(data)
        if shutil.which("magick") and _run(["magick", f"{src}[0]", str(out)]):
            return out.is_file()
        if shutil.which("sips") and _run(["sips", "-s", "format", "png", str(src), "--out", str(out)]):
            return out.is_file()
    return False


@dataclass
class ImageRecord:
    source: str  # chemin dans l'archive
    target: str  # chemin relatif au projet (figures/…), vide si l'image n'a pas pu être écrite
    original_format: str
    converted: bool = False
    error: str = ""
    width_px: int = 0


@dataclass
class ImageStore:
    """Écrit chaque image de l'archive une seule fois dans ``figures/`` du projet."""

    project: Path
    files: dict[str, bytes]
    records: dict[str, ImageRecord] = field(default_factory=dict)
    _names: set[str] = field(default_factory=set)
    _counters: dict[str, int] = field(default_factory=dict)

    def add(self, source: str, folder: str, hint: str = "", fixed_name: str | None = None) -> ImageRecord:
        """Image ``source`` de l'archive → ``figures/<folder>/<nn>-<hint>.<ext>`` (ou ``fixed_name``)."""
        if source in self.records:
            return self.records[source]
        data = self.files.get(source)
        if data is None:
            record = ImageRecord(source, "", "absent", error="image absente de l'archive")
            self.records[source] = record
            return record
        fmt = sniff(data)
        ext = fmt if fmt in KEPT else ("pdf" if fmt == "svg" else "png")
        if fixed_name:
            rel = f"figures/{fixed_name}.{ext}"
        else:
            self._counters[folder] = self._counters.get(folder, 0) + 1
            stem = slugify(hint) or slugify(Path(source).stem) or "image"
            rel = f"figures/{folder}/{self._counters[folder]:02d}-{stem}.{ext}"
            base, n = rel, 2
            while rel in self._names:
                rel = base.replace(f".{ext}", f"-{n}.{ext}")
                n += 1
        self._names.add(rel)
        out = self.project / rel
        out.parent.mkdir(parents=True, exist_ok=True)
        record = ImageRecord(source, rel, fmt)
        if fmt in KEPT:
            out.write_bytes(data)
        elif fmt == "svg":
            record.converted = True
            if not svg_to_pdf(data, out):
                record.target, record.error = "", "SVG non converti (installez rsvg-convert ou inkscape)"
        elif fmt == "unknown":
            record.target, record.error = "", "format d'image inconnu"
        else:
            record.converted = True
            if not raster_to_png(data, out):
                record.target, record.error = "", f"image {fmt.upper()} non convertie en PNG"
        if record.target and ext in {"png", "jpg"}:
            record.width_px = _pixel_width(out)
        self.records[source] = record
        return record


def _pixel_width(path: Path) -> int:
    try:
        from PIL import Image

        with Image.open(path) as img:
            return int(img.size[0])
    except (ImportError, OSError, ValueError):
        return 0
