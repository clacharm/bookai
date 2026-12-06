"""Traduction par lots : estimation avant envoi, appel du modèle, contrôle des codes, sauvegarde après chaque lot.

Une traduction interrompue reprend où elle s'est arrêtée : seules les unités
sans traduction (ou marquées « à revoir ») sont envoyées. Rien n'est envoyé à
un modèle payant sans estimation préalable et plafond en dollars.
"""

from __future__ import annotations

import datetime as dt
import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from bookai import ai_client
from bookai.ai_settings import AIProfile
from bookai.translation.units import Unit, check, clean_model_text, latex_problems, restore, units_of
from bookai.translation.workspace import LANGUAGE_NAMES, TranslationError, Workspace

BATCH_WORDS = 1200
BATCH_CHARS = 14000
CHARS_PER_TOKEN = 3.0  # LaTeX et codes : volontairement pessimiste
OUTPUT_RATIO = 1.3  # le français est plus long que l'anglais, les codes reviennent tous
OVERHEAD_TOKENS = 400
NUMBERED = re.compile(r"^\[\[(\d+)\]\][ \t]*(.*?)(?=^\[\[\d+\]\]|\Z)", re.DOTALL | re.MULTILINE)

SYSTEM = """Tu es traducteur technique de {src} vers {dst}. Tu traduis un livre technique écrit en LaTeX pour un \
lecteur spécialiste : la traduction doit se lire comme un livre écrit directement en {dst}, exacte et sans rien omettre.

- Le balisage LaTeX a été remplacé par des codes : <x1/> est un élément opaque (commande, référence, formule, \
code, URL) ; <g2>…</g2> entoure un texte à traduire (mise en valeur, note de bas de page, titre, lien). Recopie chaque \
code exactement une fois ; tu peux le déplacer pour suivre la grammaire de la phrase traduite, les paires <gN>…</gN> \
restant bien imbriquées. N'ajoute aucun code, aucune balise, aucun LaTeX.
- Ne traduis pas les noms de commandes, de fichiers, de fonctions, les extraits de code ni les sigles ; garde les \
nombres et les unités.
- Ordre de priorité : 1) le glossaire ; 2) la fiche de style ; 3) ton propre choix, cohérent d'un paragraphe à l'autre.
- Les paragraphes sont numérotés [[1]], [[2]]… Réponds uniquement par la traduction de chacun, précédée de son \
numéro, dans le même ordre, sans commentaire."""

ONE_SYSTEM_EXTRA = """
L'auteur demande de retraduire un seul paragraphe avec une consigne. Réponds uniquement par [[1]] suivi de la \
nouvelle traduction."""


def language_name(code: str) -> str:
    return LANGUAGE_NAMES.get(code.split("-")[0], code)


@dataclass
class Todo:
    file: str
    unit: Unit


@dataclass
class Batch:
    items: list[Todo]

    @property
    def chars(self) -> int:
        return sum(len(t.unit.masked) for t in self.items)

    @property
    def words(self) -> int:
        return sum(t.unit.words for t in self.items)


@dataclass
class Estimate:
    units: int
    words: int
    batches: int
    input_tokens: int
    output_tokens: int
    usd: float
    local: bool
    files: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


@dataclass
class RunResult:
    """Avancement puis bilan d'une exécution (aussi enregistré dans ``derniere-execution.json``)."""

    translated: int = 0
    invalid: int = 0
    missing: int = 0
    usd: float = 0.0
    batches: int = 0
    stopped: str = ""
    refusals: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    state: str = "en cours"  # en cours | terminé | arrêté | erreur
    started: str = field(default_factory=lambda: dt.datetime.now().isoformat(timespec="seconds"))
    ended: str = ""
    lang: str = ""
    files: list[str] | None = None
    model: str = ""  # modèle demandé
    current_model: str = ""
    batch: int = 0  # lot en cours
    total_batches: int = 0
    events: list[dict[str, Any]] = field(default_factory=list)  # un par lot : qui l'a traduit, refus
    tally: dict[str, int] = field(default_factory=dict)  # paragraphes traduits par modèle
    error: str = ""

    @property
    def models(self) -> list[str]:
        return sorted(self.tally, key=lambda m: -self.tally[m])

    def to_dict(self) -> dict[str, Any]:
        data = {
            k: (list(v) if isinstance(v, list) else dict(v) if isinstance(v, dict) else v)
            for k, v in self.__dict__.items()
        }
        data["models"] = self.models
        return data


