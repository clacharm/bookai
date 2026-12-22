"""Notes par source et correspondances PDF → sources extraites de SyncTeX."""

from __future__ import annotations

import gzip
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path


def source_path(project: Path, relative: str) -> Path:
    rel = Path(relative)
    if rel.is_absolute() or any(p in {"..", "."} or p.startswith(".") for p in rel.parts):
        raise ValueError("Chemin relatif de source invalide")
    path = (project / relative).resolve()
    path.relative_to(project.resolve())
    if path.suffix != ".tex" or not path.is_file() or (project / relative).is_symlink():
        raise ValueError("Sélectionnez un fichier .tex du projet, sans lien symbolique")
    return path


def note_path(project: Path, relative: str) -> Path:
    source_path(project, relative)
    path = project / "specs" / "notes-sources" / f"{relative}.md"
    path.resolve().relative_to(project.resolve())
    return path


def note_template(relative: str) -> str:
    return f"# Notes de lecture — {relative}\n\nSource LaTeX : `{relative}`\n\n## À traiter\n\n## Traité\n"


def digest(content: str) -> str:
    return hashlib.sha256(content.encode()).hexdigest()


# ---------------------------------------------------------------------------
# Écriture d'une note : jamais par-dessus une version que l'appelant n'a pas lue
# (même note ouverte sur le Mac et sur l'iPad).
# ---------------------------------------------------------------------------

note_lock = threading.RLock()


class NoteConflictError(Exception):
    """La note a changé depuis sa lecture ; porte la version présente sur le disque."""

    def __init__(self, content: str, version: str) -> None:
        super().__init__("La note a été modifiée ailleurs depuis son ouverture")
        self.content = content
        self.version = version

    def detail(self) -> dict[str, str]:
        return {"message": str(self), "content": self.content, "version": self.version}


def read_note(path: Path) -> tuple[str, str]:
    """Contenu et version d'une note ; version vide si le fichier n'existe pas."""
    try:
        content = path.read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        return "", ""
    return content, digest(content)


def save_note(path: Path, content: str, base_version: str | None = None) -> str:
    """Écrit la note de façon atomique et renvoie sa version.

    ``base_version`` : version lue avant modification ("" : fichier absent). Si le
    disque en contient une autre, lève ``NoteConflictError`` sans rien écrire, sauf si
    le contenu y est déjà (renvoi après une réponse perdue). ``None`` : sans contrôle."""
    with note_lock:
        current, version = read_note(path)
        if base_version is not None and version != base_version and not (version and current == content):
            raise NoteConflictError(current, version)
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(dir=path.parent, prefix=".bookai-")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                stream.write(content)
            Path(name).chmod(path.stat().st_mode & 0o777 if path.is_file() else 0o644)
            Path(name).replace(path)
        finally:
            Path(name).unlink(missing_ok=True)
        return read_note(path)[1]


def page_sources(project: Path, pdf: Path) -> dict[int, list[str]]:
    """Index des sources présentes sur chaque page physique (plusieurs possibles).

    Aucun rapprochement par nom ou numéro de chapitre : en l'absence de SyncTeX
    à jour, le lecteur demandera une sélection explicite.
    """
    return scan_synctex(project, pdf)[0]


def scan_synctex(project: Path, pdf: Path) -> tuple[dict[int, list[str]], dict[int, dict[str, int]]]:
    """Sources de chaque page physique, et première ligne de chacune sur la page.

    La ligne est la plus petite ligne citée par SyncTeX pour ce fichier sur cette
    page : l'éditeur du lecteur s'y place quand on tourne les pages.
    """
    candidates = [pdf.with_suffix(".synctex.gz"), pdf.with_suffix(".synctex")]
    sync = next((p for p in candidates if p.is_file()), None)
    if sync is None or sync.stat().st_mtime < pdf.stat().st_mtime - 2:
        return {}, {}
    opener = gzip.open if sync.suffix == ".gz" else open
    inputs: dict[str, str] = {}
    pages: dict[int, list[str]] = {}
    lines: dict[int, dict[str, int]] = {}
    page = 0
    with opener(sync, "rt", encoding="utf-8", errors="replace") as stream:
        for line in stream:
            match = re.match(r"Input:(\d+):(.+)", line)
            if match:
                tag, raw = match.groups()
                raw_path = Path(raw)
                for base in (pdf.parent, pdf.parent.parent, project):
                    candidate = (base / raw_path).resolve()
                    try:
                        rel = candidate.relative_to(project.resolve()).as_posix()
                        source_path(project, rel)
                    except ValueError:
                        continue
                    if not candidate.name.startswith("__"):
                        inputs[tag] = rel
                    break
            elif line.startswith("{"):
                page = int(line[1:].strip())
                pages.setdefault(page, [])
            elif page and (match := re.match(r"[\[\(vhkxg$rt!](\d+),(\d+)", line)):
                source = inputs.get(match[1])
                if not source:
                    continue
                if source not in pages[page]:
                    pages[page].append(source)
                number = int(match[2])
                first = lines.setdefault(page, {})
                if number > 0 and (source not in first or number < first[source]):
                    first[source] = number
    return pages, lines


# ---------------------------------------------------------------------------
# Consignes d'une note : section « ## À traiter » → « ## Traité »
# ---------------------------------------------------------------------------

_TODO_RE = re.compile(r"^##\s+À traiter\s*$", re.M)
_DONE_RE = re.compile(r"^##\s+Traité\s*$", re.M)
_HEADING_RE = re.compile(r"^##\s", re.M)
_LIST_RE = re.compile(r"^(?:[-*+]|\d+[.)])\s")


