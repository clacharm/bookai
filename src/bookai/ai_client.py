"""Un appel à un modèle de langage (Anthropic, OpenAI, API compatible, Ollama) avec un profil des Réglages IA.

Partagé par la révision IA (``ai_review``) et la traduction (``translation``) :
un seul appel, sans relance implicite ; la clé et le corps des réponses du
fournisseur n'apparaissent jamais dans les messages d'erreur.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx

from bookai.ai_settings import DEFAULT_BASE_URLS, AIProfile

ANTHROPIC_VERSION = "2023-06-01"


@dataclass
class ChatReply:
    text: str
    complete: bool
    refused: bool = False
    usage: dict[str, Any] = field(default_factory=dict)


def chat(
    profile: AIProfile,
    key: str,
    system: str,
    messages: Sequence[dict[str, str]],
    *,
    json_mode: bool = False,
    max_tokens: int | None = None,
    timeout: float = 600,
) -> ChatReply:
    """``messages`` : alternance user/assistant, sans le message système."""
    limit = max_tokens or profile.max_output_tokens
    headers = {"Content-Type": "application/json"}
    body: dict[str, Any] = {"model": profile.model}
    msgs = list(messages)
    if profile.provider == "anthropic":
        url = (profile.base_url or DEFAULT_BASE_URLS["anthropic"]).rstrip("/") + "/v1/messages"
        headers.update({"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION})
        body.update(system=system, messages=msgs, max_tokens=limit)
    elif profile.provider == "openai":
        url = (profile.base_url or DEFAULT_BASE_URLS["openai"]).rstrip("/") + "/responses"
        headers["Authorization"] = f"Bearer {key}"
        body.update(
            instructions=system,
            input=msgs[0]["content"] if len(msgs) == 1 else msgs,
            max_output_tokens=limit,
            store=False,
        )
    elif profile.provider == "compatible":
        if not profile.base_url:
            raise ValueError("Adresse de l'API compatible manquante")
        url = profile.base_url.rstrip("/") + "/chat/completions"
        headers["Authorization"] = f"Bearer {key}"
        body.update(messages=[{"role": "system", "content": system}, *msgs], max_tokens=limit, stream=False)
    else:
        url = (profile.base_url or DEFAULT_BASE_URLS["ollama"]).rstrip("/") + "/api/chat"
        body.update(
            messages=[{"role": "system", "content": system}, *msgs],
            stream=False,
            options={"num_predict": limit, "num_ctx": profile.context_tokens},
        )
        if json_mode:
            body["format"] = "json"
    try:
        with httpx.Client(timeout=httpx.Timeout(timeout, connect=10), follow_redirects=False) as client:
            response = client.post(url, headers=headers, json=body)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as exc:
        # Ne pas renvoyer de corps fournisseur contenant potentiellement la clé/le prompt.
        raise ValueError(f"L'API a refusé la demande (HTTP {exc.response.status_code})") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise ValueError("API injoignable, délai dépassé ou réponse illisible") from exc
    try:
        usage = data.get("usage", {}) or {}
        refused = False
        if profile.provider == "anthropic":
            stop = data.get("stop_reason")
            complete, refused = stop == "end_turn", stop == "refusal"
            text = "".join(b["text"] for b in data["content"] if b["type"] == "text")
        elif profile.provider == "openai":
            complete = data.get("status") == "completed"
            refused = (data.get("incomplete_details") or {}).get("reason") == "content_filter"
            text = "".join(
                b["text"] for item in data["output"] for b in item.get("content", []) if b["type"] == "output_text"
            )
        elif profile.provider == "compatible":
            finish = data["choices"][0].get("finish_reason")
            complete, refused = finish == "stop", finish == "content_filter"
            text = data["choices"][0]["message"]["content"] or ""
        else:
            complete = data.get("done") is True and data.get("done_reason") == "stop"
            text = data["message"]["content"]
            usage = {"input_tokens": data.get("prompt_eval_count", 0), "output_tokens": data.get("eval_count", 0)}
    except (KeyError, TypeError, IndexError, AttributeError) as exc:
        raise ValueError("Réponse du fournisseur illisible") from exc
    return ChatReply(text=text, complete=complete, refused=refused, usage=usage)
