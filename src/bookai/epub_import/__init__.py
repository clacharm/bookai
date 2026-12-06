"""Import d'un EPUB en projet Bookai (LaTeX) : voir ``docs/plan_import_epub_traduction.md``.

    report = import_epub(Path("livre.epub"), Path("~/Mes_Livres/livre").expanduser())

Le projet produit est autonome (``book.toml``, ``livre.tex``, ``livre-import.sty``,
``chapitres/``, ``figures/``…) et compile avec ``latexmk -lualatex``.
"""

from __future__ import annotations

import datetime as dt
import importlib.metadata
import re
import shutil
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

import tomli_w

from bookai.epub_import.errors import EpubImportError
from bookai.epub_import.images import ImageStore, slugify
from bookai.epub_import.latex import convert, latex_escape, pandoc_path
from bookai.epub_import.reader import read_epub
from bookai.epub_import.style import MAIN, STYLE, babel_language
from bookai.epub_import.transform import Transformer

__all__ = ["EpubImportError", "ImportReport", "default_slug", "import_epub"]

COMPILE_COMMAND = "latexmk -lualatex -interaction=nonstopmode -file-line-error"
REPORT_FILE = "import/rapport-import.md"


@dataclass
class ChapterInfo:
    file: str
    title: str
    matter: str
    kind: str
    source: str


@dataclass
class ImportReport:
    path: str
    title: str
    language: str
    babel: str
    chapters: list[ChapterInfo] = field(default_factory=list)
    images: int = 0
    converted_images: list[str] = field(default_factory=list)
    figures: int = 0
    tables: int = 0
    code_blocks: int = 0
    footnotes: int = 0
    boxes: int = 0
    cross_references: int = 0
    external_links: int = 0
    dropped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cover: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def default_slug(epub: Path, title: str = "") -> str:
    return slugify(title or epub.stem, 48) or "livre-importe"


def _version() -> str:
    try:
        return importlib.metadata.version("bookai")
    except importlib.metadata.PackageNotFoundError:  # pragma: no cover
        return "dev"


def _check_dest(dest: Path) -> None:
    if dest.exists() and (not dest.is_dir() or any(dest.iterdir())):
        raise EpubImportError(f"Le dossier de destination existe déjà et n'est pas vide : {dest}")


def import_epub(epub: Path, dest: Path, *, git_init: bool = True) -> ImportReport:
    """Crée le projet ``dest`` à partir de ``epub`` ; supprime ``dest`` en cas d'échec."""
    epub = epub.expanduser()
    dest = dest.expanduser()
    if not epub.is_file():
        raise EpubImportError(f"Fichier introuvable : {epub}")
    _check_dest(dest)
    pandoc_path()  # échec immédiat et clair si pandoc manque
    book = read_epub(epub)
    created = not dest.exists()
    dest.mkdir(parents=True, exist_ok=True)
    try:
        report = _build(book, epub, dest)
    except Exception:
        if created:
            shutil.rmtree(dest, ignore_errors=True)
        else:
            for child in dest.iterdir():
                shutil.rmtree(child, ignore_errors=True) if child.is_dir() else child.unlink(missing_ok=True)
        raise
    if git_init:
        from bookai.templates.registry import _git_init

        _git_init(dest)
    return report


