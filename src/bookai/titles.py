"""Titre réel d'un livre : lu dans le .tex principal, sinon le nom du projet.

Le nom du projet (``[project].name`` du book.toml) est souvent un identifiant
(``capteur_iot``, ``INFO_GENERALE``) ; le titre qui s'imprime sur la couverture se trouve dans
``\\LivreMakeTitle{titre}{sous-titre}{...}{...}``, ``\\title{...}`` ou ``\\coursnom{...}``.
"""

from __future__ import annotations

import re
from pathlib import Path

from bookai.config import BookaiConfig, TranslationConfig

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
    found = title_in_tex(main_text(project_dir, cfg))
    if found is not None:
        return found[0], found[1] or cfg.project.subtitle
    return cfg.project.name, cfg.project.subtitle


def project_title(project_dir: Path, cfg: BookaiConfig) -> str:
    """Nom affiché d'un projet : celui de sa série s'il compte plusieurs tomes (son .tex principal
    est la page de titre du tome 1), sinon le titre du livre."""
    if cfg.structure.mode == "multi-volume" and cfg.structure.volumes:
        return series_name(cfg) or cfg.project.name
    return resolve_title(project_dir, cfg)[0]


_LINE_BREAK = re.compile(r"\\\\(?:\s*\[[^\]]*\])?")


def title_in_tex(text: str) -> tuple[str, str | None] | None:
    """(titre, sous-titre) de la page de titre : ``\\LivreMakeTitle``, ``\\VHDLIAMakeTitle``,
    ``\\coursnom``, ``\\title`` ; dans ``\\title{Titre\\\\ sous-titre}``, le retour à la ligne
    sépare le titre du sous-titre."""
    for command, count in (("\\LivreMakeTitle", 2), ("\\VHDLIAMakeTitle", 2), ("\\coursnom", 1), ("\\title", 1)):
        groups = _groups_after(text, command, count)
        if not groups:
            continue
        raw, sub = groups[0], groups[1] if len(groups) > 1 else None
        if sub is None and _LINE_BREAK.search(raw):
            raw, sub = _LINE_BREAK.split(raw, maxsplit=1)
        title = clean_latex(raw).rstrip(" :")
        if title:
            return title, (clean_latex(sub) if sub else None) or None
    return None


def translation_of(project_dir: Path, cfg: BookaiConfig, main: Path) -> TranslationConfig | None:
    """Traduction déclarée dont ``main`` est le document principal, sinon None."""
    return next((t for t in cfg.translations if project_dir / t.main == main), None)


def translation_title(project_dir: Path, cfg: BookaiConfig, t: TranslationConfig) -> tuple[str, str | None]:
    """(titre, sous-titre) d'une traduction : ``[[translations]] title``, sinon lu dans le document
    traduit (``\\title{Titre\\\\ sous-titre}`` coupé au retour à la ligne), sinon ceux de l'original."""
    if t.title:
        return t.title, t.subtitle
    path = project_dir / t.main
    text = _strip_comments(path.read_text(encoding="utf-8", errors="replace")) if path.is_file() else ""
    found = title_in_tex(text)
    if found is not None:
        return found
    return resolve_title(project_dir, cfg)


def compilation_title(project_dir: Path, cfg: BookaiConfig, main: Path) -> str | None:
    """Titre publié du livrable compilé depuis ``main`` : « Titre – Série – Tome N » pour un volume de série."""
    from bookai import series

    if cfg.documents is not None and not series.is_volume_main(project_dir, cfg, main):
        return None  # les documents d'un recueil gardent leur nom ; ses tomes ont un titre publié
    translation = translation_of(project_dir, cfg, main)
    if translation is not None:
        title = translation_title(project_dir, cfg, translation)[0]
        tpos = series.translation_position(project_dir, cfg, translation)
        return series.published_title(title, tpos) if tpos is not None else title
    if cfg.structure.mode == "multi-volume":
        title = resolve_title(project_dir, series.volume_cfg(project_dir, cfg, main))[0]
    else:
        title = resolve_title(project_dir, cfg)[0]
    pos = series.position(project_dir, cfg, main)
    return series.published_title(title, pos) if pos is not None else title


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


def volume_number(title: str, subtitle: str | None, tex: str, directory: str) -> tuple[str, str] | None:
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


def volume_series(project_dir: Path, cfg: BookaiConfig, main: Path) -> tuple[str, str] | None:
    """(série, rang) d'un volume de série, pour les métadonnées EPUB ; None hors série."""
    from bookai import series

    translation = translation_of(project_dir, cfg, main)
    if translation is not None:
        pos = series.translation_position(project_dir, cfg, translation)
    else:
        pos = series.position(project_dir, cfg, main)
    if pos is None or pos.series is None or not pos.rank.isdigit():
        return None
    return pos.series, pos.rank
