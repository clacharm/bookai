"""Analyse de style : répétitions et lisibilité, par chapitre (C6, spec §26).

Heuristique, sans LLM ni lemmatisation :

- **mots surutilisés** : mots pleins (hors stopwords) dont la densité
  dépasse un seuil pour le fichier ;
- **répétitions rapprochées** : même mot plein deux fois dans une fenêtre
  glissante de N mots (localisées fichier:ligne → la GUI ouvre la vue
  correction au bon endroit) ;
- **phrases trop longues** : pourcentage de phrases > 30 mots ;
- **lisibilité** : Flesch adapté au français (Kandel & Moles,
  ``207 - 1.015·mots/phrase - 73.6·syllabes/mot``), 0–100, approximation
  assumée (syllabes = groupes de voyelles).

Le texte est nettoyé ligne à ligne (commentaires, commandes LaTeX, math
inline) pour conserver les numéros de ligne exacts.
"""

from __future__ import annotations

import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from bookai.analyze import _STOPWORDS_FR, WORD_RE
from bookai.analyze_refs import _tex_files

logger = logging.getLogger(__name__)

# Nettoyage ligne a ligne (volontairement naif : on garde les lignes).
_COMMENT_RE = re.compile(r"(?<!\\)%.*$")
_MATH_RE = re.compile(r"\$[^$]*\$")
_CMD_RE = re.compile(r"\\[a-zA-Z@]+\*?(?:\[[^\]]*\])?(?:\{[^{}]*\})*")
_BRACES_RE = re.compile(r"[{}]")
_SENTENCE_SPLIT_RE = re.compile(r"[.!?…]+")
_VOWEL_GROUP_RE = re.compile(r"[aeiouyàâéèêëîïôöùûüœæ]+", re.IGNORECASE)

_LONG_SENTENCE_WORDS = 30
_REPETITION_WINDOW = 12  # fenetre glissante en mots pleins
_OVERUSE_MIN_COUNT = 8
_OVERUSE_MIN_PER_1000 = 3.0
_MIN_WORD_LEN = 4


@dataclass(frozen=True)
class RepetitionHit:
    """Une répétition rapprochée localisée."""

    word: str
    file: str
    line: int  # ligne de la 2e occurrence
    distance: int  # distance en mots pleins


@dataclass(frozen=True)
class OverusedWord:
    word: str
    count: int
    per_1000: float


@dataclass
class FileStyle:
    """Métriques de style d'un fichier .tex."""

    file: str
    n_words: int = 0
    n_sentences: int = 0
    avg_sentence_words: float = 0.0
    pct_long_sentences: float = 0.0
    readability: float | None = None  # 0-100, None si trop peu de texte
    overused: list[OverusedWord] = field(default_factory=list)
    repetitions: list[RepetitionHit] = field(default_factory=list)


@dataclass
class StyleReport:
    files: list[FileStyle] = field(default_factory=list)
    n_repetitions_total: int = 0


def _clean_line(line: str) -> str:
    """Texte naturel d'une ligne LaTeX (approximation, positions conservées)."""
    line = _COMMENT_RE.sub(" ", line)
    line = _MATH_RE.sub(" ", line)
    line = _CMD_RE.sub(" ", line)
    return _BRACES_RE.sub(" ", line)


def _syllables(word: str) -> int:
    """Nombre approximatif de syllabes (groupes de voyelles), minimum 1."""
    return max(1, len(_VOWEL_GROUP_RE.findall(word)))


def _readability_fr(n_words: int, n_sentences: int, n_syllables: int) -> float | None:
    """Flesch adapté FR (Kandel & Moles), borné [0, 100]."""
    if n_words < 50 or n_sentences == 0:
        return None  # trop court pour etre significatif
    score = 207 - 1.015 * (n_words / n_sentences) - 73.6 * (n_syllables / n_words)
    return round(min(100.0, max(0.0, score)), 1)


def _analyze_file(path: Path, rel: str) -> FileStyle:
    """Métriques de style d'un fichier (mots localisés ligne à ligne)."""
    try:
        raw_lines = path.read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError) as exc:
        logger.warning("Skip %s : %s", path, exc)
        return FileStyle(file=rel)

    # Mots pleins localises + texte nettoye complet (pour les phrases).
    located: list[tuple[str, int]] = []  # (mot minuscule, ligne 1-based)
    cleaned_lines: list[str] = []
    for i, raw in enumerate(raw_lines, start=1):
        clean = _clean_line(raw)
        cleaned_lines.append(clean)
        for m in WORD_RE.finditer(clean):
            w = m.group(0).lower()
            if len(w) >= _MIN_WORD_LEN and w not in _STOPWORDS_FR:
                located.append((w, i))

    all_words = WORD_RE.findall(" ".join(cleaned_lines))
    n_words = len(all_words)
    sentences = [s for s in _SENTENCE_SPLIT_RE.split(" ".join(cleaned_lines)) if s.strip()]
    sentence_lengths = [len(WORD_RE.findall(s)) for s in sentences]
    sentence_lengths = [n for n in sentence_lengths if n > 0]
    n_sentences = len(sentence_lengths)
    avg = round(sum(sentence_lengths) / n_sentences, 1) if n_sentences else 0.0
    pct_long = (
        round(100 * sum(1 for n in sentence_lengths if n > _LONG_SENTENCE_WORDS) / n_sentences, 1)
        if n_sentences
        else 0.0
    )
    n_syllables = sum(_syllables(w) for w in all_words)

    # Mots surutilises (densite pour ce fichier).
    counts = Counter(w for w, _ in located)
    overused = sorted(
        (
            OverusedWord(word=w, count=c, per_1000=round(1000 * c / n_words, 1))
            for w, c in counts.items()
            if c >= _OVERUSE_MIN_COUNT and n_words > 0 and 1000 * c / n_words >= _OVERUSE_MIN_PER_1000
        ),
        key=lambda o: -o.per_1000,
    )[:15]

    # Repetitions rapprochees : meme mot plein deux fois dans la fenetre.
    repetitions: list[RepetitionHit] = []
    last_pos: dict[str, int] = {}
    seen_keys: set[tuple[str, int]] = set()
    for pos, (w, line) in enumerate(located):
        prev = last_pos.get(w)
        if prev is not None and (pos - prev) <= _REPETITION_WINDOW:
            key = (w, line)
            if key not in seen_keys:
                repetitions.append(RepetitionHit(word=w, file=rel, line=line, distance=pos - prev))
                seen_keys.add(key)
        last_pos[w] = pos

    return FileStyle(
        file=rel,
        n_words=n_words,
        n_sentences=n_sentences,
        avg_sentence_words=avg,
        pct_long_sentences=pct_long,
        readability=_readability_fr(n_words, n_sentences, n_syllables),
        overused=overused,
        repetitions=repetitions[:100],
    )


def analyze_style(root: Path) -> StyleReport:
    """Analyse de style de tous les .tex du projet, fichier par fichier."""
    report = StyleReport()
    for tex in _tex_files(root):
        rel = str(tex.relative_to(root))
        fs = _analyze_file(tex, rel)
        if fs.n_words > 0:
            report.files.append(fs)
    report.n_repetitions_total = sum(len(f.repetitions) for f in report.files)
    report.files.sort(key=lambda f: f.file)
    return report
