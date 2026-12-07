"""Titre réel d'un livre : lu dans le .tex principal, sinon le nom du projet.

Le nom du projet (``[project].name`` du book.toml) est souvent un identifiant
(``capteur_iot``, ``INFO_GENERALE``) ; le titre qui s'imprime sur la couverture se trouve dans
``\\LivreMakeTitle{titre}{sous-titre}{...}{...}``, ``\\title{...}`` ou ``\\coursnom{...}``.
"""

from __future__ import annotations

import re
from pathlib import Path

from bookai.config import BookaiConfig

_ACCENTS = {
    "'": {"a": "á", "e": "é", "i": "í", "o": "ó", "u": "ú", "E": "É"},
    "`": {"a": "à", "e": "è", "u": "ù", "E": "È", "A": "À"},
    "^": {"a": "â", "e": "ê", "i": "î", "o": "ô", "u": "û"},
    '"': {"e": "ë", "i": "ï", "o": "ö", "u": "ü"},
}
_MATH_SYMBOLS = {
    "leftrightarrow": "↔",
    "Leftrightarrow": "⇔",
    "rightarrow": "→",
    "to": "→",
    "leftarrow": "←",
    "Rightarrow": "⇒",
    "times": "×",
    "leq": "≤",
    "geq": "≥",
    "neq": "≠",
    "approx": "≈",
    "infty": "∞",
    "pm": "±",
}
_MATH_SYMBOL = re.compile(r"\\(" + "|".join(sorted(_MATH_SYMBOLS, key=len, reverse=True)) + r")(?![A-Za-z])\s*")
_WIDE_ENV = re.compile(r"\\(?:Huge|huge|LARGE|Large|large|small|normalsize|bfseries|itshape|scshape|selectfont)\b\s*")


def _strip_comments(text: str) -> str:
    return re.sub(r"(?<!\\)%.*", "", text)


def _group_at(text: str, start: int) -> tuple[str, int] | None:
    """Contenu du groupe ``{...}`` équilibré qui commence à ``start`` (après blancs), et sa fin."""
    i = start
    while i < len(text) and text[i] in " \t\r\n":
        i += 1
    if i >= len(text) or text[i] != "{":
        return None
    depth = 0
    for j in range(i, len(text)):
        if text[j] == "\\":
            continue
        if text[j] == "{" and text[j - 1] != "\\":
            depth += 1
        elif text[j] == "}" and text[j - 1] != "\\":
            depth -= 1
            if depth == 0:
                return text[i + 1 : j], j + 1
    return None


def _groups_after(text: str, command: str, count: int) -> list[str] | None:
    match = re.search(re.escape(command) + r"(?![A-Za-z])", text)
    if match is None:
        return None
    out: list[str] = []
    pos = match.end()
    for _ in range(count):
        got = _group_at(text, pos)
        if got is None:
            break
        out.append(got[0])
        pos = got[1]
    return out or None


def clean_latex(raw: str) -> str:
    """Texte lisible à partir d'un argument LaTeX de titre."""
    s = raw.replace("\\\\", " ").replace("\\newline", " ").replace("~", " ").replace("\\,", " ")
    s = re.sub(r"\\\[[^\]]*\]|\[\s*[\d.]+\s*(?:em|pt|ex)\s*\]", " ", s)
    s = _WIDE_ENV.sub("", s)
    s = re.sub(r"\\([`'^\"])\{?([A-Za-z])\}?", lambda m: _ACCENTS.get(m.group(1), {}).get(m.group(2), m.group(2)), s)
    s = s.replace("\\&", "&").replace("---", "—").replace("--", "–").replace("\\ ", " ")
    s = re.sub(r"\\(?:textbf|textit|emph|textsc|texttt|mbox|hbox)\s*\{([^{}]*)\}", r"\1", s)
    s = _MATH_SYMBOL.sub(lambda m: _MATH_SYMBOLS[m.group(1)], s)
    s = s.replace("\\$", "\0").replace("$", "").replace("\0", "$")
    s = re.sub(r"\\[A-Za-z]+\*?", "", s)
    s = s.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", s).strip()


def main_text(project_dir: Path, cfg: BookaiConfig) -> str:
    main = project_dir / cfg.latex.main
    if not main.is_file():
        return ""
    return _strip_comments(main.read_text(encoding="utf-8", errors="replace"))


def resolve_title(project_dir: Path, cfg: BookaiConfig) -> tuple[str, str | None]:
    """(titre, sous-titre) du livre : [library].title, puis le .tex, puis [project].name."""
    if cfg.library.title:
        return cfg.library.title, cfg.project.subtitle
    text = main_text(project_dir, cfg)
    for command, count in (("\\LivreMakeTitle", 2), ("\\VHDLIAMakeTitle", 2), ("\\coursnom", 1), ("\\title", 1)):
        groups = _groups_after(text, command, count)
        if not groups:
            continue
        title = clean_latex(groups[0])
        if title:
            subtitle = clean_latex(groups[1]) if len(groups) > 1 else None
            return title, subtitle or cfg.project.subtitle
    return cfg.project.name, cfg.project.subtitle


def compilation_title(project_dir: Path, cfg: BookaiConfig, main: Path) -> str | None:
    """Titre du livrable compilé, propre au tome pour une collection."""
    if cfg.documents is not None:
        return None
    if cfg.structure.mode == "multi-volume":
        cfg = cfg.model_copy(deep=True)
        cfg.latex.main = main.relative_to(project_dir).as_posix()
        cfg.library.title = None
        title, subtitle = resolve_title(project_dir, cfg)
        if _shared_by_another_volume(project_dir, cfg, main, title):
            return _with_volume_number(title, subtitle)
        return title
    return resolve_title(project_dir, cfg)[0]


def _shared_by_another_volume(project_dir: Path, cfg: BookaiConfig, main: Path, title: str) -> bool:
    """Un autre tome de la collection porte-t-il le même titre de couverture ?"""
    for volume in cfg.structure.volumes:
        other = project_dir / volume / main.name
        if other == main or not other.is_file():
            continue
        other_cfg = cfg.model_copy(deep=True)
        other_cfg.latex.main = other.relative_to(project_dir).as_posix()
        if resolve_title(project_dir, other_cfg)[0] == title:
            return True
    return False


_VOLUME = re.compile(r"^\s*(Tome|Volume|Livre)\s+(\d+|[IVXLC]+)\b", re.IGNORECASE)


def _with_volume_number(title: str, subtitle: str | None) -> str:
    """« Langage algorithmique » + sous-titre « Tome 2 — … » -> « Langage algorithmique – Tome 2 »."""
    m = _VOLUME.match(subtitle or "")
    if m is None or re.search(rf"\b{m.group(1)}\b", title, re.IGNORECASE):
        return title
    return f"{title} – {m.group(1).capitalize()} {m.group(2)}"
