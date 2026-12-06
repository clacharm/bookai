"""Profils IA et secrets locaux, séparés des projets et des réponses HTTP."""

from __future__ import annotations

import os
import tempfile
import tomllib
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

import tomli_w
from pydantic import BaseModel, Field, model_validator

from bookai.user_settings import config_dir

# Adresse de chaque fournisseur quand le profil n'en indique pas (« compatible » : obligatoire).
DEFAULT_BASE_URLS: dict[str, str] = {
    "anthropic": "https://api.anthropic.com",
    "openai": "https://api.openai.com/v1",
    "ollama": "http://127.0.0.1:11434",
}


class AIProfile(BaseModel):
    id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,60}$")
    label: str = Field(min_length=1, max_length=100)
    provider: Literal["anthropic", "openai", "ollama", "compatible"]
    model: str = Field(default="", max_length=200)
    base_url: str = ""
    input_price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    output_price: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    max_output_tokens: int = Field(default=16384, ge=1024, le=65536)
    context_tokens: int = Field(default=131072, ge=4096, le=2000000)

    @model_validator(mode="after")
    def valid_url(self) -> AIProfile:
        if self.base_url:
            url = urlparse(self.base_url)
            if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password:
                raise ValueError("Adresse HTTP(S) sans identifiants attendue")
            if self.provider == "ollama" and url.hostname not in {"localhost", "127.0.0.1", "::1"}:
                raise ValueError("Le profil Ollama local doit utiliser localhost ou 127.0.0.1")
        return self


class AISettings(BaseModel):
    profiles: list[AIProfile] = Field(
        default_factory=lambda: [
            AIProfile(id="claude", label="Claude", provider="anthropic"),
            AIProfile(id="openai", label="OpenAI / Codex", provider="openai"),
            AIProfile(id="ollama", label="Ollama local", provider="ollama", base_url="http://127.0.0.1:11434"),
        ],
        max_length=30,
    )

    @model_validator(mode="after")
    def unique_ids(self) -> AISettings:
        if len({p.id for p in self.profiles}) != len(self.profiles):
            raise ValueError("Les identifiants des profils doivent être uniques")
        return self


def private_write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=path.parent, prefix=".bookai-")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(content)
        Path(name).replace(path)
    finally:
        Path(name).unlink(missing_ok=True)


def load() -> AISettings:
    path = config_dir() / "ai.toml"
    return AISettings.model_validate(tomllib.loads(path.read_text())) if path.is_file() else AISettings()


def save(settings: AISettings) -> None:
    # TOML n'a pas de null : les tarifs non configurés restent absents.
    private_write(config_dir() / "ai.toml", tomli_w.dumps(settings.model_dump(exclude_none=True)))


def key_for(profile: AIProfile) -> str:
    env = {"anthropic": "ANTHROPIC_API_KEY", "openai": "OPENAI_API_KEY"}.get(profile.provider, "")
    path = config_dir() / "ai-secrets.toml"
    keys = tomllib.loads(path.read_text()).get("keys", {}) if path.is_file() else {}
    return str(os.environ.get(env, "") or keys.get(profile.id, ""))


def save_key(profile_id: str, value: str) -> None:
    path = config_dir() / "ai-secrets.toml"
    keys = tomllib.loads(path.read_text()).get("keys", {}) if path.is_file() else {}
    if value.strip():
        keys[profile_id] = value.strip()
    else:
        keys.pop(profile_id, None)
    private_write(path, tomli_w.dumps({"keys": keys}))
