"""Vérification orthographique en ligne du texte hors LaTeX (I8b, v0.16).

Complète la vue Correction (session interactive, paragraphe par paragraphe)
par une passe rapide et silencieuse pour l'éditeur : le source d'un fichier
``.tex`` (éventuellement non enregistré) est découpé en paragraphes par
latex-correct, les fragments LaTeX sont masqués par des jetons, un moteur
analyse le texte restant et les positions sont ramenées dans le source.
L'allowlist du livre (``latex-correct.toml``) et les décisions déjà prises
(``.latex-correct/decisions.json``) sont respectées.

Deux moteurs :

- ``languagetool`` (orthographe + grammaire + typographie) : le serveur Java
  de latex-correct, démarré une fois par (langue, picky). Une requête coûte
  ~2 s quelle que soit sa taille, les paragraphes sont donc **groupés en
  blocs** envoyés en parallèle ;
- ``hunspell`` (orthographe seule, quasi instantané) : le binaire système.
  La détection (``hunspell -l``, ~0,1 s pour un chapitre) et les
  suggestions (``hunspell -a``, ~0,1 s **par mot**) sont séparées : les
  suggestions sont calculées pour un petit lot de mots dans la requête, le
  reste en tâche de fond, et mémorisées par mot ; la réponse indique
  ``pending`` pour que l'éditeur repasse les chercher.

Les résultats sont mis en cache par paragraphe : en édition, seul le
paragraphe modifié est réanalysé.
"""

from __future__ import annotations

import atexit
import logging
import re
import shutil
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Protocol

logger = logging.getLogger(__name__)

__all__ = ["ENGINES", "SpellIssue", "SpellResult", "SpellcheckUnavailable", "check_source"]

ENGINES = ("languagetool", "hunspell")

_TOKEN_RE = re.compile(r"__LATEX_TOKEN_(\d+)__")
MAX_SOURCE_CHARS = 400_000
# Arguments optionnels d'une commande sans argument obligatoire
# (\printbibliography[heading=subbibliography]) : latex-correct masque la
# commande mais laisse « [heading=…] » comme du texte → faux positifs.
_OPT_ARGS_RE = re.compile(r"\\[A-Za-z@]+\*?\s*((?:\[[^\]\n]*\]\s*)+)")

# Résultats par paragraphe : en édition, seul le paragraphe modifié est réanalysé.
_CACHE_MAX = 4000
_cache: OrderedDict[tuple[str, str, bool, str], list[Any]] = OrderedDict()
_cache_lock = threading.Lock()

# LanguageTool : taille d'un bloc de paragraphes par requête, et parallélisme.
_LT_CHUNK_CHARS = 6000
_LT_WORKERS = 4
_PARA_SEP = "\n\n"

_HUNSPELL_DICTS = {"fr": "fr_FR", "en": "en_US", "de": "de_DE", "es": "es_ES", "it": "it_IT", "pt": "pt_PT"}


class SpellcheckUnavailable(RuntimeError):
    """Le moteur demandé n'est pas utilisable."""


@dataclass(frozen=True)
class SpellIssue:
    """Une faute probable, positionnée dans le source LaTeX."""

    start: int
    end: int
    original: str
    replacements: list[str]
    message: str
    provider: str
    paragraph: int


@dataclass(frozen=True)
class SpellResult:
    issues: list[SpellIssue] = field(default_factory=list)
    n_paragraphs: int = 0
    language: str = "fr"
    engine: str = "languagetool"
    duration_ms: int = 0
    pending: int = 0
    """Mots dont les suggestions se calculent encore en tâche de fond (hunspell)."""


class _Provider(Protocol):
    name: str

    def check(self, text: str, language: str) -> list[Any]: ...


# ---------------------------------------------------------------------------
# Provider LanguageTool partagé
# ---------------------------------------------------------------------------

_providers: dict[tuple[str, bool], _Provider] = {}
_providers_lock = threading.Lock()