def todo(ws: Workspace, files: list[str] | None = None, *, redo_review: bool = True) -> list[Todo]:
    """Unités sans traduction (et « à revoir ») des fichiers demandés, dans l'ordre du livre."""
    out: list[Todo] = []
    for rel in files or ws.tex_files():
        path = ws.check_file(rel)
        done = ws.load_units(rel)
        for unit in units_of(path.read_text(encoding="utf-8")):
            entry = done.get(unit.key)
            if entry is None or (redo_review and entry.get("status") == "a-revoir"):
                out.append(Todo(rel, unit))
    return out


def batches(items: list[Todo]) -> list[Batch]:
    result: list[Batch] = []
    current: list[Todo] = []
    words = chars = 0
    for item in items:
        if current and (words + item.unit.words > BATCH_WORDS or chars + len(item.unit.masked) > BATCH_CHARS):
            result.append(Batch(current))
            current, words, chars = [], 0, 0
        current.append(item)
        words += item.unit.words
        chars += len(item.unit.masked)
    if current:
        result.append(Batch(current))
    return result


def system_prompt(ws: Workspace) -> str:
    return SYSTEM.format(src=language_name(ws.source_lang), dst=language_name(ws.lang))


def request_text(ws: Workspace, batch: Batch, instruction: str = "") -> str:
    joined = "\n".join(t.unit.masked for t in batch.items)
    parts = [f"Livre : {ws.config.project.name}"]
    glossary = ws.glossary().prompt(joined)
    if glossary:
        parts.append("Glossaire :\n" + glossary)
    style = ws.style()
    if style:
        parts.append("Fiche de style :\n" + "\n".join(f"- {line}" for line in style))
    if instruction:
        parts.append("Consigne de l'auteur pour ce paragraphe :\n" + instruction)
    parts.append(
        "Paragraphes à traduire :\n" + "\n\n".join(f"[[{i}]] {t.unit.masked}" for i, t in enumerate(batch.items, 1))
    )
    return "\n\n".join(parts)


def _tokens(text: str) -> int:
    return math.ceil(len(text.encode("utf-8")) / CHARS_PER_TOKEN)


def _price(profile: AIProfile, inp: int, out: int) -> float:
    local = profile.provider == "ollama"
    if not local and (profile.input_price is None or profile.output_price is None):
        raise TranslationError("Renseignez les tarifs entrée/sortie de ce modèle dans Réglages → IA")
    return 0.0 if local else round((inp * (profile.input_price or 0) + out * (profile.output_price or 0)) / 1e6, 6)


def batch_cost(ws: Workspace, profile: AIProfile, batch: Batch, system: str) -> tuple[int, int, float]:
    inp = _tokens(system) + _tokens(request_text(ws, batch)) + OVERHEAD_TOKENS
    out = math.ceil(_tokens("\n".join(t.unit.masked for t in batch.items)) * OUTPUT_RATIO) + 10 * len(batch.items)
    return inp, out, _price(profile, inp, out)


def estimate(ws: Workspace, profile: AIProfile, files: list[str] | None = None) -> Estimate:
    items = todo(ws, files)
    system = system_prompt(ws)
    total_in = total_out = 0
    usd = 0.0
    groups = batches(items)
    for batch in groups:
        inp, out, cost = batch_cost(ws, profile, batch, system)
        if out > profile.max_output_tokens:
            raise TranslationError(
                f"Un lot demande environ {out} tokens de sortie, au-delà de la limite du profil "
                f"({profile.max_output_tokens}) : augmentez-la dans Réglages → IA"
            )
        total_in, total_out, usd = total_in + inp, total_out + out, usd + cost
    return Estimate(
        units=len(items),
        words=sum(t.unit.words for t in items),
        batches=len(groups),
        input_tokens=total_in,
        output_tokens=total_out,
        usd=round(usd, 4),
        local=profile.provider == "ollama",
        files=sorted({t.file for t in items}, key=[t.file for t in items].index),
    )


def parse_answer(text: str, count: int) -> dict[int, str]:
    found: dict[int, str] = {}
    for m in NUMBERED.finditer(text.strip()):
        n = int(m.group(1))
        if 1 <= n <= count and n not in found:
            found[n] = m.group(2).strip()
    return found


def _actual_cost(profile: AIProfile, usage: dict[str, Any], fallback: float) -> float:
    inp, out = usage.get("input_tokens"), usage.get("output_tokens")
    if not isinstance(inp, int) or not isinstance(out, int):
        inp, out = usage.get("prompt_tokens"), usage.get("completion_tokens")
    if isinstance(inp, int) and isinstance(out, int):
        return _price(profile, inp, out)
    return fallback


