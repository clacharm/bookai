"""Bibliothèque : livrables (PDF, liseuse, EPUB), couverture et mots-clés de chaque livre."""

from __future__ import annotations

import hashlib
import logging
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import tomlkit

from bookai.compile_runner import title_to_filename
from bookai.config import BookaiConfig, load_book_toml
from bookai.titles import main_text, resolve_title

logger = logging.getLogger(__name__)

COVER_NAMES = ("couverture", "cover")
COVER_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
COVER_CACHE = Path("build") / "cover.png"
_HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")
_COL_PRINCIPAL = re.compile(r"\\definecolor\{colPrincipal\}\{HTML\}\{([0-9A-Fa-f]{6})\}")


@dataclass
class Deliverables:
    """Chemins (relatifs au projet) des livrables existants ; None si absent."""

    pdf: str | None = None
    liseuse: str | None = None
    epub: str | None = None

    def as_dict(self) -> dict[str, str | None]:
        return {"pdf": self.pdf, "liseuse": self.liseuse, "epub": self.epub}


KINDS = ("livre", "fascicule", "article", "autre")


def detect_kind(project_dir: Path, cfg: BookaiConfig) -> str:
    """Type du document : [library].kind, sinon déduit de la classe et du style du .tex principal."""
    if cfg.library.kind:
        return cfg.library.kind
    text = main_text(project_dir, cfg)
    cls = re.search(r"\\documentclass(?:\[[^\]]*\])?\{(\w+)\}", text)
    doc_class = cls.group(1) if cls else ""
    if doc_class == "book" or "\\LivreMakeTitle" in text:
        return "livre"
    if "livre-fascicule" in text or "\\coursnom" in text or "\\fairetitre" in text or "fascicule" in project_dir.name:
        return "fascicule"
    if doc_class == "article":
        # Un « article » GEII de cours (CM/TD/TP, Pedagogie/) est un fascicule ; sinon un vrai article.
        return "fascicule" if "Pedagogie" in project_dir.parts else "article"
    return "livre" if doc_class in ("report", "memoir") else "autre"


@dataclass
class LibraryBook:
    title: str
    kind: str
    subtitle: str | None
    author: str | None
    keywords: list[str]
    color: str
    deliverables: Deliverables
    has_cover: bool
    collection: str | None = None
    parent_collection: str | None = None  # collection mère d'une sous-collection
    collection_rank: int | None = None  # rang de la sous-collection dans sa collection mère
    volume: int | None = None  # rang dans la collection (tri)
    volume_label: str | None = None  # « Tome 3 », « Livre 1 »…
    volume_dir: str | None = None  # dossier du tome dans un projet multi-volume
    extra: dict[str, object] = field(default_factory=dict)
    # Traductions (une pastille par langue sur la carte de l'original)
    translations: list[dict[str, object]] = field(default_factory=list)
    # PDF de la version étudiant du volume relié (chemin relatif au projet)
    student_pdf: str | None = None


def student_pdf(project_dir: Path, cfg: BookaiConfig) -> str | None:
    """PDF publié de la version étudiant (« … (version étudiant).pdf »), sinon celui de la tâche."""
    from bookai import series

    student = series.student_version(project_dir, cfg, project_dir / cfg.latex.main)
    if student is None:
        return None
    titled = (project_dir / cfg.latex.main).parent / f"{title_to_filename(student.title)}.pdf"
    return _first_existing(project_dir, titled, student.pdf)


def translation_cards(project_dir: Path, cfg: BookaiConfig) -> list[dict[str, object]]:
    """Langue, titre traduit, PDF et EPUB publiés (chemins relatifs au projet), avancement."""
    from bookai.compile_runner import title_to_filename
    from bookai.titles import compilation_title, translation_title

    cards: list[dict[str, object]] = []
    for t in cfg.translations:
        main = project_dir / t.main
        stem = title_to_filename(compilation_title(project_dir, cfg, main) or "")
        published = main.parent / f"{stem}.pdf" if stem else None
        compiled = project_dir / t.pdf if t.pdf else main.with_suffix(".pdf")
        pdf = _first_existing(project_dir, *(p for p in (published, compiled) if p is not None))
        epub_file = project_dir / "epub" / f"{stem}.epub" if stem else None
        cards.append(
            {
                "lang": t.lang,
                "title": translation_title(project_dir, cfg, t)[0],
                "pdf": pdf,
                "epub": epub_file.relative_to(project_dir).as_posix() if epub_file and epub_file.is_file() else None,
                "translated": t.translated,
                "total": t.total,
            }
        )
    return cards


