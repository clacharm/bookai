"""Modèles proposés pour traduire, liens vers les fournisseurs et sites de traduction (comme dans bibliothèque).

Les modèles utilisables sont les profils de Réglages → IA ; ce catalogue sert à
guider le choix : liens vers les consoles (clés), tarifs et listes de modèles,
modèles conseillés (Claude, et modèles de traduction locaux pour Ollama),
sites de traduction ouverts dans le navigateur pour coller une traduction à la main.
"""

from __future__ import annotations

from typing import Any

from bookai.ai_models import ANTHROPIC_PRICES, ANTHROPIC_PRICES_DATE
from bookai.ai_settings import AIProfile
from bookai.translation.workspace import TranslationError

PROVIDERS: dict[str, dict[str, str]] = {
    "anthropic": {
        "label": "Anthropic (Claude)",
        "keys": "https://console.anthropic.com/settings/keys",
        "pricing": "https://www.anthropic.com/pricing",
        "models": "https://docs.anthropic.com/en/docs/about-claude/models",
    },
    "openai": {
        "label": "OpenAI",
        "keys": "https://platform.openai.com/api-keys",
        "pricing": "https://openai.com/api/pricing/",
        "models": "https://platform.openai.com/docs/models",
    },
    "ollama": {
        "label": "Ollama (sur cet ordinateur, gratuit)",
        "download": "https://ollama.com/download",
        "models": "https://ollama.com/library",
    },
    "compatible": {"label": "API compatible OpenAI"},
}

# Claude : du plus fidèle au plus économique ; repli proposé quand un modèle refuse un passage.
CLAUDE_SUGGESTED = [
    ("claude-fable-5-2", "Claude Fable 5.2", "le plus soigné, le plus cher", ["claude-sonnet-5-5", "claude-haiku-5-5"]),
    ("claude-opus-5-5", "Claude Opus 5.5", "très bon rapport qualité/prix", ["claude-sonnet-5-5", "claude-haiku-5-5"]),
    ("claude-sonnet-5-5", "Claude Sonnet 5.5", "rapide, économique", ["claude-haiku-5-5"]),
    ("claude-haiku-5-5", "Claude Haiku 5.5", "le moins cher, brouillon de relecture", []),
]
LOCAL_SUGGESTED = [
    {
        "model": "translategemma:12b",
        "label": "TranslateGemma 12B (Google)",
        "size_gb": 8.1,
        "link": "https://ollama.com/library/translategemma",
    },
    {
        "model": "hf.co/tencent/Hy-MT2-7B-GGUF:Q4_K_M",
        "label": "Hy-MT2 7B (Tencent) Q4_K_M",
        "size_gb": 4.6,
        "link": "https://huggingface.co/tencent/Hy-MT2-7B-GGUF",
    },
]
SITES = {
    "google": {
        "label": "Google Traduction",
        "url": "https://translate.google.com/?sl={src}&tl={dst}&op=translate&text=",
    },
    "deepl": {"label": "DeepL", "url": "https://www.deepl.com/translator#{src}/{dst}/"},
    "bing": {"label": "Bing Traducteur", "url": "https://www.bing.com/translator?from={src}&to={dst}&text="},
}


def catalog() -> dict[str, Any]:
    return {
        "providers": PROVIDERS,
        "claude": [
            {
                "model": model,
                "label": label,
                "note": note,
                "fallbacks": fallbacks,
                "input_price": ANTHROPIC_PRICES.get(model, (None, None))[0],
                "output_price": ANTHROPIC_PRICES.get(model, (None, None))[1],
                "prices_date": ANTHROPIC_PRICES_DATE,
            }
            for model, label, note, fallbacks in CLAUDE_SUGGESTED
        ],
        "local": LOCAL_SUGGESTED,
        "sites": SITES,
    }


def claude_label(model: str) -> str:
    return next((label for m, label, _n, _f in CLAUDE_SUGGESTED if m == model), model)


def default_fallbacks(model: str) -> list[str]:
    """Modèles Claude essayés, avec la même clé, quand ``model`` refuse un passage."""
    return next((list(f) for m, _l, _n, f in CLAUDE_SUGGESTED if m == model), [])


def profile_for_model(
    profile: AIProfile,
    model: str | None,
    *,
    input_price: float | None = None,
    output_price: float | None = None,
) -> AIProfile:
    """Le profil (clé, adresse, limites) avec un autre modèle et ses tarifs.

    Tarifs, par ordre : ceux donnés par l'auteur, le barème Claude, ceux du profil
    s'il s'agit de son propre modèle. Un modèle payant sans tarif connu est refusé :
    jamais d'estimation à 0 $ par défaut.
    """
    if not model or (model == profile.model and input_price is None and output_price is None):
        return profile
    if input_price is not None and output_price is not None:
        prices: tuple[float | None, float | None] = (input_price, output_price)
    elif profile.provider == "anthropic" and model in ANTHROPIC_PRICES:
        prices = ANTHROPIC_PRICES[model]
    elif model == profile.model:
        prices = (profile.input_price, profile.output_price)
    elif profile.provider == "ollama":
        prices = (None, None)
    else:
        raise TranslationError(
            f"Tarif inconnu pour le modèle {model} : indiquez ses prix (dollars par million de tokens, "
            "entrée et sortie) ou choisissez un modèle du barème"
        )
    return profile.model_copy(update={"model": model, "input_price": prices[0], "output_price": prices[1]})
