"""Séries de livres : rang d'un volume, titre publié, page de garde, contrôles, migration.

Une série est un nom (``[library] collection``) ; un volume de série est un livrable qui y
porte un rang. Projet séparé (``[library] volume``) ou tome d'un projet multi-volume
(``volumes = [{ dir, volume }]``) : même traitement. Voir
``Mes_Livres/_shared/specification_series.md``.
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import tomlkit

from bookai.config import BookaiConfig, TranslationConfig, load_book_toml
from bookai.errors import BookaiError
from bookai.titles import main_text, resolve_title, series_name, volume_number

logger = logging.getLogger(__name__)

DEFAULT_WORD = "Tome"
SERIES_FILE = "livre-serie.tex"
SERIES_FILE_MARKER = "% Généré par bookai depuis book.toml ([library] collection, rang du volume) : ne pas modifier."

_VOLUME_IN_TITLE = re.compile(r"\b(Tome|Volume|Livre)\s+(\d+|[IVXLC]+)\b", re.IGNORECASE)
_VOLUME_COMPLETE = re.compile(r"\bvolume\s+complet\b", re.IGNORECASE)
_TEX_SPECIALS = {"\\": r"\textbackslash{}", "&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_"}
_TEX_SPECIAL = re.compile("|".join(re.escape(c) for c in _TEX_SPECIALS))


@dataclass(frozen=True)
class SeriesPosition:
    """Place d'un volume : série (None : tome d'un projet sans nom de série), mot et rang."""

    series: str | None
    word: str
    rank: str
    declared: bool = True
    parent: str | None = None  # collection mère d'une sous-collection


def _word(cfg: BookaiConfig) -> str:
    return cfg.library.volume_word or DEFAULT_WORD


def _parent(cfg: BookaiConfig) -> str | None:
    return cfg.library.parent_collection or None


def _volume_dir(project_dir: Path, cfg: BookaiConfig, main: Path) -> str | None:
    """Dossier du tome contenant ``main`` (projet multi-volume), sinon None."""
    if cfg.structure.mode != "multi-volume" or main.parent == project_dir:
        return None
    try:
        directory = main.parent.relative_to(project_dir).as_posix()
    except ValueError:
        return None
    return directory if cfg.structure.volume(directory) is not None else None


def is_volume_main(project_dir: Path, cfg: BookaiConfig, main: Path) -> bool:
    """``main`` est le document principal d'un tome déclaré."""
    directory = _volume_dir(project_dir, cfg, main)
    return directory is not None and main == volume_main(project_dir, cfg, directory)


def volume_cfg(project_dir: Path, cfg: BookaiConfig, main: Path) -> BookaiConfig:
    """Config vue depuis ``main`` : pour un tome, son .tex fait foi (titre global ignoré)."""
    vcfg = cfg.model_copy(deep=True)
    vcfg.latex.main = main.relative_to(project_dir).as_posix()
    vcfg.library.title = None
    directory = _volume_dir(project_dir, cfg, main)
    entry = cfg.structure.volume(directory) if directory is not None else None
    if entry is not None and entry.title and main == volume_main(project_dir, cfg, entry.dir):
        vcfg.library.title = entry.title
        vcfg.project.subtitle = entry.subtitle
    return vcfg


def position(project_dir: Path, cfg: BookaiConfig, main: Path) -> SeriesPosition | None:
    """Série et rang du livrable compilé depuis ``main`` ; None hors série."""
    directory = _volume_dir(project_dir, cfg, main)
    if directory is not None:
        entry = cfg.structure.volume(directory)
        assert entry is not None
        if entry.volume is not None:
            return SeriesPosition(series_name(cfg), _word(cfg), str(entry.volume), parent=_parent(cfg))
        vcfg = volume_cfg(project_dir, cfg, main)
        title, subtitle = resolve_title(project_dir, vcfg)
        guessed = volume_number(title, subtitle, main_text(project_dir, vcfg), main.parent.name)
        if guessed is None:
            return None
        return SeriesPosition(
            series_name(cfg), cfg.library.volume_word or guessed[0], guessed[1], declared=False, parent=_parent(cfg)
        )
    if cfg.structure.mode == "multi-volume" or cfg.library.collection is None or cfg.library.volume is None:
        return None
    return SeriesPosition(cfg.library.collection, _word(cfg), str(cfg.library.volume), parent=_parent(cfg))


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text)


