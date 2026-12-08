"""Traduction dans le projet même : sources traduites, document principal ``livre-<langue>.tex``, PDF à côté.

    livre.tex                     original          → livre.pdf
    livre-fr.tex                  traduction        → livre-fr.pdf   (même préambule, babel en français)
    traduction/fr/chapitres/…     sources traduites (même arborescence que l'original)
    traduction/fr/glossaire.toml, style.md, unites/, journal.json   fichiers de travail

Les sources traduites sont régénérées à partir des unités enregistrées (la revue
est le lieu des corrections) ; un fichier traduit retouché à la main depuis la
dernière génération n'est pas écrasé (signalé). Un paragraphe pas encore traduit
reste dans la langue d'origine, entouré de ``\\BookaiVO`` … ``\\BookaiVOfin`` (marque
réglable) : le PDF traduit compile toujours. ``[[translations]]`` du book.toml
garde la liste des traductions (langue, fichiers, modèles, date).
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomlkit

from bookai.epub_import.style import babel_language
from bookai.titles import _group_at
from bookai.translation.units import Segment, latex_problems, split
from bookai.translation.workspace import LANGUAGE_NAMES, TranslationError, Workspace

OLD_COPY_MARKER = ".bookai-traduction"  # copie séparée <slug>-<langue> des premières versions
MARKS = ("couleur", "marge", "aucun")
_INCLUDE = re.compile(r"(\\(?:include|input)\{)([^{}]+)(\})")
_BEGIN_DOCUMENT = re.compile(r"^[ \t]*\\begin\{document\}", re.MULTILINE)
_DOCUMENTCLASS = re.compile(r"^[ \t]*\\documentclass.*$", re.MULTILINE)
_BABEL = re.compile(r"(\\usepackage\[)([^\]]*)(\]\{babel\})")

MARK_DEFINITIONS = {
    "couleur": "\\usepackage{xcolor}\n"
    "\\providecommand{\\BookaiVO}{\\color{orange!75!black}}\n"
    "\\providecommand{\\BookaiVOfin}{\\normalcolor}\n",
    "marge": "\\providecommand{\\BookaiVO}{}\n"
    "\\providecommand{\\BookaiVOfin}{\\ifinner\\else\\ifhmode\\marginpar{\\footnotesize\\sffamily VO}\\fi\\fi}\n",
    "aucun": "\\providecommand{\\BookaiVO}{}\n\\providecommand{\\BookaiVOfin}{}\n",
}


@dataclass
class BuildResult:
    main: str
    pdf: str
    files: int = 0
    translated: int = 0
    missing: int = 0
    per_file: dict[str, tuple[int, int]] = field(default_factory=dict)
    kept: list[str] = field(default_factory=list)  # fichiers retouchés à la main, non régénérés
    # traductions écartées avant compilation (laissées en VO) : fichier, n° de paragraphe, raison
    issues: list[dict[str, Any]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    compiled: bool | None = None
    log_tail: str = ""
    duration_seconds: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


def _hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def _mark_setting(ws: Workspace, override: str | None) -> str:
    if override:
        if override not in MARKS:
            raise TranslationError(f"Marque inconnue : {override} (choix : {', '.join(MARKS)})")
        return override
    from bookai.config import load_book_toml

    saved = load_book_toml(ws.project / "book.toml").translations  # relu : réglage enregistré depuis
    current = next((t for t in saved if t.lang == ws.lang), None)
    return current.untranslated if current else "couleur"


def _assemble(
    segments: list[Segment], done: dict[str, str], mark: bool, issues: list[tuple[int, str]] | None = None
) -> tuple[str, int, int]:
    """Fichier traduit. Contrôle avant compilation : une traduction qui casserait le LaTeX (``%`` nu,
    accolades déséquilibrées) est remplacée par l'original marqué et notée dans ``issues`` (n° de paragraphe)."""
    out: list[str] = []
    ok = missing = 0
    number = 0
    for s in segments:
        if s.unit is not None:
            number += 1
        if s.unit is None:
            out.append(s.text)
        elif s.unit.key in done and not (problems := latex_problems(done[s.unit.key], s.unit.source)):
            out.append(done[s.unit.key])
            ok += 1
        else:
            if s.unit.key in done and issues is not None:
                issues.append((number, problems[0]))
            missing += 1
            # pas de marque dans le préambule (\color y est interdit)
            out.append(f"\\BookaiVO{{}}{s.text}\\BookaiVOfin{{}}" if mark and not s.unit.strict else s.text)
    return "".join(out), ok, missing