Caller = Callable[[AIProfile, str, str, list[dict[str, str]]], ai_client.ChatReply]


def _default_caller(profile: AIProfile, key: str, system: str, messages: list[dict[str, str]]) -> ai_client.ChatReply:
    return ai_client.chat(profile, key, system, messages)


def _label(profile: AIProfile) -> str:
    from bookai.translation.catalog import claude_label

    label = claude_label(profile.model)
    return label if label != profile.model else f"{profile.label} ({profile.model})"


def _accept(text: str, unit: Unit) -> tuple[str, list[str]]:
    """Texte du modèle → LaTeX : nettoyage (entités, caractères spéciaux), codes vérifiés et restaurés,
    puis contrôle du LaTeX obtenu. Renvoie (LaTeX, problèmes) ; LaTeX inutilisable si problèmes."""
    cleaned = clean_model_text(text)
    problems = check(cleaned, unit.codes, unit.strict)
    latex = restore(cleaned, unit.codes)
    return latex, problems or latex_problems(latex, unit.source)


def run(
    ws: Workspace,
    chain: list[tuple[AIProfile, str]],
    *,
    files: list[str] | None = None,
    max_usd: float,
    log: Callable[[str], None] = lambda _m: None,
    caller: Caller = _default_caller,
    should_stop: Callable[[], bool] = lambda: False,
    on_progress: Callable[[RunResult], None] = lambda _r: None,
) -> RunResult:
    """Traduit les unités restantes, lot par lot ; ``chain`` : profil principal puis profils de repli (refus).

    Un paragraphe dont la traduction casserait le LaTeX est gardé « à revoir », avec la proposition et la
    raison, jamais écrit tel quel. Le bilan est enregistré dans ``derniere-execution.json``."""
    if not chain:
        raise TranslationError("Aucun modèle choisi")
    ws.ensure()
    system = system_prompt(ws)
    groups = batches(todo(ws, files))
    result = RunResult(lang=ws.lang, files=files, model=chain[0][0].model, total_batches=len(groups))
    on_progress(result)
    try:
        for number, batch in enumerate(groups, 1):
            if should_stop():
                result.stopped = "arrêt demandé"
                break
            profile, key = chain[0]
            _inp, _out, cost = batch_cost(ws, profile, batch, system)
            if result.usd + cost > max_usd + 1e-9:
                result.stopped = f"plafond de {max_usd:.2f} $ atteint"
                break
            result.batch = number
            user = request_text(ws, batch)
            reply: ai_client.ChatReply | None = None
            used = profile
            batch_usd = 0.0
            refused_by: list[str] = []
            for used, key in chain:
                result.current_model = used.model
                on_progress(result)
                try:
                    reply = caller(used, key, system, [{"role": "user", "content": user}])
                except ValueError as exc:
                    raise TranslationError(str(exc)) from exc
                spent = _actual_cost(used, reply.usage, batch_cost(ws, used, batch, system)[2])
                result.usd = round(result.usd + spent, 6)
                batch_usd += spent
                if not reply.refused:
                    break
                refused_by.append(_label(used))
                result.refusals.append(f"{used.label} a refusé le lot {number}")
                log(f"{_label(used)} a refusé le lot {number} : essai du modèle suivant")
                reply = None
            result.batches += 1
            if reply is None:
                result.missing += len(batch.items)
                result.events.append(
                    {"lot": number, "model": None, "refused_by": refused_by, "translated": 0,
                     "text": f"lot {number} : refusé par {', '.join(refused_by)} → non traduit"}
                )  # fmt: skip
                ws.log_batch(_entry(number, used, batch, {}, "refusé", batch_usd))
                on_progress(result)
                continue
            answers = parse_answer(reply.text, len(batch.items))
            if not reply.complete and answers:
                answers.pop(max(answers))  # réponse coupée : le dernier paragraphe est peut-être tronqué
            per_file: dict[str, dict[str, dict[str, Any]]] = {}
            now = dt.datetime.now().isoformat(timespec="seconds")
            ok = 0
            for i, item in enumerate(batch.items, 1):
                text = answers.get(i)
                if text is None:
                    result.missing += 1
                    continue
                latex, problems = _accept(text, item.unit)
                units = per_file.setdefault(item.file, ws.load_units(item.file))
                if problems:
                    result.invalid += 1
                    result.problems.append(f"{item.file} : {problems[0]}")
                    units[item.unit.key] = {
                        "latex": None,
                        "proposal": latex,
                        "reason": problems[0],
                        "status": "a-revoir",
                        "model": used.model,
                        "date": now,
                    }
                    continue
                units[item.unit.key] = {"latex": latex, "status": "ia", "model": used.model, "date": now}
                ok += 1
            for rel, units in per_file.items():
                ws.save_units(rel, units)
            result.translated += ok
            if ok:
                result.tally[used.model] = result.tally.get(used.model, 0) + ok
            text_event = f"lot {number} : " + (
                f"refusé par {', '.join(refused_by)} → traduit par {_label(used)}"
                if refused_by
                else f"traduit par {_label(used)}"
            )
            result.events.append(
                {"lot": number, "model": used.model, "refused_by": refused_by, "translated": ok, "text": text_event}
            )
            ws.log_batch(_entry(number, used, batch, reply.usage, "ok" if reply.complete else "incomplet", batch_usd))
            log(f"lot {number} : {len(answers)}/{len(batch.items)} paragraphes, {result.usd:.4f} $ cumulés")
            on_progress(result)
    except Exception as exc:
        result.state, result.error = "erreur", str(exc)
        _finish(ws, result, on_progress)
        raise
    result.state = "arrêté" if result.stopped else "terminé"
    _finish(ws, result, on_progress)
    return result


