"""Révision d'une source à partir de ses notes, sans outil ni écriture par le LLM."""

from __future__ import annotations

import difflib
import json
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx  # noqa: F401  (les tests remplacent ai_review.httpx.Client)

from bookai import ai_client
from bookai.ai_settings import AIProfile

SYSTEM = """Tu révises un fichier LaTeX d'un livre selon les notes de lecture de son auteur.
Le JSON utilisateur contient la source cible, les notes, la liste numérotée des consignes encore à traiter
(« items ») et éventuellement des sources de contexte en lecture seule.
Traite seulement les demandes des notes. Préserve le reste, les commandes, labels, références et structure LaTeX.
Ne supprime aucun passage pour raccourcir la réponse. Renvoie le fichier cible ENTIER corrigé.
Ne prétends pas avoir lu d'autres fichiers du répertoire ou compilé le résultat. Tu n'as aucun accès au disque.
Réponds uniquement par un objet JSON :
{"content": "source LaTeX complète", "summary": "réponse à l'auteur", "handled": [numéros des consignes traitées]}.
« summary » s'adresse à l'auteur, en français : pour chaque consigne, ce que tu as fait
(ou pourquoi tu ne l'as pas fait), puis tes réserves. « handled » ne liste que les consignes entièrement traitées.
L'auteur peut ensuite te répondre pour demander autre chose : renvoie alors le fichier ENTIER à jour,
dans le même format.
"""


@dataclass
class AIReply:
    """Réponse validée du modèle ; ``raw`` est le texte renvoyé, rejoué dans les relances."""

    content: str
    summary: str
    usage: dict[str, Any]
    handled: list[int] = field(default_factory=list)
    raw: str = ""


def prompt(source: str, path: str, notes: str, context: dict[str, str], project: str, items: Sequence[str] = ()) -> str:
    return json.dumps(
        {
            "project": project,
            "target": path,
            "source": source,
            "notes": notes,
            "items": [{"n": n, "text": t} for n, t in enumerate(items, 1)],
            "readonly_context": context,
        },
        ensure_ascii=False,
    )


def conversation(user: str, history: Sequence[tuple[str, str]]) -> list[dict[str, str]]:
    """Messages user/assistant : la demande, puis chaque (réponse du modèle, relance de l'auteur)."""
    messages = [{"role": "user", "content": user}]
    for answer, followup in history:
        messages += [{"role": "assistant", "content": answer}, {"role": "user", "content": followup}]
    return messages


def estimate(profile: AIProfile, user: str) -> dict[str, Any]:
    # Heuristique UTF-8 volontairement large ; ce n'est pas un décompte fournisseur.
    tokens = math.ceil(len((SYSTEM + user).encode()) / 3) + 128
    if tokens + profile.max_output_tokens > profile.context_tokens:
        raise ValueError("Le contenu dépasse le contexte configuré : retirez des fichiers ou augmentez le contexte")
    local = profile.provider == "ollama"
    if not local and (profile.input_price is None or profile.output_price is None):
        raise ValueError("Renseignez les tarifs entrée/sortie de ce modèle dans les réglages IA")
    return {
        "input_tokens": tokens,
        "max_output_tokens": profile.max_output_tokens,
        "estimated_usd": 0
        if local
        else round(
            (tokens * (profile.input_price or 0) + profile.max_output_tokens * (profile.output_price or 0)) / 1e6, 6
        ),
        "local": local,
    }


def ask(profile: AIProfile, key: str, user: str, history: Sequence[tuple[str, str]] = ()) -> AIReply:
    """Un seul appel sans retry implicite ; rejette les réponses incomplètes.

    ``history`` : relances, chacune (réponse précédente du modèle, message de l'auteur)."""
    reply = ai_client.chat(profile, key, SYSTEM, conversation(user, history), json_mode=True)
    if not reply.complete:
        raise ValueError("Réponse incomplète ou refusée : aucune modification proposée. Augmentez la limite de sortie.")
    text = reply.text
    try:
        if text.strip().startswith("```"):
            text = "\n".join(text.strip().splitlines()[1:-1])
        result = json.loads(text)
        content, summary = result["content"], result["summary"]
        if not isinstance(content, str) or not content.strip() or not isinstance(summary, str):
            raise ValueError("La réponse doit contenir une source complète et un résumé")
        handled = sorted({n for n in result.get("handled") or [] if isinstance(n, int) and n > 0})
        return AIReply(content=content, summary=summary, usage=reply.usage, handled=handled, raw=text)
    except (KeyError, TypeError, IndexError, json.JSONDecodeError) as exc:
        raise ValueError("Réponse IA invalide : JSON attendu avec content et summary") from exc


def diff(path: str, original: str, proposed: str) -> str:
    return "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            proposed.splitlines(keepends=True),
            fromfile=f"original/{path}",
            tofile=f"proposition/{path}",
        )
    )