def _redirect_includes(text: str, ws: Workspace, sources: set[str]) -> str:
    """``\\include{chapitres/01}`` → ``\\include{traduction/fr/chapitres/01}`` pour les fichiers traduits."""
    base = Path(ws.config.latex.main).parent

    def sub(m: re.Match[str]) -> str:
        target = m.group(2).strip()
        rel = (base / target).as_posix()
        rel_tex = rel if rel.endswith(".tex") else rel + ".tex"
        if rel_tex not in sources or rel_tex == ws.config.latex.main:
            return m.group(0)
        new = Path(ws.translated_path(rel_tex))
        if not target.endswith(".tex"):
            new = new.with_suffix("")
        if base.as_posix() not in ("", ".") and new.is_relative_to(base):
            new = new.relative_to(base)
        return m.group(1) + new.as_posix() + m.group(3)

    return _INCLUDE.sub(sub, text)


def _switch_language(text: str, ws: Workspace, warnings: list[str]) -> str:
    old, new = babel_language(ws.source_lang), babel_language(ws.lang)
    if not new:
        warnings.append(f"langue {ws.lang} inconnue de babel : la langue du document reste à régler à la main")
        return text
    m = _BABEL.search(text)
    if m:
        options = [o.strip() for o in m.group(2).split(",") if o.strip()]
        options = [o for o in options if o not in (old, new)] + ([old] if old else []) + [new]
        # la dernière option de babel est la langue principale du document
        return text[: m.start()] + m.group(1) + ",".join(dict.fromkeys(options)) + m.group(3) + text[m.end() :]
    # babel chargé par un style (livre-commun.sty) : on ajoute la langue et on la sélectionne
    dc = _DOCUMENTCLASS.search(text)
    if dc is None:
        warnings.append("\\documentclass introuvable : la langue du document reste à régler à la main")
        return text
    text = text[: dc.end()] + f"\n\\PassOptionsToPackage{{{new}}}{{babel}}" + text[dc.end() :]
    return _inject_before_document(text, f"\\AtBeginDocument{{\\selectlanguage{{{new}}}}}\n")


_TITLE_COMMANDS = (("\\LivreMakeTitle", 2), ("\\VHDLIAMakeTitle", 2), ("\\coursnom", 1), ("\\title", 1))
_TEX_SPECIALS = {"&": r"\&", "%": r"\%", "$": r"\$", "#": r"\#", "_": r"\_"}


def _tex(text: str) -> str:
    return "".join(_TEX_SPECIALS.get(c, c) for c in text)


def _group_spans(text: str, start: int, count: int) -> list[tuple[int, int]]:
    """Positions (début de « { », fin après « } ») de ``count`` groupes consécutifs dès ``start``."""
    spans: list[tuple[int, int]] = []
    pos = start
    for _ in range(count):
        while pos < len(text) and text[pos] in " \t\r\n":
            pos += 1
        got = _group_at(text, pos)
        if got is None:
            break
        spans.append((pos, got[1]))
        pos = got[1]
    return spans


def apply_title(text: str, title: str, subtitle: str | None) -> str:
    """Titre (et sous-titre) de la page de garde : ``\\LivreMakeTitle``, ``\\VHDLIAMakeTitle``,
    ``\\coursnom``, ``\\title`` (« Titre\\\\[0.5em]\\large Sous-titre »), à leur première occurrence."""
    for command, count in _TITLE_COMMANDS:
        m = re.search(re.escape(command) + r"(?![A-Za-z])", text)
        if m is None:
            continue
        spans = _group_spans(text, m.end(), count)
        if not spans:
            continue
        values = [_tex(title)]
        if command == "\\title" and subtitle:
            values = [f"{_tex(title)}\\\\[0.5em]\\large {_tex(subtitle)}"]
        if count == 2 and subtitle is not None:
            values.append(_tex(subtitle))
        for (a, b), value in reversed(list(zip(spans, values, strict=False))):
            text = text[:a] + "{" + value + "}" + text[b:]
    return text


def _inject_before_document(text: str, block: str) -> str:
    m = _BEGIN_DOCUMENT.search(text)
    if m is None:
        return text
    return text[: m.start()] + block + text[m.start() :]


def old_copy(ws: Workspace) -> Path | None:
    """Copie séparée ``<slug>-<langue>`` laissée par l'ancienne construction (conservée, plus mise à jour)."""
    path = ws.project.parent / f"{ws.project.name}-{ws.lang}"
    return path if (path / OLD_COPY_MARKER).is_file() else None


