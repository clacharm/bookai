"""Recherche plein texte dans les fichiers d'un projet (I4, v0.16).

Parcours récursif des fichiers texte du livre (``.tex`` par défaut ; ``.md``,
``.bib``, ``.sty``, ``.cls``, ``.toml`` sur demande), ignorant les dossiers
cachés et ``build/``. Expression régulière Python ou texte littéral, sensible
ou non à la casse, mot entier. Résultats groupés par fichier, chaque
occurrence avec sa ligne (1-based), sa colonne et le texte de la ligne, pour
un lien direct vers l'éditeur ou la vue Correction (``?line=``).
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path

#: Extensions proposées (clé = valeur du paramètre ``ext``).
SEARCHABLE_EXTENSIONS: dict[str, str] = {
    "tex": ".tex",
    "md": ".md",
    "bib": ".bib",
    "sty": ".sty",
    "cls": ".cls",
    "toml": ".toml",
    "txt": ".txt",
}

DEFAULT_EXTENSIONS = ("tex",)
MAX_HITS = 2000
MAX_FILE_BYTES = 4_000_000
MAX_LINE_CHARS = 400


class SearchError(ValueError):
    """Requête invalide (regex malformée, vide)."""


@dataclass(frozen=True)
class SearchHit:
    line: int
    col: int
    end_col: int
    text: str


@dataclass
class FileHits:
    path: str
    hits: list[SearchHit] = field(default_factory=list)


@dataclass
class SearchResult:
    query: str
    files: list[FileHits]
    n_hits: int
    n_files: int
    n_scanned: int
    truncated: bool
    duration_ms: int


def compile_query(query: str, *, regex: bool = False, case: bool = False, word: bool = False) -> re.Pattern[str]:
    if not query.strip():
        raise SearchError("Requête vide")
    q = query if regex else re.escape(query)
    if word:
        q = rf"(?<![\w\\]){q}(?![\w])"
    flags = 0 if case else re.IGNORECASE
    try:
        return re.compile(q, flags)
    except re.error as exc:
        raise SearchError(f"Expression régulière invalide : {exc}") from exc


def iter_files(project_dir: Path, exts: tuple[str, ...], subdir: str = "") -> list[Path]:
    """Fichiers candidats, triés, hors dossiers cachés et ``build/``."""
    suffixes = {SEARCHABLE_EXTENSIONS[e] for e in exts if e in SEARCHABLE_EXTENSIONS}
    if not suffixes:
        return []
    base = (project_dir / subdir) if subdir else project_dir
    if not base.is_dir():
        return []
    out: list[Path] = []
    for f in sorted(base.rglob("*")):
        if not f.is_file() or f.suffix.lower() not in suffixes:
            continue
        parts = f.relative_to(project_dir).parts
        if any(p.startswith(".") for p in parts) or "build" in parts:
            continue
        out.append(f)
    return out


def _clip(line: str, start: int, end: int) -> tuple[str, int, int]:
    """Tronque une ligne très longue autour de l'occurrence (colonnes recalculées)."""
    if len(line) <= MAX_LINE_CHARS:
        return line, start, end
    half = MAX_LINE_CHARS // 2
    lo = max(0, start - half)
    hi = min(len(line), lo + MAX_LINE_CHARS)
    prefix = "…" if lo > 0 else ""
    suffix = "…" if hi < len(line) else ""
    clipped = prefix + line[lo:hi] + suffix
    shift = len(prefix) - lo
    return clipped, start + shift, min(end + shift, len(clipped))


def search_project(
    project_dir: Path,
    query: str,
    *,
    regex: bool = False,
    case: bool = False,
    word: bool = False,
    exts: tuple[str, ...] = DEFAULT_EXTENSIONS,
    subdir: str = "",
    max_hits: int = MAX_HITS,
) -> SearchResult:
    t0 = time.monotonic()
    pattern = compile_query(query, regex=regex, case=case, word=word)
    files: list[FileHits] = []
    n_hits = 0
    n_scanned = 0
    truncated = False
    for f in iter_files(project_dir, exts, subdir):
        try:
            if f.stat().st_size > MAX_FILE_BYTES:
                continue
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        n_scanned += 1
        fh = FileHits(path=str(f.relative_to(project_dir)))
        for i, line in enumerate(text.splitlines(), start=1):
            for m in pattern.finditer(line):
                if m.end() == m.start():
                    continue  # regex vide (ex. `a*`) : on ignore les correspondances vides
                clipped, s, e = _clip(line, m.start(), m.end())
                fh.hits.append(SearchHit(line=i, col=s, end_col=e, text=clipped))
                n_hits += 1
                if n_hits >= max_hits:
                    truncated = True
                    break
            if truncated:
                break
        if fh.hits:
            files.append(fh)
        if truncated:
            break
    return SearchResult(
        query=query,
        files=files,
        n_hits=n_hits,
        n_files=len(files),
        n_scanned=n_scanned,
        truncated=truncated,
        duration_ms=int((time.monotonic() - t0) * 1000),
    )