def _first_existing(project_dir: Path, *candidates: Path) -> str | None:
    """Candidat existant le PLUS RÉCENT (un ancien PDF titré ne doit pas masquer une compilation récente)."""
    existing = [p for p in candidates if p.is_file()]
    if not existing:
        return None
    newest = max(existing, key=lambda p: p.stat().st_mtime)
    return newest.relative_to(project_dir).as_posix()


_LISEUSE_MARKERS = ("(liseuse)", "-ereader")
_STUDENT_MARKERS = ("(version étudiant)", "-etudiant", "_etudiant")


def _is_liseuse(name: str) -> bool:
    return any(marker in name for marker in _LISEUSE_MARKERS)


def _newest_loose_pdf(directory: Path, *, liseuse: bool) -> Path | None:
    """PDF le plus récent d'un dossier, hors intermédiaires (``__*``) : repli pour les noms libres."""
    pdfs = [
        p
        for p in directory.glob("*.pdf")
        if p.is_file()
        and not p.name.startswith("__")
        and _is_liseuse(p.name) == liseuse
        and not any(marker in p.name for marker in _STUDENT_MARKERS)  # version étudiant : à part
    ]
    return max(pdfs, key=lambda p: p.stat().st_mtime, default=None)


def find_deliverables(project_dir: Path, cfg: BookaiConfig, *, is_volume: bool = False) -> Deliverables:
    """Livrables d'un livre : nommés d'après le titre, repli sur l'ancien nommage (<main>.pdf).

    Pour un tome d'un projet multi-volume, l'EPUB du projet n'est pas attribué au hasard : seuls les
    EPUB portant le nom du tome (ou rangés dans son dossier) comptent.
    """
    from bookai.titles import compilation_title

    main = project_dir / cfg.latex.main
    stem = title_to_filename(resolve_title(project_dir, cfg)[0])
    published = title_to_filename(compilation_title(project_dir, cfg, main) or "")  # « Titre – Série – Tome N »
    # Un PDF au nom libre n'est qu'un repli : dans un dossier à plusieurs documents (kits d'un recueil),
    # le plus récent n'est pas forcément le livre.
    pdf = _first_existing(
        project_dir,
        *([main.parent / f"{published}.pdf"] if published and published != stem else []),
        main.parent / f"{stem}.pdf",
        main.with_suffix(".pdf"),
    ) or _first_existing(project_dir, *filter(None, [_newest_loose_pdf(main.parent, liseuse=False)]))
    liseuse = _first_existing(
        project_dir,
        main.parent / f"{stem} (liseuse).pdf",
        main.parent / f"{main.stem}-ereader.pdf",
    ) or _first_existing(project_dir, *filter(None, [_newest_loose_pdf(main.parent, liseuse=True)]))
    epub_dir = (main.parent if is_volume else project_dir) / "epub"
    epub = _first_existing(project_dir, epub_dir / f"{stem}.epub", epub_dir / f"{main.stem}.epub")
    if epub is None and epub_dir.is_dir():
        epub = _first_existing(project_dir, *sorted(epub_dir.glob("*.epub")))
    return Deliverables(pdf=pdf, liseuse=liseuse, epub=epub)


_SOURCE_SUFFIXES = frozenset({".tex", ".bib", ".sty", ".cls"})
_NOT_SOURCES = frozenset({"build", "epub", "node_modules", "__pycache__"})
_MTIME_SLACK = 2.0  # secondes : copie, synchronisation Dropbox, système de fichiers


def _newest_source(directory: Path, *, recursive: bool) -> float:
    """mtime de la source LaTeX la plus récente, hors dossiers cachés ou de construction.

    ``book.toml`` n'en fait pas partie : la Bibliothèque y écrit les mots-clés sans rien changer au PDF.
    """
    newest = 0.0
    for root, dirs, files in os.walk(directory):
        dirs[:] = [d for d in dirs if recursive and not d.startswith(".") and d not in _NOT_SOURCES]
        for name in files:
            if os.path.splitext(name)[1] in _SOURCE_SUFFIXES:
                try:
                    newest = max(newest, os.stat(os.path.join(root, name)).st_mtime)
                except OSError:
                    continue
    return newest


def pdf_outdated(project_dir: Path, pdf: Path, *, volume_dir: Path | None = None) -> bool:
    """Vrai si une source (.tex, .bib, .sty, .cls) est plus récente que le PDF.

    Pour un tome : ses propres sources, plus les fichiers partagés posés à la racine du projet ;
    les autres tomes n'entrent pas en compte.
    """
    if volume_dir is None:
        newest = _newest_source(project_dir, recursive=True)
    else:
        newest = max(_newest_source(volume_dir, recursive=True), _newest_source(project_dir, recursive=False))
    return newest > pdf.stat().st_mtime + _MTIME_SLACK


