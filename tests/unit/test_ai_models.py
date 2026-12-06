"""Liste des modèles d'un fournisseur IA, pour pré-remplir les profils (Réglages → IA)."""

from __future__ import annotations

from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient

from bookai import ai_models, ai_settings
from bookai.web.server import create_app
from bookai.web.settings import WebSettings


def _anthropic(request: httpx.Request) -> httpx.Response:
    assert request.headers["x-api-key"] == "cle-test"
    assert request.headers["anthropic-version"]
    assert request.url.path == "/v1/models"
    if "after_id" not in request.url.params:
        return httpx.Response(
            200,
            json={
                "data": [
                    {
                        "id": "claude-opus-5-5",
                        "display_name": "Claude Opus 5.5",
                        "max_input_tokens": 1000000,
                        "max_tokens": 128000,
                    }
                ],
                "has_more": True,
                "last_id": "claude-opus-5-5",
            },
        )
    assert request.url.params["after_id"] == "claude-opus-5-5"
    return httpx.Response(
        200,
        json={"data": [{"id": "claude-modele-inconnu", "display_name": "Inconnu"}], "has_more": False},
    )


def test_anthropic_models_paginated_with_limits_and_known_prices(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(ai_models, "_TRANSPORT", httpx.MockTransport(_anthropic))
    models = ai_models.list_models("anthropic", "", "cle-test")
    assert [m.id for m in models] == ["claude-opus-5-5", "claude-modele-inconnu"]
    opus = models[0]
    assert (opus.label, opus.context_tokens, opus.max_output_tokens) == ("Claude Opus 5.5", 1000000, 128000)
    assert (opus.input_price, opus.output_price) == (4.0, 20.0)
    assert opus.prices_date == ai_models.ANTHROPIC_PRICES_DATE
    # Modèle absent du barème : limites et tarifs inconnus, laissés à l'utilisateur.
    assert models[1].input_price is None and models[1].context_tokens is None


def test_openai_models_bearer_and_non_text_models_hidden(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"] == "Bearer cle-test"
        assert str(request.url) == "https://api.openai.com/v1/models"
        ids = ["gpt-modele-a", "text-embedding-x", "tts-1", "whisper-1", "dall-e-3", "gpt-modele-b"]
        return httpx.Response(200, json={"data": [{"id": i, "created": n} for n, i in enumerate(ids)]})

    monkeypatch.setattr(ai_models, "_TRANSPORT", httpx.MockTransport(handler))
    assert [m.id for m in ai_models.list_models("openai", "", "cle-test")] == ["gpt-modele-b", "gpt-modele-a"]


def test_compatible_and_ollama(monkeypatch: pytest.MonkeyPatch) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": "qwen2.5:7b"}, {"name": "mistral:latest"}]})
        assert str(request.url) == "https://llm.exemple.fr/v1/models"
        return httpx.Response(200, json={"data": [{"id": "mistral-small"}]})

    monkeypatch.setattr(ai_models, "_TRANSPORT", httpx.MockTransport(handler))
    assert [m.id for m in ai_models.list_models("ollama", "", "")] == ["mistral:latest", "qwen2.5:7b"]
    assert [m.id for m in ai_models.list_models("compatible", "https://llm.exemple.fr/v1/", "k")] == ["mistral-small"]
    with pytest.raises(ai_models.ModelListError, match="adresse"):
        ai_models.list_models("compatible", "", "k")


def test_errors_are_readable_and_never_echo_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        ai_models,
        "_TRANSPORT",
        httpx.MockTransport(lambda r: httpx.Response(401, json={"error": {"message": "invalid x-api-key"}})),
    )
    with pytest.raises(ai_models.ModelListError) as err:
        ai_models.list_models("anthropic", "", "cle-secrete")
    assert "401" in str(err.value) and "cle-secrete" not in str(err.value)
    with pytest.raises(ai_models.ModelListError, match="clé"):
        ai_models.list_models("openai", "", "")


def test_api_lists_models_with_stored_or_typed_key(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BOOKAI_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(ai_models, "_TRANSPORT", httpx.MockTransport(_anthropic))
    ai_settings.save(
        ai_settings.AISettings(profiles=[ai_settings.AIProfile(id="claude", label="C", provider="anthropic")])
    )
    client = TestClient(create_app(WebSettings(books_root=tmp_path)))
    body = {"provider": "anthropic", "base_url": "", "profile_id": "claude"}
    # Pas de clé : refus lisible, sans appel.
    assert client.post("/api/settings/ai/models", json=body).status_code == 400
    # Clé saisie mais pas encore enregistrée.
    typed = client.post("/api/settings/ai/models", json={**body, "key": "cle-test"})
    assert typed.status_code == 200 and typed.json()["models"][0]["id"] == "claude-opus-5-5"
    assert "cle-test" not in typed.text
    # Clé enregistrée du profil.
    ai_settings.save_key("claude", "cle-test")
    assert client.post("/api/settings/ai/models", json=body).json()["models"][0]["context_tokens"] == 1000000
    # Erreur du fournisseur : 502 avec le message.
    monkeypatch.setattr(ai_models, "_TRANSPORT", httpx.MockTransport(lambda r: httpx.Response(500, text="panne")))
    assert client.post("/api/settings/ai/models", json=body).status_code == 502


def test_defaults_base_urls() -> None:
    assert ai_settings.DEFAULT_BASE_URLS["anthropic"] == "https://api.anthropic.com"
    assert ai_settings.DEFAULT_BASE_URLS["openai"] == "https://api.openai.com/v1"
    assert ai_settings.DEFAULT_BASE_URLS["ollama"] == "http://127.0.0.1:11434"
