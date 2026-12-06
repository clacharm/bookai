"""Analyse des références croisées et des TODO d'un projet LaTeX.

Détections (spec fonctionnelle §26.2 et §33) :
    - références cassées (``\\ref`` sans ``\\label`` correspondant) ;
    - labels orphelins (définis mais jamais référencés) ;
    - citations sans entrée bibliographique ;
    - entrées bibliographiques jamais citées ;
    - figures incluses mais absentes du disque ;
    - commentaires ``% TODO`` / ``% FIXME`` localisés.

Analyse purement statique (regex sur les sources), sans compilation : le but
est de remonter les problèmes *avant* latexmk, avec fichier:ligne précis pour
ouvrir la vue correction au bon endroit.
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# \label{key}
_LABEL_RE = re.compile(r"\\label\{([^}]+)\}")
# \ref{a}, \eqref, \autoref, \cref/\Cref (multi-clés), \pageref, \vref
_REF_RE = re.compile(r"\\(?:ref|eqref|autoref|[cC]ref|pageref|vref)\{([^}]+)\}")
# \cite{a,b}, variantes natbib/biblatex
_CITE_RE = re.compile(r"\\(?:cite|citep|citet|parencite|textcite|autocite|footcite)\*?(?:\[[^\]]*\])*\{([^}]+)\}")
# \includegraphics[opts]{path}
_GRAPHICS_RE = re.compile(r"\\includegraphics\*?(?:\[[^\]]*\])?\{([^}]+)\}")
# @article{key, / @book{key, ...
_BIBENTRY_RE = re.compile(r"@\w+\s*\{\s*([^,\s]+)\s*,")
# % TODO ... / % FIXME ...  (dans un commentaire)
_TODO_RE = re.compile(r"%[^\n]*?\b(TODO|FIXME)\b[:\s]*([^\n]*)")
# % de commentaire non échappé (pour purger avant scan des refs)
_COMMENT_RE = re.compile(r"(?<!\\)%.*$")

_GRAPHICS_EXTENSIONS = (".pdf", ".png", ".jpg", ".jpeg", ".eps", ".svg")


# M6 : severite par type. Les references cassees / figures / citations
# manquantes cassent la compilation ou le PDF -> error. Un label ou une
# entree bib jamais utilises sont souvent volontaires -> info.
_SEVERITY_BY_KIND = {
    "broken-ref": "error",
    "missing-citation": "error",
    "missing-figure": "error",
    "orphan-label": "info",
    "uncited-entry": "info",
}


@dataclass(frozen=True)
class RefIssue:
    """Un problème de référence localisé."""

    kind: str  # broken-ref | orphan-label | missing-citation | uncited-entry | missing-figure
    file: str  # chemin relatif au projet
    line: int  # 1-based
    name: str  # clé/chemin concerné
    message: str

    @property
    def severity(self) -> str:
        """``error`` (bloque/casse le rendu) ou ``info`` (souvent volontaire)."""
        return _SEVERITY_BY_KIND.get(self.kind, "error")


@dataclass(frozen=True)
class TodoItem:
    """Un TODO/FIXME localisé."""

    file: str
    line: int
    tag: str  # TODO | FIXME
    text: str


@dataclass
class ReferencesReport:
    """Résultat de l'analyse des références d'un projet."""

    n_labels: int = 0
    n_refs: int = 0
    n_citations: int = 0
    n_bib_entries: int = 0
    n_graphics: int = 0
    issues: list[RefIssue] = field(default_factory=list)


def _tex_files(root: Path) -> list[Path]:
    """Fichiers .tex du projet (sources/ si présent, sinon racine)."""
    sources = root / "sources"
    base = sources if sources.is_dir() else root
    return sorted(p for p in base.rglob("*.tex") if "build" not in p.parts)


def _bib_files(root: Path) -> list[Path]:
    return sorted(p for p in root.rglob("*.bib") if "build" not in p.parts)


def _strip_comment(line: str) -> str:
    """Retire la partie commentaire (% non échappé) d'une ligne."""
    return _COMMENT_RE.sub("", line)


