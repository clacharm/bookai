"""Endpoint de découverte des modèles Ollama installés.

Permet à la GUI de proposer un menu déroulant des modèles réellement
disponibles au lieu d'un champ texte libre (et d'éviter l'indicateur
« provider mort » pour cause de faute de frappe).
"""

from __future__ import annotations

import json
import logging
import urllib.error
import urllib.request

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/ollama", tags=["ollama"])

_DEFAULT_BASE_URL = "http://localhost:11434"


class OllamaModelsResponse(BaseModel):
    """Modèles installés sur le serveur Ollama (ou indisponibilité)."""

    available: bool
    base_url: str
    models: list[str] = Field(default_factory=list)
    message: str | None = None


@router.get("/models", response_model=OllamaModelsResponse)
def list_models(
    base_url: str = Query("", description="URL serveur Ollama (vide = défaut localhost:11434)"),
) -> OllamaModelsResponse:
    """Liste les modèles via GET {base_url}/api/tags (timeout court)."""
    base = (base_url or _DEFAULT_BASE_URL).rstrip("/")
    if not base.startswith(("http://", "https://")):
        raise HTTPException(status_code=400, detail="base_url doit être http(s)")
    try:
        with urllib.request.urlopen(f"{base}/api/tags", timeout=3) as resp:  # noqa: S310
            data = json.load(resp)
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError) as exc:
        logger.info("Ollama injoignable sur %s : %s", base, exc)
        return OllamaModelsResponse(available=False, base_url=base, message=f"Ollama injoignable : {exc}")
    models = sorted(m.get("name", "") for m in data.get("models", []) if m.get("name"))
    return OllamaModelsResponse(available=True, base_url=base, models=models)
