"""Lecture de la bibliothèque de l'app Livres (macOS) : copies présentes, état de chaque livre."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

import pytest

from bookai import apple_books

pytestmark = pytest.mark.unit

APPLE_EPOCH = 978_307_200
DOCS = "/Users/x/Library/Mobile Documents/iCloud~com~apple~iBooks/Documents"


def _db(path: Path, rows: list[tuple[str, str | None, float, int]]) -> Path:
    """Base au format de Livres : ZBKLIBRARYASSET(ZTITLE, ZPATH, ZCREATIONDATE en secondes depuis 2001)."""
    con = sqlite3.connect(path)
    con.execute(
        "create table ZBKLIBRARYASSET (Z_PK integer primary key, ZTITLE text, ZPATH text,"
        " ZCREATIONDATE real, ZFILESIZE integer)"
    )
    con.executemany(
        "insert into ZBKLIBRARYASSET (ZTITLE, ZPATH, ZCREATIONDATE, ZFILESIZE) values (?, ?, ?, ?)",
        [(t, p, ts - APPLE_EPOCH, s) for t, p, ts, s in rows],
    )
    con.commit()
    con.close()
    return path


def test_normalize_ignores_punctuation_and_case() -> None:
    assert apple_books.normalize("Vers l’AGI et au-delà") == apple_books.normalize("Vers lAGI et au delà")
    assert apple_books.normalize("Comprendre les LLM : Tokenisation, Embeddings") == apple_books.normalize(
        "comprendre les llm tokenisation embeddings"
    )


def test_read_library_and_index_by_title_and_file_name(tmp_path: Path) -> None:
    db = _db(
        tmp_path / "BKLibrary-1.sqlite",
        [
            ("Vers l'AGI et au-delà", f"{DOCS}/Vers lAGI et au-delà.pdf", 2_000_000_000, 10),
            ("Émergence", f"{DOCS}/Émergence.epub", 1_900_000_000, 20),
            ("Émergence", f"{DOCS}/Émergence 1.epub", 1_950_000_000, 21),
            ("Sans fichier", None, 1_900_000_000, 0),
        ],
    )
    library = apple_books.read_library(db)
    assert len(library) == 3
    index = apple_books.index(library)
    assert [c.path.name for c in index[apple_books.normalize("Émergence")]] == ["Émergence.epub", "Émergence 1.epub"]
    assert index[apple_books.normalize("Vers l’AGI et au-delà")][0].added == 2_000_000_000


def test_read_library_missing_or_broken_db_is_empty(tmp_path: Path) -> None:
    assert apple_books.read_library(tmp_path / "absent.sqlite") == []
    broken = tmp_path / "broken.sqlite"
    broken.write_bytes(b"pas une base")
    assert apple_books.read_library(broken) == []


def test_find_library_db(tmp_path: Path) -> None:
    folder = tmp_path / "Library/Containers/com.apple.iBooksX/Data/Documents/BKLibrary"
    folder.mkdir(parents=True)
    assert apple_books.find_library_db(tmp_path) is None
    (folder / "BKLibrary-1-091020131601.sqlite").write_bytes(b"")
    assert apple_books.find_library_db(tmp_path) == folder / "BKLibrary-1-091020131601.sqlite"


def _copy(name: str, added: float) -> apple_books.BooksCopy:
    return apple_books.BooksCopy(title=name, path=Path(DOCS) / name, added=added, size=1)


def test_state_absent_up_to_date_outdated_and_duplicates(tmp_path: Path) -> None:
    pdf = tmp_path / "livre.pdf"
    pdf.write_bytes(b"%PDF")
    os.utime(pdf, (1_000, 1_000))
    assert apple_books.state(pdf, []).state == "absent"
    up = apple_books.state(pdf, [_copy("Livre.pdf", 2_000)])
    assert (up.state, up.copies, up.sent) == ("a_jour", ["Livre.pdf"], 2_000)
    os.utime(pdf, (5_000, 5_000))  # recompilé après l'envoi
    assert apple_books.state(pdf, [_copy("Livre.pdf", 2_000)]).state == "perime"
    both = apple_books.state(pdf, [_copy("Livre.pdf", 2_000), _copy("Livre 1.pdf", 6_000)])
    assert (both.state, both.copies, both.sent) == ("a_jour", ["Livre.pdf", "Livre 1.pdf"], 6_000)
    assert apple_books.state(None, [_copy("Livre.pdf", 2_000)]).state == "a_jour"  # plus de PDF : rien à comparer
