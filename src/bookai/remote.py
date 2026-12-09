"""Dépôt distant d'un projet : réglages effectifs et création (partagé par la GUI et la CLI)."""

from __future__ import annotations

from pathlib import Path

from bookai import gitops, user_settings
from bookai.config import BookaiConfig, load_book_toml
from bookai.series_layout import default_series_dir, project_series


def _series_dir(cfg: BookaiConfig) -> str | None:
    series = project_series(cfg)
    return None if series is None else cfg.library.series_dir or default_series_dir(series)


def effective_git_settings(slug: str, cfg: BookaiConfig) -> dict[str, str]:
    """Réglages pour le dépôt distant : book.toml [git], sinon réglages globaux."""
    g = user_settings.load().git
    provider = cfg.git.provider or g.provider
    default_owner = g.github_owner if provider == "github" else g.gitlab_namespace
    return {
        "provider": provider,
        "owner": cfg.git.owner or default_owner,
        "suggested_repo_name": cfg.git.repo_name or gitops.suggest_repo_name(slug, g, _series_dir(cfg)),
        "visibility": cfg.git.visibility or g.visibility,
        "gitlab_host": g.gitlab_host,
    }


def create_project_remote(project_dir: Path, slug: str) -> gitops.GitResult:
    """Crée le distant d'un projet avec ses réglages effectifs (nom proposé, visibilité...) et pousse."""
    eff = effective_git_settings(slug, load_book_toml(project_dir / "book.toml"))
    if not eff["owner"]:
        return gitops.GitResult(False, "Compte ou espace non renseigné (Réglages ou book.toml)")
    return gitops.create_remote(
        project_dir,
        provider=eff["provider"],
        owner=eff["owner"],
        name=eff["suggested_repo_name"],
        visibility=eff["visibility"],
        gitlab_host=eff["gitlab_host"],
    )
