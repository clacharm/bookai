"""Fichiers de travail d'une traduction, rangés dans le projet source : ``traduction/<langue>/``.

glossaire.toml           terms = {"attack surface" = "surface d'attaque"} ; keep = ["CAN", "OBD-II"]
style.md                 fiche de style : une décision éditoriale par ligne (# : commentaire)
unites/<fichier>.json    traductions faites, unité par unité (texte LaTeX, état, modèle, date)
journal.json             lots envoyés et coût cumulé
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from bookai.config import load_book_toml

LANG_RE = re.compile(r"^[a-z]{2,3}(-[A-Za-z]{2,4})?$")
LANGUAGE_NAMES = {
    "fr": "français",
    "en": "anglais",
    "de": "allemand",
    "es": "espagnol",
    "it": "italien",
    "pt": "portugais",
    "nl": "néerlandais",
}
STATUSES = ("ia", "relu", "a-revoir")

GLOSSARY_DEFAULT = """# Glossaire de la traduction : le modèle le respecte avant toute autre consigne.
# Traductions imposées (le terme source, en minuscules ou tel quel, puis sa traduction) :
[terms]
# "attack surface" = "surface d'attaque"

# Termes à garder tels quels (sigles, noms de produits, commandes) :
# keep = ["CAN", "OBD-II", "SocketCAN"]
"""

STYLE_DEFAULT = """# Fiche de style : les décisions éditoriales, appliquées après le glossaire.
# Une décision par ligne ; les lignes qui commencent par # sont ignorées.
Livre technique : ton précis et direct, phrases courtes, pas d'ajout ni d'omission.
Le lecteur est vouvoyé.
Les termes techniques anglais consacrés restent en anglais si le français ne les a pas remplacés (firmware, bus CAN).
Typographie française : espace insécable avant ; : ! ?, guillemets « », virgule décimale (jamais dans le code).
"""


class TranslationError(Exception):
    """Message en français montré tel quel à l'auteur."""


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".bookai-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
        Path(name).replace(path)
    finally:
        Path(name).unlink(missing_ok=True)


@dataclass
class Glossary:
    terms: dict[str, str] = field(default_factory=dict)
    keep: list[str] = field(default_factory=list)

    @staticmethod
    def pattern(term: str) -> re.Pattern[str]:
        return re.compile(rf"(?<!\w){re.escape(term)}(?:s|es)?(?!\w)", re.IGNORECASE)

    def relevant(self, text: str) -> tuple[dict[str, str], list[str]]:
        terms = {k: v for k, v in self.terms.items() if self.pattern(k).search(text)}
        return terms, [k for k in self.keep if self.pattern(k).search(text)]

    def prompt(self, text: str) -> str:
        terms, keep = self.relevant(text)
        lines = []
        if keep:
            lines.append("À garder tels quels : " + ", ".join(keep))
        if terms:
            lines.append("Traductions imposées :\n" + "\n".join(f"- {k} → {v}" for k, v in terms.items()))
        return "\n".join(lines)


def _generated_by_bookai(path: Path) -> bool:
    from bookai.series import SERIES_FILE_MARKER

    try:
        with path.open(encoding="utf-8", errors="replace") as f:
            return f.read(len(SERIES_FILE_MARKER)) == SERIES_FILE_MARKER
    except OSError:
        return False


