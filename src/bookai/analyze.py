"""Analyse heuristique de cohérence terminologique.

Pas de LLM. Parse les .tex via latex-correct, compte les termes, détecte
les variations de casse et les acronymes potentiellement non définis.
"""

from __future__ import annotations

import logging
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path

logger = logging.getLogger(__name__)

# Mots à ignorer : articles, prépositions, conjonctions très fréquentes
_STOPWORDS_FR: frozenset[str] = frozenset(
    {
        "les",
        "des",
        "une",
        "que",
        "qui",
        "pour",
        "dans",
        "sur",
        "avec",
        "par",
        "sans",
        "sous",
        "vers",
        "chez",
        "selon",
        "entre",
        "mais",
        "donc",
        "car",
        "non",
        "oui",
        "est",
        "ont",
        "sont",
        "été",
        "avoir",
        "être",
        "fait",
        "faire",
        "très",
        "tout",
        "tous",
        "toute",
        "toutes",
        "même",
        "aussi",
        "plus",
        "moins",
        "bien",
        "alors",
        "autre",
        "autres",
        "leur",
        "leurs",
        "notre",
        "votre",
        "nos",
        "vos",
        "son",
        "ses",
        "cet",
        "cette",
        "ces",
        "lui",
        "elle",
        "elles",
        "ils",
        "nous",
        "vous",
        "pas",
        "où",
        "lorsque",
        "comme",
        "ainsi",
        "comment",
        "pourquoi",
        "voici",
        "voilà",
        "ici",
        "the",
        "and",
        "for",
        "with",
        "are",
        "this",
        "that",
        "from",
    }
)

WORD_RE: re.Pattern[str] = re.compile(r"\b[A-Za-zÀ-ÿ][A-Za-zÀ-ÿ-]{2,}\b")
ACRONYM_RE: re.Pattern[str] = re.compile(r"\b[A-Z]{2,}[A-Z0-9]*\b")


@dataclass
class TerminologyReport:
    """Résultat de l'analyse."""

    total_words: int = 0
    term_counts: Counter[str] = field(default_factory=Counter)
    acronym_counts: Counter[str] = field(default_factory=Counter)
    case_variants: dict[str, list[tuple[str, int]]] = field(default_factory=dict)
    # acronymes utilisés mais dont aucune expansion plausible n'a été trouvée
    undefined_acronyms: list[str] = field(default_factory=list)


def collect_text_from_project(root: Path) -> str:
    """Concatène le texte naturel de tous les .tex sous sources/.

    Utilise l'API latex-correct si disponible ; sinon fallback regex naïf.
    """
    sources = root / "sources"
    if not sources.is_dir():
        sources = root  # fallback : projet plat

    tex_files = sorted(sources.rglob("*.tex"))
    if not tex_files:
        return ""

    combined: list[str] = []
    try:
        from latex_correct import Project, collect_paragraphs

        for f in tex_files:
            try:
                project = Project.from_path(f)
                paragraphs = collect_paragraphs(project.root, project.source)
                combined.append(" ".join(p.source_slice for p in paragraphs))
            except Exception as exc:
                logger.warning("Skip %s : %s", f, exc)
    except ImportError:
        # Fallback naïf : enlève les commandes LaTeX par regex
        logger.warning("latex-correct indisponible, fallback regex naïf")
        for f in tex_files:
            try:
                raw = f.read_text(encoding="utf-8")
                clean = re.sub(r"\\[a-zA-Z]+\*?(\{[^}]*\})*", " ", raw)
                clean = re.sub(r"%[^\n]*", "", clean)
                clean = re.sub(r"\$[^$]*\$", "", clean)
                combined.append(clean)
            except Exception as exc:
                logger.warning("Skip %s : %s", f, exc)

    return "\n\n".join(combined)


def analyze_terminology(text: str, min_count: int = 2) -> TerminologyReport:
    """Analyse statistique de la cohérence terminologique.

    Args:
        text: tout le texte naturel concaténé du projet.
        min_count: seuil minimum pour considérer un terme dans les variants.

    Returns:
        TerminologyReport avec termes, acronymes, variants de casse, alertes.
    """
    report = TerminologyReport()

    # 1. Compte des mots (>= 3 chars, hors stopwords)
    for m in WORD_RE.finditer(text):
        w = m.group(0)
        if w.lower() in _STOPWORDS_FR:
            continue
        report.term_counts[w] += 1
        report.total_words += 1

    # 2. Compte des acronymes (uppercase)
    for m in ACRONYM_RE.finditer(text):
        report.acronym_counts[m.group(0)] += 1

    # 3. Variants de casse : groupe par lower()
    by_lower: dict[str, Counter[str]] = defaultdict(Counter)
    for term, count in report.term_counts.items():
        by_lower[term.lower()][term] += count

    for lower, forms in by_lower.items():
        if len(forms) > 1 and all(c >= min_count for c in forms.values()):
            # Plusieurs formes coexistent, chacune ≥ min_count fois
            report.case_variants[lower] = sorted(forms.items(), key=lambda kv: -kv[1])

    # 4. Acronymes potentiellement non définis
    for acronym in list(report.acronym_counts):
        if len(acronym) < 2:
            continue
        if _acronym_has_expansion(text, acronym):
            continue
        report.undefined_acronyms.append(acronym)

    report.undefined_acronyms.sort()

    return report


def _acronym_has_expansion(text: str, acronym: str, window: int = 200) -> bool:
    """True si on trouve une expansion plausible de `acronym` dans `text`.

    Heuristique : dans une fenêtre autour de la première occurrence, chercher
    une séquence de `len(acronym)` mots dont les initiales (majuscule) forment
    l'acronyme, ou la séquence "(<acronym>)" précédée de mots-clés.
    """
    idx = text.find(acronym)
    if idx < 0:
        return False
    start = max(0, idx - window)
    end = min(len(text), idx + window)
    context = text[start:end]
    # Pattern : "Mot1 Mot2 ... (ACR)"
    paren_pattern = re.escape(f"({acronym})")
    if re.search(rf"(?:\b[A-Z][a-zé-]+\s+){{{len(acronym)},}}{paren_pattern}", context):
        return True
    # Pattern inverse : "ACR (Mot1 Mot2 ...)"
    inverse_pattern = (
        rf"\b{re.escape(acronym)}\s*\("
        rf"[A-Z][a-zé-]+(?:\s+[A-Z]?[a-zé-]+){{{len(acronym) - 1},}}\)"
    )
    return bool(re.search(inverse_pattern, context))