def _contains_series(title: str, series: str) -> bool:
    """Les mots de la série se suivent dans le titre, casse comprise (« Sécurité » n'est pas dans
    « Cybersécurité », ni la série « Robotique » dans « Bases de la robotique »)."""
    words, name = _words(title), _words(series)
    return bool(name) and any(words[i : i + len(name)] == name for i in range(len(words) - len(name) + 1))


def title_mentions_series(title: str, series: str | None) -> bool:
    """Le titre du volume porte déjà un rang (« Tome 2 ») ou le nom de la série."""
    return bool(_VOLUME_IN_TITLE.search(title)) or bool(series and _contains_series(title, series))


def published_title(title: str, pos: SeriesPosition) -> str:
    """« Titre du volume – Série – Tome N » ; la série n'est pas répétée si le titre la contient.

    Un titre qui porte déjà un rang (« Tome 1 : … », ancien usage) reste tel quel.
    """
    if _VOLUME_IN_TITLE.search(title):
        return title
    parts = [title]
    if pos.series and not _contains_series(title, pos.series):
        parts.append(pos.series)
    return " – ".join([*parts, f"{pos.word} {pos.rank}"])


def _tex_escape(text: str) -> str:
    return _TEX_SPECIAL.sub(lambda m: _TEX_SPECIALS[m.group(0)], text)


def series_tex(pos: SeriesPosition) -> str:
    """Contenu de ``livre-serie.tex`` : ``\\LivreSerie{série}{mot}{rang}``, et la collection mère d'une
    sous-collection (``\\LivreCollection``, déclarée au passage pour les styles qui ne la connaissent pas)."""
    out = f"{SERIES_FILE_MARKER}\n\\LivreSerie{{{_tex_escape(pos.series or '')}}}{{{pos.word}}}{{{pos.rank}}}\n"
    if pos.parent:
        out += f"\\providecommand{{\\LivreCollection}}[1]{{}}\\LivreCollection{{{_tex_escape(pos.parent)}}}\n"
    return out


def write_series_file(project_dir: Path, cfg: BookaiConfig, main: Path) -> Path | None:
    """Écrit ``livre-serie.tex`` à côté de ``main`` (s'il change) ; retire celui de bookai hors série.

    Un ``livre-serie.tex`` sans la marque de bookai (écrit à la main) n'est jamais touché.
    """
    return _write_series(main.parent / SERIES_FILE, position(project_dir, cfg, main))


STUDENT_SUFFIX = " (version étudiant)"


@dataclass(frozen=True)
class StudentVersion:
    pdf: Path  # PDF produit par la tâche (nom technique)
    task: str | None  # tâche [tasks] qui le produit, sinon déjà compilé à la main
    title: str  # titre publié : « Titre – Série – Tome N (version étudiant) »


def student_version(project_dir: Path, cfg: BookaiConfig, main: Path) -> StudentVersion | None:
    """Version étudiant du volume relié compilé depuis ``main`` (tome ou projet), si déclarée."""
    from bookai.titles import compilation_title

    if cfg.structure.mode == "multi-volume" and main.parent != project_dir:
        entry = cfg.structure.volume(main.parent.name)
        if entry is None or entry.student_pdf is None:
            return None
        pdf, task = main.parent / entry.student_pdf, entry.student_task
    elif main == project_dir / cfg.latex.main and cfg.library.student_pdf:
        pdf, task = project_dir / cfg.library.student_pdf, cfg.library.student_task
    else:
        return None
    title = compilation_title(project_dir, cfg, main) or main.stem
    return StudentVersion(pdf, task, title + STUDENT_SUFFIX)


def translation_position(project_dir: Path, cfg: BookaiConfig, t: TranslationConfig) -> SeriesPosition | None:
    """Série de l'original, avec le nom de série et le mot du rang traduits s'ils sont déclarés."""
    pos = position(project_dir, cfg, project_dir / cfg.latex.main)
    if pos is None:
        return None
    return SeriesPosition(t.collection or pos.series, t.volume_word or pos.word, pos.rank, pos.declared, pos.parent)


def translation_series_file(project_dir: Path, t: TranslationConfig) -> Path:
    return (project_dir / t.main).parent / f"livre-serie-{t.lang}.tex"