def generate(ws: Workspace, untranslated: str | None = None) -> BuildResult:
    """Écrit les sources traduites et ``livre-<langue>.tex`` ; met à jour ``[[translations]]``."""
    from bookai.config import load_book_toml

    mark_kind = _mark_setting(ws, untranslated)
    cfg = load_book_toml(ws.project / "book.toml")  # relu : titre déclaré depuis
    entry = next((t for t in cfg.translations if t.lang == ws.lang), None)
    source_name = LANGUAGE_NAMES.get(ws.source_lang, ws.source_lang)
    sources = ws.tex_files()
    if not sources or sources[0] != ws.config.latex.main:
        raise TranslationError(f"Document principal introuvable : {ws.config.latex.main}")
    stamps_path = ws.dir / "generes.json"
    stamps: dict[str, str] = json.loads(stamps_path.read_text(encoding="utf-8")) if stamps_path.is_file() else {}
    result = BuildResult(main=ws.translated_main, pdf=Path(ws.translated_main).with_suffix(".pdf").as_posix())
    models: set[str] = set()
    for rel in sources:
        source = (ws.project / rel).read_text(encoding="utf-8")
        units = ws.load_units(rel)
        models |= {str(v["model"]) for v in units.values() if v.get("model") and v.get("model") != "main"}
        done = {k: str(v["latex"]) for k, v in units.items() if v.get("latex")}
        found: list[tuple[int, str]] = []
        text, ok, missing = _assemble(split(source), done, mark_kind != "aucun", found)
        result.issues += [{"file": rel, "paragraph": n, "reason": reason} for n, reason in found]
        text = _redirect_includes(text, ws, set(sources))
        if rel == ws.config.latex.main:
            if entry is not None and entry.title:
                text = apply_title(text, entry.title, entry.subtitle)
            text = _inject_before_document(
                text,
                f"% bookai : série et rang traduits (pastille de la page de titre)\n"
                f"\\ifdefined\\LivreSerie\\InputIfFileExists{{livre-serie-{ws.lang}.tex}}{{}}{{}}\\fi\n",
            )
            text = _switch_language(text, ws, result.warnings)
            text = _inject_before_document(
                text,
                f"% bookai : paragraphes pas encore traduits (laissés en {source_name}), marque « {mark_kind} »\n"
                + MARK_DEFINITIONS[mark_kind],
            )
            text = f"% Traduction ({ws.lang}) de {rel}, produite par bookai : corrigez dans la revue.\n" + text
        target_rel = ws.translated_path(rel)
        target = ws.project / target_rel
        result.files += 1
        result.translated += ok
        result.missing += missing
        result.per_file[rel] = (ok, missing)
        recorded = stamps.get(target_rel)
        if target.is_file() and recorded and _hash(target.read_text(encoding="utf-8")) != recorded:
            result.kept.append(target_rel)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
        stamps[target_rel] = _hash(text)
    ws.dir.mkdir(parents=True, exist_ok=True)
    stamps_path.write_text(json.dumps(stamps, indent=1, sort_keys=True), encoding="utf-8")
    _record(ws, result, sorted(models), mark_kind)
    from bookai import series

    cfg = load_book_toml(ws.project / "book.toml")
    saved = next((t for t in cfg.translations if t.lang == ws.lang), None)
    if saved is not None:
        series.write_translation_series_file(ws.project, cfg, saved)
    if result.issues:
        result.warnings.append(
            "Traduction écartée (le LaTeX ne compilerait pas), paragraphe laissé dans la langue d'origine : "
            + " ; ".join(f"{i['file']} § {i['paragraph']} : {i['reason']}" for i in result.issues[:10])
            + (" …" if len(result.issues) > 10 else "")
        )
    if result.kept:
        result.warnings.append(
            f"{len(result.kept)} fichier(s) traduit(s) modifié(s) à la main, non régénéré(s) : "
            + ", ".join(result.kept[:5])
            + " (supprimez-les pour les régénérer)"
        )
    if result.missing:
        result.warnings.append(f"{result.missing} paragraphe(s) encore en {source_name}, marqué(s) « {mark_kind} »")
    copy = old_copy(ws)
    if copy is not None:
        result.warnings.append(
            f"L'ancienne copie séparée {copy} n'est plus mise à jour (la traduction est maintenant dans le projet) ; "
            "elle est conservée, supprimez-la si elle ne sert plus"
        )
    return result