def _todo_span(note: str) -> tuple[int, int] | None:
    """Début et fin du corps de la section « À traiter », ou None."""
    m = _TODO_RE.search(note)
    if not m:
        return None
    start = m.end() + 1 if m.end() < len(note) and note[m.end()] == "\n" else m.end()
    nxt = _HEADING_RE.search(note, start)
    return start, nxt.start() if nxt else len(note)


def todo_items(note: str) -> list[str]:
    """Consignes de la section « À traiter », dans l'ordre.

    Un paragraphe (séparé par des lignes vides) est une consigne. Un paragraphe
    dont toutes les lignes en marge commencent par une puce (``- [ ] …``) donne
    une consigne par puce (les lignes indentées suivent leur puce)."""
    span = _todo_span(note)
    if span is None:
        return []
    items: list[str] = []
    for block in re.split(r"\n\s*\n", note[span[0] : span[1]]):
        lines = [line.rstrip() for line in block.strip("\n").splitlines() if line.strip()]
        if not lines:
            continue
        top = [line for line in lines if not line[:1].isspace()]
        if all(_LIST_RE.match(line) for line in top):
            current: list[str] = []
            for line in lines:
                if not line[:1].isspace() and current:
                    items.append("\n".join(current))
                    current = []
                current.append(line)
            items.append("\n".join(current))
        else:
            items.append("\n".join(lines))
    return items


def mark_done(note: str, items: list[str], stamp: str) -> str:
    """Déplace les consignes données de « À traiter » vers le haut de « Traité ».

    Une consigne introuvable telle quelle (modifiée depuis la demande) reste en
    place. ``- [ ]`` devient ``- [x]``. La ligne ``stamp`` suit les consignes
    déplacées. La section « Traité » est créée si besoin."""
    span = _todo_span(note)
    if span is None:
        return note
    body = note[span[0] : span[1]]
    moved: list[str] = []
    for item in items:
        if item and item in body:
            body = body.replace(item, "", 1)
            moved.append(re.sub(r"^([-*+]\s)\[ \]", r"\1[x]", item))
    if not moved:
        return note
    body = re.sub(r"\n{3,}", "\n\n", body).strip("\n")
    body = body + "\n\n" if body else "\n"
    result = note[: span[0]] + body + note[span[1] :]
    block = "\n\n".join(moved) + "\n\n" + stamp + "\n"
    done = _DONE_RE.search(result)
    if done is None:
        return result.rstrip("\n") + "\n\n## Traité\n\n" + block
    insert = done.end() + 1 if done.end() < len(result) and result[done.end()] == "\n" else done.end()
    rest = result[insert:].lstrip("\n")
    return result[:insert] + "\n" + block + ("\n" + rest if rest else "")


# ---------------------------------------------------------------------------
# Synchronisation PDF ⇄ source (outil synctex de TeX Live)
# Coordonnées en points (bp), depuis le coin haut gauche de la page.
# ---------------------------------------------------------------------------


def _synctex_run(args: list[str], cwd: Path) -> str:
    """Sortie de ``synctex <args>`` (vide si l'outil manque ou échoue)."""
    exe = shutil.which("synctex")
    if exe is None:
        return ""
    try:
        proc = subprocess.run([exe, *args], cwd=cwd, capture_output=True, text=True, timeout=10, check=False)
    except (OSError, subprocess.SubprocessError):
        return ""
    return proc.stdout


def _first_record(output: str) -> dict[str, str]:
    record: dict[str, str] = {}
    for line in output.splitlines():
        key, sep, value = line.partition(":")
        if not sep:
            continue
        if key in record and key in {"Page", "Output", "Input"}:
            break  # second résultat : on garde le premier
        record.setdefault(key, value)
    return record


def parse_synctex_view(output: str) -> dict[str, float | int] | None:
    """Boîte du premier résultat de ``synctex view`` : page, coin haut gauche (x, y), largeur, hauteur."""
    r = _first_record(output)
    try:
        page, h, v, w, ht = int(r["Page"]), float(r["h"]), float(r["v"]), float(r["W"]), float(r["H"])
    except (KeyError, ValueError):
        return None
    return {"page": page, "x": h, "y": v - ht, "w": w, "h": ht}


def parse_synctex_edit(project: Path, output: str) -> dict[str, str | int] | None:
    """Fichier (relatif au projet, .tex du projet seulement) et ligne du résultat de ``synctex edit``."""
    r = _first_record(output)
    try:
        line = int(r["Line"])
        rel = Path(r["Input"]).resolve().relative_to(project.resolve()).as_posix()
        source_path(project, rel)
    except (KeyError, ValueError):
        return None
    return {"path": rel, "line": max(1, line)}


def synctex_view(project: Path, pdf: Path, relative: str, line: int) -> dict[str, float | int] | None:
    src = source_path(project, relative)
    out = _synctex_run(["view", "-i", f"{max(1, line)}:1:{src}", "-o", str(pdf.resolve())], pdf.parent)
    return parse_synctex_view(out)


def synctex_edit(project: Path, pdf: Path, page: int, x: float, y: float) -> dict[str, str | int] | None:
    out = _synctex_run(["edit", "-o", f"{page}:{x:g}:{y:g}:{pdf.resolve()}"], pdf.parent)
    return parse_synctex_edit(project, out)
