"""Réglages de bookai propres à l'utilisateur (indépendants des projets).

Stockés dans ``$BOOKAI_CONFIG_DIR/settings.toml`` (par défaut
``~/.config/bookai/settings.toml``). Chaque projet peut surcharger la partie Git
dans la section ``[git]`` de son ``book.toml``.
"""

from __future__ import annotations

import os
import tomllib
from pathlib import Path
from typing import Literal

import tomli_w
from pydantic import BaseModel, Field

Provider = Literal["github", "gitlab"]
Visibility = Literal["private", "internal", "public"]


class GitSettings(BaseModel):
    """Hébergement des dépôts de livres par défaut."""

    provider: Provider = "github"
    github_owner: str = ""  # compte ou organisation GitHub
    gitlab_host: str = "gitlab.com"  # ex. forge.univ-lyon1.fr
    gitlab_namespace: str = ""  # utilisateur ou groupe GitLab
    visibility: Visibility = "private"
    prefix_book: str = "livre-"
    prefix_pedagogy: str = "peda-"
    pedagogy_root: str = "Pedagogie"  # dossier dont les projets prennent prefix_pedagogy


class UserSettings(BaseModel):
    git: GitSettings = Field(default_factory=GitSettings)


def config_dir() -> Path:
    return Path(os.environ.get("BOOKAI_CONFIG_DIR", Path.home() / ".config" / "bookai")).expanduser()


def settings_path() -> Path:
    return config_dir() / "settings.toml"


def load() -> UserSettings:
    path = settings_path()
    if not path.is_file():
        return UserSettings()
    return UserSettings.model_validate(tomllib.loads(path.read_text(encoding="utf-8")))


def save(settings: UserSettings) -> None:
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".toml.tmp")
    tmp.write_text(tomli_w.dumps(settings.model_dump()), encoding="utf-8")
    tmp.replace(path)
