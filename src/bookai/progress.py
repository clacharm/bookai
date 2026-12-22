"""Avancement de la rédaction : l'état de chaque chapitre, dans ``specs/avancement.json``.

Un fichier par livre, ou par tome d'un projet multi-volume ::

    {
      "version": 1,
      "chapitres": [
        {"numero": 1, "titre": "Une question de 1936", "statut": "relu"},
        {"numero": 2, "titre": "La machine", "statut": "squelette"}
      ]
    }

Statuts : ``vide`` (prévu, rien d'écrit), ``squelette`` (titres sans texte), ``ecrit``, ``relu``.

Le fichier fait foi. Un livre qui n'en a pas reçoit un état estimé : les chapitres du
document principal (rédigés ou squelettes selon leur nombre de mots), complétés par les
marques ``[ ]``, ``[x]``, ``[R]`` de ``specs/suivi-redaction.md``.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Iterator
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from bookai.config import BookaiConfig
from bookai.errors import BookaiError
from bookai.titles import clean_latex

logger = logging.getLogger(__name__)

Status = Literal["vide", "squelette", "ecrit", "relu"]
STATUSES: tuple[Status, ...] = ("vide", "squelette", "ecrit", "relu")

PROGRESS_FILE = Path("specs") / "avancement.json"
TRACKING_FILE = Path("specs") / "suivi-redaction.md"

# En dessous, un chapitre n'est qu'un squelette (titres, objectif, consignes).
WRITTEN_WORDS = 120


class ProgressError(BookaiError):
    """Fichier d'avancement illisible."""


class Chapter(BaseModel):
    numero: int = Field(ge=0)
    titre: str = ""
    statut: Status = "vide"


class ProgressFile(BaseModel):
    version: Literal[1] = 1
    chapitres: list[Chapter] = Field(default_factory=list)


@dataclass(frozen=True)
class TomeProgress:
    """Chapitres d'un livre ou d'un tome (``tome`` : son dossier, vide pour un livre seul)."""

    tome: str
    chapters: list[Chapter]
    declared: bool  # lu dans avancement.json (sinon : estimé)


# --- Fichier d'avancement -------------------------------------------------------------------


def load(directory: Path) -> ProgressFile | None:
    """Avancement déclaré d'un livre ou d'un tome ; None s'il n'a pas de fichier."""
    path = directory / PROGRESS_FILE
    if not path.is_file():
        return None
    try:
        return ProgressFile.model_validate_json(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, ValidationError) as exc:
        raise ProgressError(f"{path} illisible : {exc}") from exc


def save(directory: Path, chapters: list[Chapter]) -> Path:
    """Écrit le fichier, un chapitre par ligne (diffs lisibles)."""
    path = directory / PROGRESS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = ",\n".join(f"    {json.dumps(c.model_dump(), ensure_ascii=False)}" for c in chapters)
    body = f"[\n{rows}\n  ]" if rows else "[]"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(f'{{\n  "version": 1,\n  "chapitres": {body}\n}}\n', encoding="utf-8")
    tmp.replace(path)
    return path


# --- Estimation depuis les .tex --------------------------------------------------------------

_TOKEN = re.compile(
    r"\\(?:(?P<input>input|include|subfile)|(?P<chapter>chapter)|(?P<end>appendix|backmatter))(?![A-Za-z*])"
)
_BRACED = re.compile(r"\s*\{([^{}]*)\}")
_OPTION = re.compile(r"\s*\[[^\]]*\]")
_COMMENT = re.compile(r"(?<!\\)%.*")
_COMMAND = re.compile(r"\\[A-Za-z]+\*?")
_WORD = re.compile(r"[^\W\d_]{2,}")
_FILE_NUMBER = re.compile(r"^(?:chapitre|chapter|chap|ch)[-_]?0*(\d+)", re.I)

_Token = tuple[Literal["words", "input", "chapter", "end"], int, str]


def _title(text: str, start: int) -> str:
    """Titre de ``\\chapter[court]{titre}`` : accolades équilibrées."""
    if m := _OPTION.match(text, start):
        start = m.end()
    opening = text.find("{", start)
    if opening < 0 or text[start:opening].strip():
        return ""
    depth = 0
    for i in range(opening, len(text)):
        depth += {"{": 1, "}": -1}.get(text[i], 0)
        if depth == 0:
            return clean_latex(text[opening + 1 : i])
    return ""