def _close_providers() -> None:
    """Arrête les serveurs LanguageTool (Java) à la sortie du processus.

    Sans cela, chaque bookai qui a vérifié de l'orthographe laisse un
    ``java … languagetool-server`` orphelin (~500 Mo) derrière lui.
    """
    with _providers_lock:
        for prov in _providers.values():
            close = getattr(prov, "close", None)
            if close is not None:
                try:
                    close()
                except Exception:  # noqa: BLE001 - on quitte, rien à faire de plus
                    logger.debug("Arrêt LanguageTool : échec ignoré", exc_info=True)
        _providers.clear()


atexit.register(_close_providers)


def _get_provider(language: str, picky: bool) -> _Provider:
    """Un provider LanguageTool par (langue, picky), sans allowlist : le
    filtrage par allowlist est fait ici, pour ne pas multiplier les serveurs
    Java (un par instance de provider). Le serveur est démarré ici, sous
    verrou : ``_ensure_tool`` n'est pas thread-safe."""
    key = (language, picky)
    with _providers_lock:
        prov = _providers.get(key)
        if prov is None:
            try:
                from latex_correct import LanguageToolProvider
            except ImportError as exc:  # pragma: no cover - dépend de l'environnement
                raise SpellcheckUnavailable(f"latex-correct indisponible : {exc}") from exc
            prov = LanguageToolProvider(language=language, picky=picky)
            _providers[key] = prov
        ensure = getattr(prov, "_ensure_tool", None)
        if ensure is not None:
            try:
                ensure()
            except Exception as exc:  # noqa: BLE001
                raise SpellcheckUnavailable(f"LanguageTool indisponible : {exc}") from exc
        return prov


def _project_config(file_path: Path) -> tuple[str, frozenset[str], Path]:
    """(langue, allowlist, racine des décisions) depuis latex-correct.toml."""
    from latex_correct.config import find_config, load_config

    cfg_path = find_config(file_path)
    cfg = load_config(cfg_path)
    base_dir = cfg_path.parent if cfg_path else file_path.parent
    allowlist = frozenset(cfg.resolve_allowlist(base_dir))
    return cfg.language.default, allowlist, base_dir


# ---------------------------------------------------------------------------
# Cache par paragraphe
# ---------------------------------------------------------------------------


def _cache_get(key: tuple[str, str, bool, str]) -> list[Any] | None:
    with _cache_lock:
        hit = _cache.get(key)
        if hit is not None:
            _cache.move_to_end(key)
        return hit


def _cache_put(key: tuple[str, str, bool, str], value: list[Any]) -> None:
    with _cache_lock:
        _cache[key] = value
        while len(_cache) > _CACHE_MAX:
            _cache.popitem(last=False)


# ---------------------------------------------------------------------------
# Moteur LanguageTool : blocs de paragraphes
# ---------------------------------------------------------------------------


def _chunks(texts: list[tuple[int, str]], max_chars: int) -> list[list[tuple[int, str]]]:
    """Regroupe (index, texte) en blocs d'au plus ``max_chars`` (un texte
    plus long forme un bloc à lui seul)."""
    out: list[list[tuple[int, str]]] = []
    cur: list[tuple[int, str]] = []
    size = 0
    for item in texts:
        n = len(item[1]) + len(_PARA_SEP)
        if cur and size + n > max_chars:
            out.append(cur)
            cur, size = [], 0
        cur.append(item)
        size += n
    if cur:
        out.append(cur)
    return out


def _split_chunk_suggestions(chunk: list[tuple[int, str]], suggestions: list[Any]) -> dict[int, list[Any]]:
    """Réaffecte les suggestions d'un bloc à leurs paragraphes (positions locales).

    Une suggestion qui chevauche la frontière entre deux paragraphes est
    abandonnée : elle porte sur un enchaînement artificiel.
    """
    out: dict[int, list[Any]] = {idx: [] for idx, _ in chunk}
    spans: list[tuple[int, int, int]] = []
    offset = 0
    for idx, text in chunk:
        spans.append((offset, offset + len(text), idx))
        offset += len(text) + len(_PARA_SEP)
    for s in suggestions:
        for a, b, idx in spans:
            if a <= s.start and s.end <= b:
                out[idx].append(replace(s, start=s.start - a, end=s.end - a))
                break
    return out


