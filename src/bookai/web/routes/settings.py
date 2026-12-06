"""Réglages de bookai propres à l'utilisateur (Git : hébergeur, compte, nommage...)."""

from __future__ import annotations

from dataclasses import asdict

from fastapi import APIRouter

from bookai import gitops, user_settings
from bookai.web.models import AuthStatusModel, GitAuthResponse

router = APIRouter(prefix="/api/settings", tags=["settings"])


@router.get("", response_model=user_settings.UserSettings)
def get_settings() -> user_settings.UserSettings:
    return user_settings.load()


@router.put("", response_model=user_settings.UserSettings)
def put_settings(body: user_settings.UserSettings) -> user_settings.UserSettings:
    user_settings.save(body)
    return user_settings.load()


@router.get("/git/auth", response_model=GitAuthResponse)
def git_auth() -> GitAuthResponse:
    """Connexion des CLI gh (GitHub) et glab (GitLab, hôte des réglages)."""
    g = user_settings.load().git
    return GitAuthResponse(
        github=AuthStatusModel(**asdict(gitops.auth_status("github"))),
        gitlab=AuthStatusModel(**asdict(gitops.auth_status("gitlab", g.gitlab_host))),
    )