@lru_cache(maxsize=8192)
def _tokens(path: Path, mtime_ns: int, size: int) -> tuple[_Token, ...]:
    """Contenu utile d'un .tex ; en cache tant que le fichier ne change pas."""
    text = _COMMENT.sub("", path.read_text(encoding="utf-8", errors="replace"))
    out: list[_Token] = []
    pos = 0

    def words(end: int) -> None:
        if n := len(_WORD.findall(_COMMAND.sub(" ", text[pos:end]))):
            out.append(("words", n, ""))

    for m in _TOKEN.finditer(text):
        words(m.start())
        pos = m.end()
        if m.group("input"):
            if target := _BRACED.match(text, m.end()):
                out.append(("input", 0, target.group(1).strip()))
                pos = target.end()
        elif m.group("chapter"):
            out.append(("chapter", 0, _title(text, m.end())))
        else:
            out.append(("end", 0, ""))
    words(len(text))
    return tuple(out)


def _walk(path: Path, base: Path, depth: int = 0) -> Iterator[tuple[Path, _Token]]:
    """Contenu de ``path``, fichiers inclus à leur place."""
    try:
        stat = path.stat()
        tokens = _tokens(path, stat.st_mtime_ns, stat.st_size)
    except OSError:
        return
    for token in tokens:
        if token[0] != "input":
            yield path, token
        elif depth < 4:
            name = token[2] if token[2].endswith(".tex") else f"{token[2]}.tex"
            target = next((p for p in (base / name, path.parent / name) if p.is_file()), None)
            if target is not None:
                yield from _walk(target, base, depth + 1)


def _document(main: Path) -> list[tuple[Path, _Token]]:
    """Contenu du document principal ; à défaut de chapitre (inclusion par macro, PDF assemblés),
    celui des fichiers ``chapitres/chapitre-NN.tex``."""
    content = []
    for item in _walk(main, main.parent):
        if item[1][0] == "end":  # annexes, conclusion : hors du décompte
            break
        content.append(item)
    if any(token[0] == "chapter" for _, token in content):
        return content
    files = [p for p in sorted((main.parent / "chapitres").glob("*.tex")) if _FILE_NUMBER.match(p.stem)]
    return [item for f in files for item in _walk(f, main.parent)]


def chapters_in_tex(main: Path) -> list[Chapter]:
    """Chapitres numérotés du document (sans annexes) : squelettes ou rédigés selon leur longueur."""
    found: list[tuple[int, str, int]] = []
    for path, (kind, count, value) in _document(main):
        if kind == "chapter":
            # Le nom du fichier garde la numérotation d'une série continue (tome 3 : chapitre-40).
            named = _FILE_NUMBER.match(path.stem)
            previous = found[-1][0] if found else 0
            number = int(named.group(1)) if named and int(named.group(1)) > previous else previous + 1
            found.append((number, value, 0))
        elif kind == "words" and found:
            number, title, words = found[-1]
            found[-1] = (number, title, words + count)
    return [
        Chapter(numero=n, titre=title, statut="ecrit" if words >= WRITTEN_WORDS else "squelette")
        for n, title, words in found
    ]


# --- Reprise de suivi-redaction.md -----------------------------------------------------------

_MARK = re.compile(r"`?\[([ ~xXRB])\]`?")
_MARKS: dict[str, Status] = {" ": "vide", "B": "vide", "~": "squelette", "x": "ecrit", "X": "ecrit", "R": "relu"}
_ITEM = re.compile(r"^\s*(?:#{2,}|[-*])\s+(.*)$")
_ITEM_CHAPTER = re.compile(r"^(?:(?:chapitre|chap\.?|ch\.?)\s*(\d+)\b|(\d+)\s*[·—])\s*(.*)$", re.I)
_CELL_CHAPTER = re.compile(r"^(?:chapitre|chap\.?|ch\.?)?[\s-]*(\d+)\b(?!\s*(?:à|,|/|-\s*\d))\s*(.*)$", re.I)
_STATE_COLUMN = re.compile(r"^(?:statut|état|etat)$", re.I)
_CHAPTER_COLUMN = re.compile(r"^(?:chapitre|nouveau chapitre|ch\.?|chap\.?|#|n°|élément|fichier)$", re.I)
_TITLE_COLUMN = re.compile(r"^titre", re.I)


def _plain_title(text: str) -> str:
    return text.strip().strip("*`").strip(" .:·—–-*").strip()