def _lt_suggestions(todo: list[tuple[int, str]], lang: str, picky: bool) -> dict[int, list[Any]]:
    provider = _get_provider(lang, picky)
    chunks = _chunks(todo, _LT_CHUNK_CHARS)

    def run(chunk: list[tuple[int, str]]) -> dict[int, list[Any]]:
        text = _PARA_SEP.join(t for _, t in chunk)
        return _split_chunk_suggestions(chunk, provider.check(text, lang))

    results: dict[int, list[Any]] = {}
    try:
        with ThreadPoolExecutor(max_workers=_LT_WORKERS) as pool:
            for part in pool.map(run, chunks):
                results.update(part)
    except Exception as exc:  # noqa: BLE001 - serveur LT absent, Java manquant…
        raise SpellcheckUnavailable(f"LanguageTool indisponible : {exc}") from exc
    return results


# ---------------------------------------------------------------------------
# Moteur Hunspell : détection par -l (rapide), suggestions par -a (par mot, lentes)
# ---------------------------------------------------------------------------

_HUNSPELL_WORD_RE = re.compile(r"[^\W\d_][\w'’-]*", re.UNICODE)
_SUGG_BUDGET = 24  # mots dont on calcule les suggestions dans la requête
_SUGG_WORKERS = 4
_detect_cache: OrderedDict[tuple[str, str], list[tuple[int, int, str]]] = OrderedDict()
_sugg_cache: dict[tuple[str, str], list[str]] = {}
_sugg_inflight: set[tuple[str, str]] = set()
_hs_lock = threading.Lock()


_HUNSPELL_DIRS: tuple[Path, ...] = (
    Path("/usr/share/hunspell"),
    Path("/usr/share/myspell"),
    Path("/usr/local/share/hunspell"),
    Path("/opt/homebrew/share/hunspell"),
    Path.home() / "Library" / "Spelling",
    Path("/Library/Spelling"),
)
# macOS : Homebrew ne fournit pas de dictionnaire ; LibreOffice en livre un par
# langue (extensions/dict-fr/fr.aff, dict-en/en_US.aff).
_LIBREOFFICE_EXTENSIONS: tuple[Path, ...] = (
    Path("/Applications/LibreOffice.app/Contents/Resources/extensions"),
    Path.home() / "Applications" / "LibreOffice.app" / "Contents" / "Resources" / "extensions",
)


def _dict_dirs() -> list[Path]:
    dirs = list(_HUNSPELL_DIRS)
    for ext in _LIBREOFFICE_EXTENSIONS:
        if ext.is_dir():
            dirs += sorted(d for d in ext.glob("dict-*") if d.is_dir())
    return dirs


def _locate_dict(*names: str) -> str | None:
    """Chemin (sans extension) du premier dictionnaire .aff + .dic trouvé, ou None."""
    dirs = _dict_dirs()
    for name in names:
        for d in dirs:
            if (d / f"{name}.dic").is_file() and (d / f"{name}.aff").is_file():
                return str(d / name)
    return None


def _hunspell_dict(lang: str) -> str:
    """Dictionnaire(s) hunspell pour la langue : le principal, plus l'anglais
    (``en_US``) s'il est installé — les livres techniques sont truffés de
    termes anglais (Batching, Deadline, Fuzzing…) qui ne sont pas des fautes.

    Chaque dictionnaire est cherché sous son nom régional (``fr_FR``) puis court
    (``fr``, nom de LibreOffice), et passé par son chemin complet ; à défaut, le
    nom seul, que hunspell cherche dans ses propres dossiers."""
    short = lang.split("-")[0].split("_")[0].lower()
    regional = _HUNSPELL_DICTS.get(short, lang)
    main = _locate_dict(regional, short) or regional
    if regional != "en_US":
        english = _locate_dict("en_US", "en")
        if english:
            return f"{main},{english}"
    return main