class Workspace:
    def __init__(self, project: Path, lang: str) -> None:
        if not LANG_RE.match(lang):
            raise TranslationError(f"Code de langue invalide : {lang} (exemples : fr, en, de)")
        if not (project / "book.toml").is_file():
            raise TranslationError(f"Pas de book.toml dans {project}")
        self.project = project
        self.lang = lang
        self.dir = project / "traduction" / lang
        self.config = load_book_toml(project / "book.toml")

    # ------------------------------------------------------------------ langue, fichiers
    @property
    def source_lang(self) -> str:
        return self.config.project.language or "en"

    def tex_files(self) -> list[str]:
        """Fichiers .tex du livre dans l'ordre du document principal, puis les autres (hors build et traduction)."""
        main = self.config.latex.main
        ordered: list[str] = [main] if (self.project / main).is_file() else []
        main_text = (self.project / main).read_text(encoding="utf-8") if ordered else ""
        base = Path(main).parent
        for m in re.finditer(r"^[^%\n]*\\(?:include|input)\{([^{}]+)\}", main_text, re.MULTILINE):
            rel = (base / m.group(1)).as_posix()
            rel = rel if rel.endswith(".tex") else rel + ".tex"
            if (self.project / rel).is_file() and rel not in ordered:
                ordered.append(rel)
        generated = re.compile(rf"^{re.escape(Path(main).stem)}-[a-z]{{2,3}}(-[A-Za-z]{{2,4}})?\.tex$")
        for path in sorted(self.project.rglob("*.tex")):
            rel = path.relative_to(self.project).as_posix()
            if rel.split("/")[0] in {"build", "traduction", "epub", ".git"} or rel in ordered:
                continue
            if path.parent == (self.project / main).parent and generated.match(path.name):
                continue  # livre-fr.tex : document principal d'une traduction, produit par bookai
            if _generated_by_bookai(path):
                continue  # livre-serie.tex, livre-serie-fr.tex : écrits depuis book.toml
            ordered.append(rel)
        return ordered

    @property
    def translated_main(self) -> str:
        """Document principal de la traduction, à côté de l'original : ``livre.tex`` → ``livre-fr.tex``."""
        main = Path(self.config.latex.main)
        return (main.parent / f"{main.stem}-{self.lang}.tex").as_posix()

    def translated_path(self, rel: str) -> str:
        """Où va la traduction d'un fichier source : le principal à côté de l'original, les autres
        dans ``traduction/<langue>/`` avec la même arborescence (``chapitres/``, ``annexes/``…)."""
        if rel == self.config.latex.main:
            return self.translated_main
        return f"traduction/{self.lang}/{rel}"

    def check_file(self, rel: str) -> Path:
        path = (self.project / rel).resolve()
        if self.project.resolve() not in path.parents or path.suffix != ".tex" or not path.is_file():
            raise TranslationError(f"Fichier hors du projet ou introuvable : {rel}")
        return path

    # ------------------------------------------------------------------ glossaire, style
    @property
    def glossary_path(self) -> Path:
        return self.dir / "glossaire.toml"

    @property
    def style_path(self) -> Path:
        return self.dir / "style.md"

    def ensure(self) -> None:
        if not self.glossary_path.is_file():
            _atomic_write(self.glossary_path, GLOSSARY_DEFAULT)
        if not self.style_path.is_file():
            _atomic_write(self.style_path, STYLE_DEFAULT)

    def glossary(self) -> Glossary:
        if not self.glossary_path.is_file():
            return Glossary()
        try:
            data = tomllib.loads(self.glossary_path.read_text(encoding="utf-8"))
        except tomllib.TOMLDecodeError as exc:
            raise TranslationError(f"glossaire.toml illisible : {exc}") from exc
        return Glossary(
            terms={str(k): str(v) for k, v in (data.get("terms") or {}).items()},
            keep=[str(k) for k in data.get("keep") or []],
        )

    def save_glossary(self, text: str) -> None:
        try:
            tomllib.loads(text)
        except tomllib.TOMLDecodeError as exc:
            raise TranslationError(f"Glossaire refusé (TOML invalide) : {exc}") from exc
        _atomic_write(self.glossary_path, text)

    def style(self) -> list[str]:
        if not self.style_path.is_file():
            return []
        lines = self.style_path.read_text(encoding="utf-8").splitlines()
        return [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]

    def save_style(self, text: str) -> None:
        _atomic_write(self.style_path, text)

    # ------------------------------------------------------------------ unités traduites
    def units_path(self, rel: str) -> Path:
        return self.dir / "unites" / (rel.replace("/", "__") + ".json")

    def load_units(self, rel: str) -> dict[str, dict[str, Any]]:
        path = self.units_path(rel)
        if not path.is_file():
            return {}
        data = json.loads(path.read_text(encoding="utf-8"))
        return dict(data.get("units", {}))

    def save_units(self, rel: str, units: dict[str, dict[str, Any]]) -> None:
        payload = {"file": rel, "lang": self.lang, "units": units}
        _atomic_write(self.units_path(rel), json.dumps(payload, ensure_ascii=False, indent=1))

    def record(self, rel: str, key: str, latex: str, status: str, model: str) -> None:
        units = self.load_units(rel)
        units[key] = {
            "latex": latex,
            "status": status,
            "model": model,
            "date": dt.datetime.now().isoformat(timespec="seconds"),
        }
        self.save_units(rel, units)

    # ------------------------------------------------------------------ journal
    @property
    def journal_path(self) -> Path:
        return self.dir / "journal.json"

    def journal(self) -> dict[str, Any]:
        if not self.journal_path.is_file():
            return {"spent_usd": 0.0, "batches": []}
        return dict(json.loads(self.journal_path.read_text(encoding="utf-8")))

    def log_batch(self, entry: dict[str, Any]) -> None:
        journal = self.journal()
        journal["spent_usd"] = round(float(journal.get("spent_usd", 0)) + float(entry.get("usd", 0)), 6)
        journal.setdefault("batches", []).append(entry)
        journal["batches"] = journal["batches"][-500:]
        _atomic_write(self.journal_path, json.dumps(journal, ensure_ascii=False, indent=1))

    # ------------------------------------------------------------------ dernière exécution
    @property
    def last_run_path(self) -> Path:
        return self.dir / "derniere-execution.json"

    def last_run(self) -> dict[str, Any] | None:
        """Résumé de la dernière traduction (date, modèles, paragraphes, coût, arrêt, refus), ou None."""
        if not self.last_run_path.is_file():
            return None
        return dict(json.loads(self.last_run_path.read_text(encoding="utf-8")))

    def save_last_run(self, summary: dict[str, Any]) -> None:
        _atomic_write(self.last_run_path, json.dumps(summary, ensure_ascii=False, indent=1))