def write_translation_series_file(project_dir: Path, cfg: BookaiConfig, t: TranslationConfig) -> Path | None:
    """``livre-serie-<langue>.tex`` de la traduction ``t`` (série traduite), comme ``write_series_file``."""
    return _write_series(translation_series_file(project_dir, t), translation_position(project_dir, cfg, t))


def _write_series(target: Path, pos: SeriesPosition | None) -> Path | None:
    current = target.read_text(encoding="utf-8", errors="replace") if target.is_file() else None
    ours = current is None or current.startswith(SERIES_FILE_MARKER)
    if pos is None or pos.series is None:
        if current is not None and ours:
            target.unlink()
        return None
    if not ours:
        return target
    content = series_tex(pos)
    if current != content:
        target.write_text(content, encoding="utf-8")
    return target


# --- contrôles de cohérence ------------------------------------------------------------------


@dataclass(frozen=True)
class SeriesIssue:
    level: str  # « erreur » ou « avertissement »
    series: str
    message: str


@dataclass(frozen=True)
class _Member:
    label: str
    rank: int | None
    word: str
    is_volume: bool = False


def _members(root: Path) -> dict[str, list[_Member]]:
    from bookai.web.scanner import find_project_dirs

    found: dict[str, list[_Member]] = defaultdict(list)
    for project_dir in find_project_dirs(root):
        try:
            cfg = load_book_toml(project_dir / "book.toml")
        except BookaiError:
            continue
        label = project_dir.relative_to(root).as_posix()
        if cfg.structure.mode == "multi-volume" and cfg.structure.volumes:
            name = series_name(cfg)
            if name is None:
                continue
            for entry in cfg.structure.volumes:
                found[name].append(_Member(f"{label}/{entry.dir}", entry.volume, _word(cfg), is_volume=True))
        elif cfg.library.collection:
            found[cfg.library.collection].append(_Member(label, cfg.library.volume, _word(cfg)))
    return found


def check_series(root: Path) -> list[SeriesIssue]:
    """Rangs en double (erreur), rangs absents ou manquants, mots de rang différents."""
    issues: list[SeriesIssue] = []
    for name, members in sorted(_members(root).items()):
        by_rank: dict[int, list[str]] = defaultdict(list)
        for m in members:
            if m.rank is None:
                where = "volumes = [{ dir, volume }]" if m.is_volume else "[library] volume"
                issues.append(SeriesIssue("avertissement", name, f"{m.label} : rang manquant ({where})"))
            else:
                by_rank[m.rank].append(m.label)
        for rank, labels in sorted(by_rank.items()):
            if len(labels) > 1:
                issues.append(SeriesIssue("erreur", name, f"rang {rank} en double : {', '.join(sorted(labels))}"))
        if by_rank:
            low, high = min(by_rank), max(by_rank)
            missing = [str(r) for r in range(max(low, 1), high) if r not in by_rank]
            if missing:
                issues.append(SeriesIssue("avertissement", name, f"rangs manquants : {', '.join(missing)}"))
        words = sorted({m.word for m in members})
        if len(words) > 1:
            issues.append(SeriesIssue("avertissement", name, f"mots de rang différents : {', '.join(words)}"))
    from bookai.series_layout import misplaced

    issues.extend(SeriesIssue(i.level, i.series, i.message) for i in misplaced(root))
    from bookai.styles import check as check_styles

    issues.extend(SeriesIssue(i.level, i.series, i.message) for i in check_styles(root))
    return issues


# --- migration -------------------------------------------------------------------------------


@dataclass
class MigrationReport:
    project: Path
    changed: bool = False
    ranks: list[tuple[str, int]] = field(default_factory=list)
    volume_word: str | None = None
    warnings: list[str] = field(default_factory=list)