def _record(ws: Workspace, result: BuildResult, models: list[str], mark_kind: str) -> None:
    """``[[translations]]`` du book.toml, réécrit avec tomlkit (commentaires et mise en forme conservés)."""
    path = ws.project / "book.toml"
    doc = tomlkit.parse(path.read_text(encoding="utf-8"))
    entries: Any = doc.get("translations")
    if entries is None:
        doc.add(tomlkit.nl())
        doc["translations"] = tomlkit.aot()
        entries = doc["translations"]
    entry = next((e for e in entries if e.get("lang") == ws.lang), None)
    if entry is None:
        entries.append(tomlkit.table())
        entry = entries[-1]
    entry["lang"] = ws.lang
    entry["main"] = result.main
    entry["pdf"] = result.pdf
    entry["models"] = models
    entry["updated"] = dt.date.today().isoformat()
    entry["translated"] = result.translated
    entry["total"] = result.translated + result.missing
    entry["untranslated"] = mark_kind
    if not entry.get("title"):  # titre lu dans le document traduit, déclaré désormais
        from bookai.config import TranslationConfig
        from bookai.titles import translation_title

        title, subtitle = translation_title(ws.project, ws.config, TranslationConfig(lang=ws.lang, main=result.main))
        entry["title"] = title
        if subtitle:
            entry["subtitle"] = subtitle
    path.write_text(tomlkit.dumps(doc), encoding="utf-8")


def compile_translation(ws: Workspace, result: BuildResult) -> BuildResult:
    """``latexmk`` sur ``livre-<langue>.tex`` avec la commande du projet → ``livre-<langue>.pdf``."""
    from bookai import documents
    from bookai.compile_runner import run_latexmk
    from bookai.config import load_book_toml

    cfg = ws.config
    compiled = run_latexmk(
        ws.project / result.main,
        cfg.latex.command,
        timeout=cfg.latex.timeout,
        env=documents.project_env(ws.project, cfg),
    )
    result.compiled = compiled.success
    produced = ws.project / result.pdf
    if produced.is_file():  # copie publiée sous le titre traduit (« Titre – Série – Tome N.pdf »)
        from bookai.compile_runner import publish_pdf_copy, title_to_filename
        from bookai.titles import compilation_title

        cfg = load_book_toml(ws.project / "book.toml")
        stem = title_to_filename(compilation_title(ws.project, cfg, ws.project / result.main) or "")
        if stem:
            publish_pdf_copy(produced, produced.with_name(f"{stem}.pdf"))
    result.log_tail = compiled.log_tail
    result.duration_seconds = compiled.duration_seconds
    return result


def build(ws: Workspace, *, compile_pdf: bool = True, untranslated: str | None = None) -> BuildResult:
    result = generate(ws, untranslated)
    return compile_translation(ws, result) if compile_pdf else result


# ----------------------------------------------------------------------------- comparaison des PDF
_NEWLABEL = re.compile(r"\\newlabel\{([^{}]*)\}\{")
_AUX_INPUT = re.compile(r"\\@input\{([^{}]+)\}")
STRUCTURE = re.compile(r"^(part|chapter|section|subsection)[.*]")


def _groups(text: str, i: int, count: int) -> list[str]:
    """``count`` groupes ``{…}`` consécutifs à partir de ``text[i] == "{"``."""
    out: list[str] = []
    while len(out) < count and i < len(text) and text[i] == "{":
        depth, j = 0, i
        while j < len(text):
            if text[j] == "\\":
                j += 2
                continue
            if text[j] == "{":
                depth += 1
            elif text[j] == "}":
                depth -= 1
                if depth == 0:
                    break
            j += 1
        out.append(text[i + 1 : j])
        i = j + 1
    return out


def sections(project: Path, main: str) -> list[dict[str, str]]:
    """Parties, chapitres et sections d'un document compilé, dans l'ordre, lus dans ses ``.aux`` :
    étiquette, numéro, page imprimée, titre, ancre hyperref (destination nommée du PDF)."""
    out: list[dict[str, str]] = []
    seen: set[Path] = set()

    def read(path: Path) -> None:
        if path in seen or not path.is_file():
            return
        seen.add(path)
        text = path.read_text(encoding="utf-8", errors="replace")
        pos = 0
        while True:
            nl = _NEWLABEL.search(text, pos)
            inc = _AUX_INPUT.search(text, pos)
            if inc is not None and (nl is None or inc.start() < nl.start()):
                read(project / inc.group(1))
                pos = inc.end()
                continue
            if nl is None:
                return
            fields = _groups(text, nl.end() - 1, 1)
            inner = _groups(fields[0], 0, 5) if fields else []
            pos = nl.end()
            if len(inner) >= 4 and STRUCTURE.match(inner[3]) and not nl.group(1).endswith("@cref"):
                out.append(
                    {"label": nl.group(1), "number": inner[0], "page": inner[1], "title": inner[2], "anchor": inner[3]}
                )

    read(project / Path(main).with_suffix(".aux"))
    return out