def spine_color(project_dir: Path, cfg: BookaiConfig, volume_dir: Path | None = None) -> str:
    """Couleur de tranche : [library].color, sinon colPrincipal du livre, sinon dérivée du titre."""
    if cfg.library.color and _HEX_COLOR.match(cfg.library.color):
        return cfg.library.color.upper()
    sty = next(
        (d / "livre-couleur.sty" for d in (volume_dir, project_dir) if d and (d / "livre-couleur.sty").is_file()), None
    )
    if sty is not None:
        match = _COL_PRINCIPAL.search(sty.read_text(encoding="utf-8", errors="replace"))
        if match:
            return f"#{match.group(1).upper()}"
    hue = int(hashlib.sha1(cfg.project.name.encode()).hexdigest()[:4], 16) % 360  # noqa: S324
    return _hsl_to_hex(hue, 0.45, 0.32)


def _hsl_to_hex(h: int, s: float, lightness: float) -> str:
    import colorsys

    r, g, b = colorsys.hls_to_rgb(h / 360, lightness, s)
    return f"#{round(r * 255):02X}{round(g * 255):02X}{round(b * 255):02X}"


def find_cover_image(project_dir: Path, cfg: BookaiConfig, volume_dir: Path | None = None) -> Path | None:
    """Image de couverture explicite : [library].cover, sinon figures/couverture.* (du tome, puis du projet)."""
    candidates: list[Path] = []
    if cfg.library.cover:
        candidates.append(project_dir / cfg.library.cover)
    for base in (volume_dir, project_dir) if volume_dir else (project_dir,):
        for name in COVER_NAMES:
            candidates.extend(base / "figures" / f"{name}{ext}" for ext in COVER_SUFFIXES)
    root = project_dir.resolve()
    for path in candidates:
        resolved = path.resolve()
        if resolved.is_file() and resolved.is_relative_to(root):
            return resolved
    return None


def render_pdf_cover(pdf: Path, target: Path) -> bool:
    """Page 1 du PDF en PNG (pdftoppm) ; remet le cache à jour si le PDF est plus récent."""
    if target.is_file() and target.stat().st_mtime >= pdf.stat().st_mtime:
        return True
    binary = shutil.which("pdftoppm")
    if binary is None:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    prefix = target.with_suffix("")
    try:
        subprocess.run(  # noqa: S603
            [binary, "-png", "-r", "60", "-f", "1", "-l", "1", "-singlefile", str(pdf), str(prefix)],
            check=True,
            capture_output=True,
            timeout=60,
        )
    except (subprocess.SubprocessError, OSError) as exc:
        logger.warning("Couverture de %s impossible : %s", pdf, exc)
        return False
    return target.is_file()


def cover_path(
    project_dir: Path,
    cfg: BookaiConfig,
    deliverables: Deliverables | None = None,
    volume_dir: Path | None = None,
) -> Path | None:
    """Fichier image de la couverture (explicite, sinon vignette du PDF), ou None."""
    explicit = find_cover_image(project_dir, cfg, volume_dir)
    if explicit is not None:
        return explicit
    deliverables = deliverables or find_deliverables(project_dir, cfg, is_volume=volume_dir is not None)
    source = deliverables.pdf or deliverables.liseuse
    if source is None:
        return None
    target = (volume_dir or project_dir) / COVER_CACHE
    return target if render_pdf_cover(project_dir / source, target) else None


def _book(project_dir: Path, cfg: BookaiConfig, volume_dir: Path | None = None) -> LibraryBook:
    deliverables = find_deliverables(project_dir, cfg, is_volume=volume_dir is not None)
    has_cover = find_cover_image(project_dir, cfg, volume_dir) is not None or (
        (deliverables.pdf or deliverables.liseuse) is not None
    )
    title, subtitle = resolve_title(project_dir, cfg)
    return LibraryBook(
        title=title,
        kind=detect_kind(project_dir, cfg),
        subtitle=subtitle,
        author=cfg.project.author,
        keywords=cfg.library.keywords,
        color=spine_color(project_dir, cfg, volume_dir),
        deliverables=deliverables,
        has_cover=has_cover,
        collection=cfg.library.collection,
        parent_collection=cfg.library.parent_collection or None,
        collection_rank=cfg.library.collection_rank,
        volume=cfg.library.volume,
        volume_label=f"{cfg.library.volume_word or 'Tome'} {cfg.library.volume}"
        if cfg.library.volume is not None
        else None,
        translations=translation_cards(project_dir, cfg) if volume_dir is None else [],
        student_pdf=student_pdf(project_dir, cfg),
    )