def _resolve_graphics(name: str, tex_dir: Path, root: Path) -> bool:
    """True si le fichier graphique existe (avec ou sans extension)."""
    candidates = [tex_dir / name, root / name]
    sources = root / "sources"
    if sources.is_dir():
        candidates.append(sources / name)
    for cand in candidates:
        if cand.is_file():
            return True
        if not cand.suffix:
            for ext in _GRAPHICS_EXTENSIONS:
                if cand.with_suffix(ext).is_file():
                    return True
    return False


def analyze_references(root: Path) -> ReferencesReport:  # noqa: C901
    """Analyse statique des références croisées du projet ``root``."""
    report = ReferencesReport()
    # (clé → premières positions) pour générer des messages localisés
    labels: dict[str, tuple[str, int]] = {}
    refs: list[tuple[str, str, int]] = []  # (clé, fichier, ligne)
    cites: list[tuple[str, str, int]] = []
    graphics: list[tuple[str, str, int]] = []

    for tex in _tex_files(root):
        rel = str(tex.relative_to(root))
        try:
            content = tex.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            logger.warning("Skip %s : %s", tex, exc)
            continue
        for i, raw_line in enumerate(content.splitlines(), start=1):
            line = _strip_comment(raw_line)
            for m in _LABEL_RE.finditer(line):
                key = m.group(1).strip()
                labels.setdefault(key, (rel, i))
                report.n_labels += 1
            for m in _REF_RE.finditer(line):
                for key in m.group(1).split(","):
                    refs.append((key.strip(), rel, i))
            for m in _CITE_RE.finditer(line):
                for key in m.group(1).split(","):
                    cites.append((key.strip(), rel, i))
            for m in _GRAPHICS_RE.finditer(line):
                graphics.append((m.group(1).strip(), rel, i))

    report.n_refs = len(refs)
    report.n_citations = len(cites)
    report.n_graphics = len(graphics)

    bib_entries: dict[str, tuple[str, int]] = {}
    for bib in _bib_files(root):
        rel = str(bib.relative_to(root))
        try:
            content = bib.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            logger.warning("Skip %s : %s", bib, exc)
            continue
        for i, line in enumerate(content.splitlines(), start=1):
            for m in _BIBENTRY_RE.finditer(line):
                bib_entries.setdefault(m.group(1).strip(), (rel, i))
    report.n_bib_entries = len(bib_entries)

    # 1. Références cassées
    for key, rel, i in refs:
        if key and key not in labels:
            report.issues.append(RefIssue("broken-ref", rel, i, key, f"Référence cassée : aucun \\label{{{key}}}"))
    # 2. Labels orphelins
    referenced = {key for key, _, _ in refs}
    for key, (rel, i) in labels.items():
        if key not in referenced:
            report.issues.append(RefIssue("orphan-label", rel, i, key, f"Label jamais référencé : {key}"))
    # 3. Citations sans entrée (seulement si une bibliographie existe)
    if bib_entries:
        for key, rel, i in cites:
            if key and key not in bib_entries:
                report.issues.append(RefIssue("missing-citation", rel, i, key, f"Citation sans entrée bib : {key}"))
        # 4. Entrées jamais citées
        cited = {key for key, _, _ in cites}
        for key, (rel, i) in bib_entries.items():
            if key not in cited:
                report.issues.append(RefIssue("uncited-entry", rel, i, key, f"Entrée bib jamais citée : {key}"))
    # 5. Figures manquantes
    for name, rel, i in graphics:
        tex_dir = (root / rel).parent
        if not _resolve_graphics(name, tex_dir, root):
            report.issues.append(RefIssue("missing-figure", rel, i, name, f"Figure introuvable : {name}"))

    report.issues.sort(key=lambda x: (x.file, x.line))
    return report


def scan_todos(root: Path) -> list[TodoItem]:
    """Scan des ``% TODO`` / ``% FIXME`` dans les .tex du projet."""
    todos: list[TodoItem] = []
    for tex in _tex_files(root):
        rel = str(tex.relative_to(root))
        try:
            content = tex.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            logger.warning("Skip %s : %s", tex, exc)
            continue
        for i, line in enumerate(content.splitlines(), start=1):
            m = _TODO_RE.search(line)
            if m is not None:
                todos.append(TodoItem(file=rel, line=i, tag=m.group(1), text=m.group(2).strip()))
    return todos