def _finish(ws: Workspace, result: RunResult, on_progress: Callable[[RunResult], None]) -> None:
    result.ended = dt.datetime.now().isoformat(timespec="seconds")
    result.current_model = ""
    ws.save_last_run(result.to_dict())
    on_progress(result)


def _entry(number: int, profile: AIProfile, batch: Batch, usage: Any, status: str, usd: float) -> dict[str, Any]:
    return {
        "date": dt.datetime.now().isoformat(timespec="seconds"),
        "lot": number,
        "profile": profile.id,
        "model": profile.model,
        "units": len(batch.items),
        "usage": usage or {},
        "status": status,
        "usd": round(usd, 6),
    }


def retranslate(
    ws: Workspace,
    profile: AIProfile,
    key: str,
    rel: str,
    unit_key: str,
    instruction: str,
    caller: Caller = _default_caller,
) -> dict[str, Any]:
    """Une seule unité, avec une consigne de l'auteur ; la traduction proposée n'est pas enregistrée."""
    path = ws.check_file(rel)
    unit = next((u for u in units_of(path.read_text(encoding="utf-8")) if u.key == unit_key), None)
    if unit is None:
        raise TranslationError("Paragraphe introuvable (la source a changé ?)")
    batch = Batch([Todo(rel, unit)])
    system = system_prompt(ws) + ONE_SYSTEM_EXTRA
    previous = ws.load_units(rel).get(unit_key, {}).get("latex", "")
    extra = f"\n\nTraduction actuelle (LaTeX) :\n{previous}" if previous else ""
    try:
        reply = caller(
            profile, key, system, [{"role": "user", "content": request_text(ws, batch, instruction) + extra}]
        )
    except ValueError as exc:
        raise TranslationError(str(exc)) from exc
    if reply.refused:
        raise TranslationError(f"{profile.label} a refusé ce paragraphe : essayez un autre modèle")
    text = parse_answer(reply.text, 1).get(1, reply.text.strip())
    latex, problems = _accept(text, unit)
    if problems:
        raise TranslationError("Traduction rejetée : " + "; ".join(problems[:3]))
    return {"latex": latex, "usage": reply.usage, "model": profile.model}


def estimate_one(ws: Workspace, profile: AIProfile, rel: str, unit_key: str, instruction: str) -> dict[str, Any]:
    path = ws.check_file(rel)
    unit = next((u for u in units_of(path.read_text(encoding="utf-8")) if u.key == unit_key), None)
    if unit is None:
        raise TranslationError("Paragraphe introuvable (la source a changé ?)")
    batch = Batch([Todo(rel, unit)])
    inp = (
        _tokens(system_prompt(ws) + ONE_SYSTEM_EXTRA) + _tokens(request_text(ws, batch, instruction)) + OVERHEAD_TOKENS
    )
    out = math.ceil(_tokens(unit.masked) * OUTPUT_RATIO) + 20
    return {
        "input_tokens": inp,
        "output_tokens": out,
        "usd": _price(profile, inp, out),
        "local": profile.provider == "ollama",
    }