def chapters_in_tracking(text: str) -> list[Chapter]:
    """Chapitres marqués ``[x]`` dans un suivi : titres, listes ou tableaux. Le premier cité l'emporte.

    Liste vide si le suivi numérote plusieurs tomes à partir de 1 : à quel tome serait le chapitre 1 ?
    """
    found: dict[int, Chapter] = {}
    header: list[str] | None = None
    for line in text.splitlines():
        if line.lstrip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if header is None:
                header = cells
                continue
            state_col = next((i for i, c in enumerate(header) if _STATE_COLUMN.match(c)), None)
            chapter_col = next((i for i, c in enumerate(header) if _CHAPTER_COLUMN.match(c)), None)
            if state_col is None or chapter_col is None or len(cells) <= max(state_col, chapter_col):
                continue
            mark = _MARK.search(cells[state_col])
            chapter = _CELL_CHAPTER.match(cells[chapter_col].strip("*` "))
            if not mark or not chapter:
                continue
            title_col = next((i for i, c in enumerate(header) if _TITLE_COLUMN.match(c)), None)
            title = cells[title_col] if title_col is not None and title_col < len(cells) else chapter.group(2)
            number = int(chapter.group(1))
        else:
            header = None
            item = _ITEM.match(line)
            mark = _MARK.search(item.group(1)) if item else None
            if item is None or mark is None or "<TITRE" in line:
                continue
            # « 3 · Titre `[x]` — notes » ou « `[x]` Chapitre 3 — Titre : `fichier` »
            before, after = item.group(1)[: mark.start()], item.group(1)[mark.end() :]
            listed = _ITEM_CHAPTER.match((before.strip() or after.split("`")[0]).strip("* "))
            if listed is None:
                continue
            number, title = int(listed.group(1) or listed.group(2)), listed.group(3)
        found.setdefault(number, Chapter(numero=number, titre=_plain_title(title), statut=_MARKS[mark.group(1)]))
    return [found[n] for n in sorted(found)]


# --- Avancement d'un projet ------------------------------------------------------------------


def estimate(directory: Path, main: Path) -> list[Chapter]:
    """Chapitres d'un livre ou d'un tome sans fichier d'avancement."""
    chapters = {c.numero: c for c in chapters_in_tex(main)}
    try:
        tracked = chapters_in_tracking((directory / TRACKING_FILE).read_text(encoding="utf-8", errors="replace"))
    except OSError:
        tracked = []
    for t in tracked:
        existing = chapters.get(t.numero)
        if existing is None:
            chapters[t.numero] = t
        elif STATUSES.index(t.statut) > STATUSES.index(existing.statut):
            existing.statut = t.statut  # le .tex prouve le reste : un « à écrire » oublié ne rabaisse rien
    return [chapters[n] for n in sorted(chapters)]


def tome_dirs(project_dir: Path, cfg: BookaiConfig) -> list[tuple[str, Path, Path]]:
    """(nom, dossier, document principal) de chaque tome, ou du livre s'il n'en a pas."""
    from bookai.series import volume_main

    if not cfg.structure.volume_dirs:
        return [("", project_dir, project_dir / cfg.latex.main)]
    return [(v, project_dir / v, volume_main(project_dir, cfg, v)) for v in cfg.structure.volume_dirs]


def project_progress(project_dir: Path, cfg: BookaiConfig) -> list[TomeProgress]:
    """Avancement de chaque tome (un seul élément pour un livre)."""
    out: list[TomeProgress] = []
    for name, directory, main in tome_dirs(project_dir, cfg):
        try:
            declared = load(directory)
        except ProgressError as exc:
            logger.warning("%s", exc)
            declared = None
        chapters = declared.chapitres if declared else estimate(directory, main)
        out.append(TomeProgress(tome=name, chapters=chapters, declared=declared is not None))
    return out


def shares(tomes: list[TomeProgress]) -> dict[Status, float]:
    """Part de chaque statut (somme 1), vide si aucun chapitre n'est connu.

    Chaque tome pèse autant : une collection dont un tome sur dix est écrit en est à 10 %,
    même si les neuf autres n'ont pas encore leur liste de chapitres.
    """
    if not any(t.chapters for t in tomes):
        return {}
    out: dict[Status, float] = dict.fromkeys(STATUSES, 0.0)
    for t in tomes:
        if not t.chapters:
            out["vide"] += 1 / len(tomes)
        for c in t.chapters:
            out[c.statut] += 1 / len(t.chapters) / len(tomes)
    return out