def migrate(project_dir: Path, *, dry_run: bool = False) -> MigrationReport:
    """Écrit dans book.toml le rang deviné de chaque tome déclaré par son seul nom de dossier.

    Signale aussi les titres de volume qui portent déjà la série ou le rang (à corriger à la
    main dans le .tex). Commentaires et mise en forme du book.toml sont conservés (tomlkit).
    """
    path = project_dir / "book.toml"
    cfg = load_book_toml(path)
    report = MigrationReport(project_dir)
    mains = _volume_mains(project_dir, cfg)
    for directory, main in mains:
        if main is None:
            continue
        pos = position(project_dir, cfg, main)
        vcfg = volume_cfg(project_dir, cfg, main) if directory else cfg
        title = resolve_title(project_dir, vcfg)[0]
        name = pos.series if pos else cfg.library.collection
        if pos is None and not cfg.library.collection:
            continue
        where = directory or main.name
        if title_mentions_series(title, name):
            report.warnings.append(f"{where} : le titre « {title} » contient la série ou le rang")
        if _VOLUME_COMPLETE.search(title):
            report.warnings.append(f"{where} : « Volume complet » à retirer du titre « {title} »")
    if cfg.structure.mode != "multi-volume" or all(v.volume is not None for v in cfg.structure.volumes):
        return report

    doc = tomlkit.parse(path.read_text(encoding="utf-8"))
    volumes = doc["structure"]["volumes"]
    words: set[str] = set()
    for index, item in enumerate(list(volumes)):
        if not isinstance(item, str):
            continue
        main = dict(mains).get(str(item))
        pos = position(project_dir, cfg, main) if main is not None else None
        if pos is None or not pos.rank.isdigit():
            report.warnings.append(f"{item} : rang introuvable, à déclarer à la main")
            continue
        table = tomlkit.inline_table()
        table.update({"dir": str(item), "volume": int(pos.rank)})
        volumes[index] = table
        report.ranks.append((str(item), int(pos.rank)))
        words.add(pos.word)
    if len(words) == 1 and cfg.library.volume_word is None and (word := words.pop()) != DEFAULT_WORD:
        library = doc.get("library")
        if library is None:
            library = tomlkit.table()
            doc["library"] = library
        library["volume_word"] = word
        report.volume_word = word
    report.changed = bool(report.ranks)
    if report.changed and not dry_run:
        tmp = path.with_suffix(".toml.tmp")
        tmp.write_text(tomlkit.dumps(doc), encoding="utf-8")
        tmp.replace(path)
    return report


_DOCUMENTCLASS = re.compile(r"(?m)^\s*\\documentclass\b")


def volume_main(project_dir: Path, cfg: BookaiConfig, directory: str) -> Path:
    r"""Document principal du tome ``directory`` : même nom que ``[latex] main``, ``livre.tex``,
    ``main.tex``, sinon l'unique ``.tex`` du dossier qui a un ``\documentclass`` ; à défaut, le
    chemin attendu (peut ne pas exister)."""
    folder = project_dir / directory
    expected = folder / Path(cfg.latex.main).name
    found = next((p for p in (expected, folder / "livre.tex", folder / "main.tex") if p.is_file()), None)
    if found is None and folder.resolve().is_relative_to(project_dir.resolve()):
        standalone = [
            p
            for p in sorted(folder.glob("*.tex"))
            if not p.name.startswith("__")
            and p.is_file()
            and p.resolve().is_relative_to(project_dir.resolve())
            and _DOCUMENTCLASS.search(p.read_text(encoding="utf-8", errors="replace"))
        ]
        if len(standalone) == 1:
            found = standalone[0]
    return found or expected


def _volume_mains(project_dir: Path, cfg: BookaiConfig) -> list[tuple[str, Path | None]]:
    """(dossier, .tex principal) de chaque tome ; ("", main) pour un projet simple."""
    if cfg.structure.mode != "multi-volume":
        return [("", project_dir / cfg.latex.main)]
    out: list[tuple[str, Path | None]] = []
    for directory in cfg.structure.volume_dirs:
        main = volume_main(project_dir, cfg, directory)
        out.append((directory, main if main.is_file() else None))
    return out


def prepare_series_file(project_dir: Path, cfg: BookaiConfig, main: Path) -> None:
    """``write_series_file`` avant une compilation : une erreur d'écriture n'empêche pas de compiler."""
    from bookai.titles import translation_of

    try:
        translation = translation_of(project_dir, cfg, main)
        if translation is not None:  # livre-<langue>.tex : série traduite (livre-serie-<langue>.tex)
            write_translation_series_file(project_dir, cfg, translation)
        else:
            write_series_file(project_dir, cfg, main)
    except OSError as exc:
        logger.warning("livre-serie.tex non écrit pour %s : %s", main, exc)
