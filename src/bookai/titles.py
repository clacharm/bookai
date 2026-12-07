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
        return _volume_title(title, subtitle, main_text(project_dir, cfg), main.parent.name, series_name(cfg))
    return resolve_title(project_dir, cfg)[0]


_VOLUME_WORD = r"(Tome|Volume|Livre)\s+(\d+|[IVXLC]+)\b"
_VOLUME_AT_START = re.compile(r"^\s*" + _VOLUME_WORD, re.IGNORECASE)
_VOLUME_ANYWHERE = re.compile(r"\b" + _VOLUME_WORD, re.IGNORECASE)
_VOLUME_DIR = re.compile(r"^(tome|volume|livre)-?(\d+)", re.IGNORECASE)


def series_name(cfg: BookaiConfig) -> str | None:
    """Nom de la série : [library] collection, sinon le nom du projet s'il n'est pas un identifiant."""
    if cfg.library.collection:
        return cfg.library.collection
    name = cfg.project.name.strip()
    return None if not name or re.fullmatch(r"[A-Za-z0-9_\-]+", name) else name


def _squash(text: str) -> str:
    return "".join(ch for ch in text.casefold() if ch.isalnum())


def _volume_number(title: str, subtitle: str | None, tex: str, directory: str) -> tuple[str, str] | None:
    """(« Tome », « 2 ») : dans le titre, sinon le sous-titre, sinon ``\\title``, sinon le dossier."""
    found = _VOLUME_ANYWHERE.search(title) or _VOLUME_AT_START.match(subtitle or "")
    if found is None:
        groups = _groups_after(tex, "\\title", 1)
        found = _VOLUME_ANYWHERE.search(clean_latex(groups[0])) if groups else None
    if found is not None:
        return found.group(1).capitalize(), found.group(2).upper() if not found.group(2).isdigit() else found.group(2)
    folder = _VOLUME_DIR.match(directory)
    if folder is None:
        return None
    return folder.group(1).capitalize(), str(int(folder.group(2)))


def _volume_title(title: str, subtitle: str | None, tex: str, directory: str, series: str | None) -> str:
    """« Titre du tome – Série – Tome N » (« Langage algorithmique – Tome 2 » si titre = série).

    Un titre qui porte déjà un numéro (« Livre 1 : … ») reste tel quel.
    """
    number = _volume_number(title, subtitle, tex, directory)
    if number is None or _VOLUME_ANYWHERE.search(title):
        return title
    parts = [title]
    if series and _squash(series) not in _squash(title):
        parts.append(series)
    return " – ".join([*parts, " ".join(number)])


def volume_series(project_dir: Path, cfg: BookaiConfig, main: Path) -> tuple[str, str] | None:
    """(série, rang) d'un tome de collection, pour les métadonnées EPUB ; None hors collection."""
    if cfg.structure.mode != "multi-volume" or main.parent == project_dir:
        return None
    series = series_name(cfg)
    if series is None:
        return None
    vcfg = cfg.model_copy(deep=True)
    vcfg.latex.main = main.relative_to(project_dir).as_posix()
    vcfg.library.title = None
    title, subtitle = resolve_title(project_dir, vcfg)
    number = _volume_number(title, subtitle, main_text(project_dir, vcfg), main.parent.name)
    return (series, number[1]) if number is not None and number[1].isdigit() else None
