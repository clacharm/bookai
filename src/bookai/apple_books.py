"""Bibliothèque de l'app Livres (macOS) : quels livres y sont, depuis quand, en combien de copies.

Livres n'a pas d'API : on lit, en lecture seule et sur une copie, sa base Core Data
(``BKLibrary-*.sqlite`` dans son conteneur). Livres ne remplace jamais un livre : renvoyer un
fichier crée une copie de plus (« Titre 1.pdf »). L'état d'un livre de bookai est donc
déduit de ses copies : absent, à jour, ou périmé (PDF recompilé après le dernier envoi).
"""

from __future__ import annotations

import re
import shutil
import sqlite3
import tempfile
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

LIBRARY_DIR = "Library/Containers/com.apple.iBooksX/Data/Documents/BKLibrary"
APPLE_EPOCH = 978_307_200  # Core Data : secondes depuis le 1er janvier 2001 (UTC)
SLACK = 60.0  # secondes : copie vers Livres puis import

_COPY_SUFFIX = re.compile(r" \d+$")  # « Émergence 1.epub » : deuxième copie du même livre


@dataclass(frozen=True)
class BooksCopy:
    title: str
    path: Path
    added: float  # date d'import dans Livres (epoch)
    size: int


@dataclass
class BooksState:
    state: str  # absent | a_jour | perime
    copies: list[str] = field(default_factory=list)  # noms de fichier dans Livres, du plus ancien au plus récent
    sent: float | None = None  # dernier envoi (epoch)


def normalize(text: str) -> str:
    """Clé de correspondance : Livres retire apostrophes et virgules des noms de fichier."""
    folded = unicodedata.normalize("NFKC", text).casefold()
    return "".join(ch for ch in folded if ch.isalnum())


def find_library_db(home: Path | None = None) -> Path | None:
    folder = (home or Path.home()) / LIBRARY_DIR
    try:
        return next(iter(sorted(folder.glob("BKLibrary-*.sqlite"))), None)
    except OSError:
        return None


def read_library(db: Path | None = None) -> list[BooksCopy]:
    """Copies présentes dans Livres ; liste vide si la base est absente ou illisible."""
    db = db or find_library_db()
    if db is None or not db.is_file():
        return []
    with tempfile.TemporaryDirectory(prefix="bookai-livres-") as tmp:
        # Copie (avec le journal WAL) : ne jamais verrouiller ni modifier la base de Livres.
        local = Path(tmp) / db.name
        try:
            for suffix in ("", "-wal", "-shm"):
                source = db.with_name(db.name + suffix)
                if source.is_file():
                    shutil.copyfile(source, local.with_name(local.name + suffix))
            con = sqlite3.connect(local)
            try:
                rows = con.execute(
                    "select ZTITLE, ZPATH, ZCREATIONDATE, ZFILESIZE from ZBKLIBRARYASSET"
                    " where ZPATH is not null order by ZCREATIONDATE"
                ).fetchall()
            finally:
                con.close()
        except (OSError, sqlite3.Error):
            return []
    return [
        BooksCopy(title=title or "", path=Path(path), added=float(created or 0) + APPLE_EPOCH, size=int(size or 0))
        for title, path, created, size in rows
    ]


def index(copies: list[BooksCopy]) -> dict[str, list[BooksCopy]]:
    """Copies groupées par titre normalisé (titre de Livres, ou nom de fichier sans « 1 », « 2 »)."""
    found: dict[str, list[BooksCopy]] = defaultdict(list)
    for copy in copies:
        keys = {normalize(copy.title), normalize(_COPY_SUFFIX.sub("", copy.path.stem))} - {""}
        for key in keys:
            found[key].append(copy)
    return dict(found)


def copies_of(found: dict[str, list[BooksCopy]], *titles: str) -> list[BooksCopy]:
    """Copies d'un livre, cherchées sous plusieurs titres (titre du livre, nom du fichier envoyé)."""
    seen: dict[Path, BooksCopy] = {}
    for title in titles:
        for copy in found.get(normalize(title), []):
            seen[copy.path] = copy
    return sorted(seen.values(), key=lambda c: c.added)


def state(pdf: Path | None, copies: list[BooksCopy]) -> BooksState:
    """Absent, à jour, ou périmé si le PDF a été recompilé après le dernier envoi."""
    if not copies:
        return BooksState(state="absent")
    sent = max(c.added for c in copies)
    names = [c.path.name for c in sorted(copies, key=lambda c: c.added)]
    try:
        outdated = pdf is not None and pdf.stat().st_mtime > sent + SLACK
    except OSError:
        outdated = False
    return BooksState(state="perime" if outdated else "a_jour", copies=names, sent=sent)