def _looks_like_identifier(word: str) -> bool:
    """Sigle, code, CamelCase, nom avec chiffres : pas une faute d'orthographe."""
    if any(ch.isdigit() for ch in word) or "_" in word:
        return True
    letters = [ch for ch in word if ch.isalpha()]
    if len(letters) >= 2 and all(ch.isupper() for ch in letters):
        return True
    return any(ch.isupper() for ch in word[1:])


def _hunspell_exe() -> str:
    exe = shutil.which("hunspell")
    if exe is None:
        raise SpellcheckUnavailable("hunspell n'est pas installé (dnf install hunspell hunspell-fr)")
    return exe


def _run_hunspell(args: list[str], stdin: str, dic: str, lang: str) -> str:
    try:
        proc = subprocess.run(
            [_hunspell_exe(), *args, "-d", dic, "-i", "utf-8"],
            input=stdin,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=120,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        raise SpellcheckUnavailable(f"hunspell : {exc}") from exc
    if proc.returncode != 0 or "Can't open affix or dictionary files" in proc.stderr:
        detail = proc.stderr.strip().splitlines()[-1:] or [f"code {proc.returncode}"]
        hint = (
            "installez LibreOffice (dictionnaires inclus) ou copiez fr_FR.aff et fr_FR.dic dans ~/Library/Spelling"
            if sys.platform == "darwin"
            else f"dnf install hunspell-{lang[:2]}"
        )
        raise SpellcheckUnavailable(f"hunspell ({dic}) : {detail[0]} — {hint}")
    return proc.stdout


def parse_hunspell_suggestions(output: str) -> dict[str, list[str]]:
    """Sortie de ``hunspell -a`` (un mot par ligne d'entrée) → mot → suggestions.

    ``& mot n offset: s1, s2`` (inconnu, avec suggestions), ``# mot offset``
    (inconnu, sans suggestion), ``*``/``+``/``-`` (connu).
    """
    out: dict[str, list[str]] = {}
    for raw in output.split("\n"):
        if not raw or raw[0] not in "&#":
            continue
        if raw[0] == "&":
            head, _, tail = raw.partition(":")
            parts = head.split()
            if len(parts) >= 4:
                out[parts[1]] = [r.strip() for r in tail.split(",") if r.strip()][:5]
        else:
            parts = raw.split()
            if len(parts) >= 3:
                out[parts[1]] = []
    return out


def _hunspell_detect(lines: list[str], dic: str, lang: str) -> list[list[tuple[int, int, str]]]:
    """Mots inconnus de chaque ligne : (début, fin, mot), via ``hunspell -l``
    sur les lignes non encore vues."""
    results: list[list[tuple[int, int, str]] | None] = []
    todo: list[int] = []
    with _hs_lock:
        for i, line in enumerate(lines):
            hit = _detect_cache.get((dic, line))
            results.append(hit)
            if hit is None:
                todo.append(i)
    if todo:
        stdin = "".join("^" + lines[i] + "\n" for i in todo)
        # « hunspell -l » rend parfois la ponctuation collée (« fote. ») : on
        # ne garde que le mot.
        unknown: set[str] = set()
        for tok in _run_hunspell(["-l"], stdin, dic, lang).split():
            m = _HUNSPELL_WORD_RE.search(tok)
            if m:
                unknown.add(m.group(0))
        with _hs_lock:
            for i in todo:
                found = [
                    (m.start(), m.end(), m.group(0))
                    for m in _HUNSPELL_WORD_RE.finditer(lines[i])
                    if m.group(0) in unknown and not _looks_like_identifier(m.group(0))
                ]
                _detect_cache[(dic, lines[i])] = found
                results[i] = found
            while len(_detect_cache) > _CACHE_MAX:
                _detect_cache.popitem(last=False)
    return [r if r is not None else [] for r in results]


def _suggest_words(words: list[str], dic: str, lang: str) -> None:
    """Calcule et mémorise les suggestions de ``words`` (processus en parallèle)."""
    if not words:
        return
    groups = [words[i::_SUGG_WORKERS] for i in range(min(_SUGG_WORKERS, len(words)))]

    def run(group: list[str]) -> dict[str, list[str]]:
        return parse_hunspell_suggestions(_run_hunspell(["-a"], "".join("^" + w + "\n" for w in group), dic, lang))

    try:
        with ThreadPoolExecutor(max_workers=_SUGG_WORKERS) as pool:
            parts = list(pool.map(run, groups))
    finally:
        with _hs_lock:
            for w in words:
                _sugg_inflight.discard((dic, w))
    with _hs_lock:
        for part in parts:
            for w, reps in part.items():
                _sugg_cache[(dic, w)] = reps
        for w in words:  # mot jugé correct en isolation : pas de suggestion
            _sugg_cache.setdefault((dic, w), [])


def _hunspell_suggestions(todo: list[tuple[int, str]], lang: str) -> tuple[dict[int, list[Any]], int]:
    """(suggestions par paragraphe, nombre de mots dont les suggestions sont en attente)."""
    from latex_correct import Suggestion

    dic = _hunspell_dict(lang)
    lines = [t.replace("\n", " ").replace("\r", " ") for _, t in todo]
    detected = _hunspell_detect(lines, dic, lang)

    # Suggestions : celles en cache tout de suite, un lot dans la requête, le reste en fond.
    words: list[str] = []
    seen: set[str] = set()
    for found in detected:
        for _, _, w in found:
            if w not in seen:
                seen.add(w)
                words.append(w)
    with _hs_lock:
        missing = [w for w in words if (dic, w) not in _sugg_cache and (dic, w) not in _sugg_inflight]
        now, later = missing[:_SUGG_BUDGET], missing[_SUGG_BUDGET:]
        for w in now + later:
            _sugg_inflight.add((dic, w))
    if now:
        _suggest_words(now, dic, lang)
    if later:
        threading.Thread(target=_suggest_words, args=(later, dic, lang), daemon=True).start()

    with _hs_lock:
        pending = sum(1 for w in words if (dic, w) not in _sugg_cache)
        out: dict[int, list[Any]] = {}
        for (idx, _), found in zip(todo, detected, strict=True):
            out[idx] = [
                Suggestion(
                    start=a,
                    end=b,
                    original=w,
                    replacements=_sugg_cache.get((dic, w), []),
                    message="Mot inconnu du dictionnaire",
                    provider="hunspell",
                    confidence=None,
                )
                for a, b, w in found
            ]
    return out, pending


# ---------------------------------------------------------------------------
# Positions : texte protégé → source
# ---------------------------------------------------------------------------


def _protected_to_source_offsets(protected: str, fragments: dict[int, str]) -> list[tuple[int, int]]:
    """Points de rupture (position dans le texte protégé, décalage cumulé vers
    le source) : chaque jeton est plus court ou plus long que le fragment
    LaTeX qu'il remplace."""
    breakpoints: list[tuple[int, int]] = []
    delta = 0
    for m in _TOKEN_RE.finditer(protected):
        fragment = fragments.get(int(m.group(1)), "")
        delta += len(fragment) - (m.end() - m.start())
        breakpoints.append((m.end(), delta))
    return breakpoints


def _to_source(pos: int, breakpoints: list[tuple[int, int]]) -> int:
    delta = 0
    for bp_pos, bp_delta in breakpoints:
        if bp_pos <= pos:
            delta = bp_delta
        else:
            break
    return pos + delta


def _optional_arg_spans(source: str) -> list[tuple[int, int]]:
    """Intervalles (positions absolues) des « [...] » collés à une commande.

    Calculé sur le source entier : un paragraphe de latex-correct peut
    commencer juste après la commande, sur le « [ ».
    """
    return [(m.start(1), m.end(1)) for m in _OPT_ARGS_RE.finditer(source)]


def _locate(source_slice: str, estimate: int, original: str) -> int | None:
    """Position de ``original`` dans la tranche, à partir de l'estimation."""
    if source_slice.startswith(original, estimate):
        return estimate
    lo = max(0, estimate - 80)
    idx = source_slice.find(original, lo)
    if idx >= 0 and idx <= estimate + 80:
        return idx
    return None


# ---------------------------------------------------------------------------
# Analyse
# ---------------------------------------------------------------------------


def _suggestions(
    paragraphs: list[tuple[int, str]], engine: str, lang: str, picky: bool
) -> tuple[dict[int, list[Any]], int]:
    """(suggestions par paragraphe : index → liste, mots en attente de suggestions)."""
    if engine == "hunspell":
        # Hunspell gère ses propres caches (détection par ligne, suggestions par mot).
        return _hunspell_suggestions(paragraphs, lang)
    results: dict[int, list[Any]] = {}
    todo: list[tuple[int, str]] = []
    for idx, text in paragraphs:
        hit = _cache_get((engine, lang, picky, text))
        if hit is not None:
            results[idx] = hit
        else:
            todo.append((idx, text))
    if todo:
        fresh = _lt_suggestions(todo, lang, picky)
        for idx, text in todo:
            got = fresh.get(idx, [])
            _cache_put((engine, lang, picky, text), got)
            results[idx] = got
    return results, 0


def check_source(
    source: str,
    file_path: Path,
    *,
    engine: str = "languagetool",
    picky: bool = False,
    language: str | None = None,
) -> SpellResult:
    """Analyse ``source`` (contenu de ``file_path``, enregistré ou non).

    ``file_path`` sert à retrouver la configuration du livre (allowlist,
    langue) et les décisions mémorisées ; il peut ne pas exister encore.
    """
    if engine not in ENGINES:
        raise ValueError(f"Moteur inconnu : {engine} (attendus : {', '.join(ENGINES)})")
    if len(source) > MAX_SOURCE_CHARS:
        raise ValueError(f"Fichier trop long pour la vérification en ligne ({len(source)} caractères)")
    t0 = time.perf_counter()
    try:
        from latex_correct import DecisionLog, PylatexencVisitor, collect_paragraphs
    except ImportError as exc:  # pragma: no cover - dépend de l'environnement
        raise SpellcheckUnavailable(f"latex-correct indisponible : {exc}") from exc

    lang, allowlist, base_dir = _project_config(file_path)
    if language:
        lang = language
    decisions = DecisionLog.load(base_dir)
    allow = set(allowlist) | set(decisions.accepted_terms)

    root = PylatexencVisitor().parse(source)
    paragraphs = collect_paragraphs(root, source)
    todo = [(idx, para.protected_text) for idx, para in enumerate(paragraphs) if para.protected_text.strip()]
    per_paragraph, pending = _suggestions(todo, engine, lang, picky)

    issues: list[SpellIssue] = []
    opt_spans = _optional_arg_spans(source)
    for idx, para in enumerate(paragraphs):
        suggestions = per_paragraph.get(idx)
        if not suggestions:
            continue
        protected = para.protected_text
        breakpoints = _protected_to_source_offsets(protected, para.token_map.fragments)
        for s in suggestions:
            if s.original in allow or _looks_like_identifier(s.original):
                continue
            replacements = [
                r for r in s.replacements if not decisions.is_ignored(para.source_slice, s.original, r, s.provider)
            ]
            if s.replacements and not replacements:
                continue
            local = _locate(para.source_slice, _to_source(s.start, breakpoints), s.original)
            if local is None:
                logger.debug("Suggestion non localisée dans le source : %r", s.original)
                continue
            start = para.start + local
            if any(a <= start < b for a, b in opt_spans):
                continue
            issues.append(
                SpellIssue(
                    start=start,
                    end=start + len(s.original),
                    original=s.original,
                    replacements=replacements[:5],
                    message=s.message,
                    provider=s.provider,
                    paragraph=idx,
                )
            )

    issues.sort(key=lambda i: i.start)
    return SpellResult(
        issues=issues,
        n_paragraphs=len(paragraphs),
        language=lang,
        engine=engine,
        duration_ms=int((time.perf_counter() - t0) * 1000),
        pending=pending,
    )