def describe(project_dir: Path) -> LibraryBook:
    """Fiche bibliothèque d'un livre (sans rendre de couverture : ``has_cover`` = image connue)."""
    return _book(project_dir, load_book_toml(project_dir / "book.toml"))


_VOLUME_LABEL = re.compile(r"^(?P<word>[A-Za-zÀ-ÿ]+)[-_ ]?0*(?P<num>\d+)")


def volume_label(volume_dir_name: str) -> tuple[str, int] | None:
    """(« Tome 3 », 3) d'après le nom du dossier (tome-3-x, tome03-x, livre-2-x) ; None si pas de numéro."""
    match = _VOLUME_LABEL.match(volume_dir_name)
    if match is None:
        return None
    return f"{match['word'].capitalize()} {int(match['num'])}", int(match["num"])


def volume_cfg(cfg: BookaiConfig, project_dir: Path, volume: str) -> tuple[BookaiConfig, Path] | None:
    """Config du tome ``volume`` (dossier) avec son .tex principal, ou None s'il n'en a pas."""
    from bookai import series

    if volume not in cfg.structure.volume_dirs:  # jamais un chemin arbitraire venu de l'URL
        return None
    main = series.volume_main(project_dir, cfg, volume)  # même document que la compilation
    # Seuls les noms explicites font un tome de la bibliothèque, pas l'unique .tex deviné du dossier.
    if not main.is_file() or main.name not in {Path(cfg.latex.main).name, "livre.tex", "main.tex"}:
        return None
    # Le titre global du projet ne doit pas s'imposer aux tomes : titre déclaré du tome, sinon son .tex.
    vcfg = series.volume_cfg(project_dir, cfg, main)
    vcfg.library.cover = None
    return vcfg, project_dir / volume


def in_library(cfg: BookaiConfig) -> bool:
    """Livre de la bibliothèque : tout projet, sauf un recueil de documents qui ne déclare pas de tomes."""
    return cfg.documents is None or (cfg.structure.mode == "multi-volume" and bool(cfg.structure.volumes))


def describe_all(project_dir: Path) -> list[LibraryBook]:
    """Fiches d'un projet : une par tome pour un projet multi-volume, sinon une seule."""
    cfg = load_book_toml(project_dir / "book.toml")
    if not (cfg.structure.mode == "multi-volume" and cfg.structure.volumes):
        return [_book(project_dir, cfg)]
    books: list[LibraryBook] = []
    for position, volume in enumerate(cfg.structure.volume_dirs, start=1):
        found = volume_cfg(cfg, project_dir, volume)
        if found is None:
            continue
        vcfg, vdir = found
        book = _book(project_dir, vcfg, vdir)
        book.collection = cfg.library.collection or cfg.project.name
        entry = cfg.structure.volume(volume)
        if entry is not None and entry.volume is not None:  # rang déclaré
            book.volume_label = f"{cfg.library.volume_word or 'Tome'} {entry.volume}"
            book.volume = entry.volume
        else:  # ancienne déclaration : rang deviné du nom de dossier
            label = volume_label(volume)
            book.volume_label, number = label if label else (f"Tome {position}", position)
            # « livre-N » (grandes parties) avant « tome-N » (détail) ; sinon rang numérique
            book.volume = number + (1000 if label and label[0].startswith("Tome") and _has_livre(cfg) else 0)
        book.volume_dir = volume
        books.append(book)
    return books or [_book(project_dir, cfg)]


def _has_livre(cfg: BookaiConfig) -> bool:
    return any(v.lower().startswith("livre") for v in cfg.structure.volume_dirs)


def set_keywords(project_dir: Path, keywords: list[str]) -> list[str]:
    """Écrit [library].keywords dans book.toml en conservant le reste du fichier (tomlkit)."""
    from bookai.config import LibraryConfig

    cleaned = LibraryConfig(keywords=keywords).keywords
    path = project_dir / "book.toml"
    doc = tomlkit.parse(path.read_text(encoding="utf-8"))
    library = doc.get("library")
    if library is None:
        library = tomlkit.table()
        doc["library"] = library
    library["keywords"] = cleaned
    tmp = path.with_suffix(".toml.tmp")
    tmp.write_text(tomlkit.dumps(doc), encoding="utf-8")
    tmp.replace(path)
    return cleaned


def update_keywords(project_dir: Path, add: list[str], remove: list[str]) -> list[str]:
    """Ajoute et/ou retire des mots-clés (sans tenir compte de la casse) et réécrit [library]."""
    from bookai.config import LibraryConfig

    current = load_book_toml(project_dir / "book.toml").library.keywords
    removed = {kw.casefold() for kw in LibraryConfig(keywords=remove).keywords}
    kept = [kw for kw in current if kw.casefold() not in removed]
    return set_keywords(project_dir, [*kept, *add])