def _build(book: Any, epub: Path, dest: Path) -> ImportReport:
    md = book.metadata
    store = ImageStore(dest, book.files)
    cover_rel: str | None = None
    if book.cover_image:
        record = store.add(book.cover_image, "", fixed_name="couverture")
        cover_rel = record.target or None
    conv = Transformer(book, store).run()
    files = convert(conv)

    babel = babel_language(md.language)
    warnings = list(conv.warnings)
    if babel is None:
        if md.language:
            warnings.append(f"langue « {md.language} » inconnue de bookai : babel en anglais")
        babel = "english"
    if conv.malformed:
        warnings.append(
            f"{len(conv.malformed)} document(s) XHTML mal formé(s), lus en mode tolérant : "
            + ", ".join(conv.malformed[:5])
        )
    if book.skipped_nonlinear:
        warnings.append(f"{len(book.skipped_nonlinear)} document(s) hors ordre de lecture (linear=no) ignoré(s)")

    for ch in conv.chapters:
        path = dest / ch.file
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f"% Importé de l'EPUB ({ch.source}) par bookai import-epub : à relire.\n" + files[ch.file],
            encoding="utf-8",
        )

    def includes(matter: str) -> str:
        return "".join(f"\\include{{{c.file[:-4]}}}\n" for c in conv.chapters if c.matter == matter)

    front_untitled = "".join(
        f"\\include{{{c.file[:-4]}}}\n" for c in conv.chapters if c.matter == "front" and c.heading is None
    )
    front = "".join(
        f"\\include{{{c.file[:-4]}}}\n" for c in conv.chapters if c.matter == "front" and c.heading is not None
    )
    appendix = includes("appendix")
    back = includes("back")
    title = md.title or epub.stem
    author = " \\and ".join(latex_escape(c) for c in md.creators)
    date_line = "\\\\ ".join(latex_escape(x) for x in [md.publisher, str(md.year or md.date or "")] if x)
    full_title = latex_escape(title) + (f"\\\\[0.5em]\\large {latex_escape(md.subtitle)}" if md.subtitle else "")
    main_tex = (
        MAIN.replace("@DATE@", dt.date.today().isoformat())
        .replace("@SOURCE@", latex_escape(epub.name))
        .replace("@BABEL@", babel)
        .replace("@TITLE@", full_title)
        .replace("@AUTHOR@", author)
        .replace("@DATELINE@", date_line)
        .replace("@PDFTITLE@", latex_escape(title))
        .replace("@PDFAUTHOR@", latex_escape(", ".join(md.creators)))
        .replace("@COVER@", f"\\LivreCouverture{{{cover_rel}}}\n" if cover_rel else "")
        .replace("@FRONT_UNTITLED@", front_untitled)
        .replace("@FRONT@", front)
        .replace("@MAIN@", includes("main"))
        .replace("@APPENDIX@", ("\n\\appendix\n" + appendix) if appendix else "")
        .replace("@BACK@", ("\n\\backmatter\n" + back) if back else "")
    )
    (dest / "livre.tex").write_text(main_tex, encoding="utf-8")
    (dest / "livre-import.sty").write_text(STYLE, encoding="utf-8")
    for folder in ("figures", "build"):
        (dest / folder).mkdir(exist_ok=True)

    from bookai.templates.registry import GITIGNORE

    (dest / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    _write_book_toml(dest, md, title, cover_rel, epub)
    (dest / "README.md").write_text(
        f"# {title}\n\nProjet créé par `bookai import-epub` à partir de `{epub.name}`.\n"
        f"Compilation : `{COMPILE_COMMAND} livre.tex` (ou `bookai compile`).\n"
        f"Rapport d'import : `{REPORT_FILE}`.\n",
        encoding="utf-8",
    )
    images = [r for r in store.records.values() if r.target]
    report = ImportReport(
        path=str(dest),
        title=title,
        language=md.language,
        babel=babel,
        chapters=[ChapterInfo(c.file, c.title, c.matter, c.kind, c.source) for c in conv.chapters],
        images=len(images),
        converted_images=[f"{r.source} ({r.original_format}) → {r.target}" for r in images if r.converted],
        figures=conv.stats.figures,
        tables=conv.stats.tables,
        code_blocks=conv.stats.code_blocks,
        footnotes=conv.stats.footnotes,
        boxes=conv.stats.boxes,
        cross_references=conv.stats.xrefs,
        external_links=conv.stats.links,
        dropped=conv.dropped,
        warnings=warnings,
        cover=cover_rel,
    )
    _write_report(dest, report, epub)
    return report


def _write_book_toml(dest: Path, md: Any, title: str, cover: str | None, epub: Path) -> None:
    project: dict[str, Any] = {"name": title, "type": "single-book", "language": md.language or "en"}
    if md.creators:
        project["author"] = ", ".join(md.creators)
    if md.rights:
        project["license"] = md.rights
    if md.subtitle:
        project["subtitle"] = md.subtitle
    if md.year:
        project["year"] = md.year
    library: dict[str, Any] = {"title": title, "kind": "livre"}
    if cover:
        library["cover"] = cover
    if md.subjects:
        library["keywords"] = md.subjects[:20]
    meta: dict[str, Any] = {
        "source": "epub",
        "epub_file": epub.name,
        "imported": dt.date.today().isoformat(),
        "importer": f"bookai {_version()}",
    }
    for key in ("isbn", "identifier", "publisher", "date", "description"):
        value = getattr(md, key)
        if value:
            meta[key] = value[:2000]
    data = {
        "project": project,
        "structure": {"mode": "mono-volume"},
        "formats": {"primary": "latex", "exports": ["pdf"]},
        "latex": {"main": "livre.tex", "compiler": "latexmk", "command": COMPILE_COMMAND},
        "library": library,
        "meta": meta,
    }
    (dest / "book.toml").write_text(tomli_w.dumps(data), encoding="utf-8")


def _write_report(dest: Path, r: ImportReport, epub: Path) -> None:
    matters = {"front": "liminaire", "main": "corps", "appendix": "annexe", "back": "fin"}
    lines = [
        f"# Rapport d'import EPUB — {r.title}",
        "",
        f"- Source : `{epub.name}` ({dt.date.today().isoformat()}, bookai {_version()})",
        f"- Langue : {r.language or '?'} (babel : {r.babel})",
        f"- Chapitres : {len(r.chapters)} ; figures légendées : {r.figures} ; tableaux : {r.tables} ; "
        f"blocs de code : {r.code_blocks}",
        f"- Notes : {r.footnotes} ; encadrés : {r.boxes} ; renvois numérotés : {r.cross_references} ; "
        f"liens externes : {r.external_links}",
        f"- Images écrites : {r.images} (dont {len(r.converted_images)} converties) ; "
        f"couverture : {r.cover or 'aucune'}",
        "",
        "## Chapitres",
        "",
        "| Fichier | Partie | Titre | Source |",
        "|---|---|---|---|",
    ]
    lines += [
        f"| `{c.file}` | {matters.get(c.matter, c.matter)} | {c.title or '(sans titre)'} | `{c.source}` |"
        for c in r.chapters
    ]
    for heading, items in (
        ("Images converties", r.converted_images),
        ("Écarté ou perdu", r.dropped),
        ("Avertissements", r.warnings),
    ):
        if items:
            lines += ["", f"## {heading}", ""] + [f"- {re.sub(r'\s+', ' ', i)}" for i in items]
    lines += [
        "",
        "## Toujours perdu",
        "",
        "- la mise en forme CSS (polices, couleurs, marges) et le formatage à l'intérieur des blocs de code ;",
        "- les numéros de page et l'index (pas de `\\index` reconstruit) ;",
        "- audio, vidéo, scripts, SVG en ligne complexes.",
        "",
    ]
    path = dest / REPORT_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines), encoding="utf-8")
