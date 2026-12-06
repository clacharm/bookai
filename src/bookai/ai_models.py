"""Modèles proposés par un fournisseur IA, pour pré-remplir un profil (Réglages → IA).

Chaque fournisseur est interrogé à l'adresse du profil (ou à son adresse par
défaut) avec la clé du profil :

* Anthropic : ``GET /v1/models`` (paginé) donne l'identifiant, le nom affiché,
  la fenêtre de contexte (``max_input_tokens``) et la sortie maximale
  (``max_tokens``) ;
* OpenAI et API compatibles : ``GET {adresse}/models`` ne donne que les
  identifiants (les modèles d'images, de voix et d'embeddings sont écartés pour
  OpenAI) ;
* Ollama : ``GET /api/tags``, les modèles installés.

Aucune API ne publie ses tarifs : ceux de Claude viennent du barème public
ci-dessous, daté, à mettre à jour à la main et toujours modifiable dans le
profil. La clé n'apparaît jamais dans les messages d'erreur.
"""

from __future__ import annotations

import re
from typing import Any

import httpx
from pydantic import BaseModel

from bookai.ai_settings import DEFAULT_BASE_URLS

# Barème public Anthropic, en dollars par million de tokens (entrée, sortie).
ANTHROPIC_PRICES_DATE = "2026-11-03"
ANTHROPIC_PRICES: dict[str, tuple[float, float]] = {
    "claude-fable-5-2": (8.0, 40.0),
    "claude-mythos-5-2": (8.0, 40.0),
    "claude-fable-5-1": (10.0, 50.0),
    "claude-mythos-5-1": (10.0, 50.0),
    "claude-fable-5": (10.0, 50.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-opus-4-8": (5.0, 25.0),
    "claude-opus-4-7": (5.0, 25.0),
    "claude-opus-4-6": (5.0, 25.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-5-5": (0.10, 0.50),  # requêtes jusqu'à 100 K tokens d'entrée
    "claude-haiku-4-5": (1.0, 5.0),
}
ANTHROPIC_VERSION = "2023-06-01"

# Modèles OpenAI qui ne servent pas à réviser du texte.
_OPENAI_NOT_TEXT = re.compile(
    r"embedding|tts|whisper|dall-e|davinci|babbage|moderation|image|sora|transcribe|realtime|audio|search"
)

# Remplacé dans les tests par un httpx.MockTransport.
_TRANSPORT: httpx.BaseTransport | None = None


class ModelListError(RuntimeError):
    """Liste des modèles indisponible : message lisible, sans la clé."""


class ModelInfo(BaseModel):
    id: str
    label: str = ""
    context_tokens: int | None = None
    max_output_tokens: int | None = None
    input_price: float | None = None
    output_price: float | None = None
    prices_date: str | None = None


def _get(client: httpx.Client, url: str, **kwargs: Any) -> dict[str, Any]:
    try:
        response = client.get(url, **kwargs)
        response.raise_for_status()
        data = response.json()
    except httpx.HTTPStatusError as exc:
        detail = exc.response.text[:300].strip()
        raise ModelListError(f"Le fournisseur a répondu {exc.response.status_code} : {detail}") from exc
    except (httpx.HTTPError, ValueError) as exc:
        raise ModelListError(f"Fournisseur injoignable ({type(exc).__name__})") from exc
    if not isinstance(data, dict):
        raise ModelListError("Réponse inattendue du fournisseur")
    return data


def _anthropic(client: httpx.Client, base: str, key: str) -> list[ModelInfo]:
    headers = {"x-api-key": key, "anthropic-version": ANTHROPIC_VERSION}
    models: list[ModelInfo] = []
    params: dict[str, str | int] = {"limit": 1000}
    for _ in range(20):  # garde-fou de pagination
        data = _get(client, base + "/v1/models", headers=headers, params=params)
        for m in data.get("data", []) or []:
            mid = str(m.get("id", ""))
            price = ANTHROPIC_PRICES.get(mid)
            models.append(
                ModelInfo(
                    id=mid,
                    label=str(m.get("display_name") or mid),
                    context_tokens=m.get("max_input_tokens"),
                    max_output_tokens=m.get("max_tokens"),
                    input_price=price[0] if price else None,
                    output_price=price[1] if price else None,
                    prices_date=ANTHROPIC_PRICES_DATE if price else None,
                )
            )
        if not data.get("has_more") or not data.get("last_id"):
            break
        params = {"limit": 1000, "after_id": str(data["last_id"])}
    return models


def _openai_like(client: httpx.Client, base: str, key: str, *, text_only: bool) -> list[ModelInfo]:
    headers = {"Authorization": f"Bearer {key}"} if key else {}
    data = _get(client, base + "/models", headers=headers)
    items = [m for m in data.get("data", []) or [] if isinstance(m, dict) and m.get("id")]
    if text_only:
        items = [m for m in items if not _OPENAI_NOT_TEXT.search(str(m["id"]))]
    items.sort(key=lambda m: (-int(m.get("created") or 0), str(m["id"])))
    return [ModelInfo(id=str(m["id"]), label=str(m["id"])) for m in items]


def _ollama(client: httpx.Client, base: str) -> list[ModelInfo]:
    data = _get(client, base + "/api/tags")
    names = sorted(str(m["name"]) for m in data.get("models", []) or [] if isinstance(m, dict) and m.get("name"))
    return [ModelInfo(id=n, label=n) for n in names]


def list_models(provider: str, base_url: str, key: str) -> list[ModelInfo]:
    """Modèles du fournisseur, les plus récents d'abord quand l'API le permet."""
    base = (base_url or DEFAULT_BASE_URLS.get(provider, "")).rstrip("/")
    if not base:
        raise ModelListError("Indiquez l'adresse de l'API (par exemple https://…/v1)")
    if provider in {"anthropic", "openai"} and not key:
        raise ModelListError("Saisissez d'abord la clé API du profil")
    with httpx.Client(timeout=httpx.Timeout(20, connect=10), follow_redirects=False, transport=_TRANSPORT) as client:
        if provider == "anthropic":
            return _anthropic(client, base, key)
        if provider == "openai":
            return _openai_like(client, base, key, text_only=True)
        if provider == "compatible":
            return _openai_like(client, base, key, text_only=False)
        if provider == "ollama":
            return _ollama(client, base)
    raise ModelListError(f"Fournisseur inconnu : {provider}")
