"""Vue Git d'un projet : statut, diff, commit sélectif, historique, distant, réglages."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query

from bookai import gitops, socle
from bookai.config import BookaiConfig, load_book_toml
from bookai.remote import effective_git_settings
from bookai.web.models import (
    GitCommitModel,
    GitCommitRequest,
    GitCommitResponse,
    GitCreateRemoteRequest,
    GitDiffResponse,
    GitFileModel,
    GitLogResponse,
    GitRemoteRequest,
    GitResultModel,
    GitStatusResponse,
    ProjectGitSettingsModel,
)
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}/git", tags=["git"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


def _project(slug: str, settings: WebSettings) -> tuple[Path, BookaiConfig]:
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    return project_dir, load_book_toml(project_dir / "book.toml")


def _repo(slug: str, settings: WebSettings) -> Path:
    project_dir, _ = _project(slug, settings)
    if not gitops.is_repo(project_dir):
        raise HTTPException(status_code=409, detail="Ce projet n'est pas un dépôt Git")
    return project_dir


_effective = effective_git_settings


def _run[**P, T](fn: Callable[P, T], *args: P.args, **kwargs: P.kwargs) -> T:
    """Exécute une opération Git ; une GitOpsError devient une réponse 400."""
    try:
        return fn(*args, **kwargs)
    except gitops.GitOpsError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("", response_model=GitStatusResponse)
def git_status(slug: str, settings: WebSettings = Depends(_get_settings)) -> GitStatusResponse:
    project_dir, cfg = _project(slug, settings)
    st = _run(gitops.status, project_dir)
    data: dict[str, object] = {**asdict(st), **_effective(slug, cfg)}
    data["files"] = [GitFileModel(**asdict(f)) for f in st.files]
    return GitStatusResponse.model_validate(data)


@router.post("/init", response_model=GitResultModel)
def git_init(slug: str, settings: WebSettings = Depends(_get_settings)) -> GitResultModel:
    project_dir, _ = _project(slug, settings)
    if gitops.is_repo(project_dir):
        return GitResultModel(success=True, output="Déjà un dépôt Git")
    _run(gitops.init, project_dir)
    socle.refresh_inventory_quietly(settings.books_root)
    return GitResultModel(success=True, output="Dépôt Git initialisé (branche main)")


@router.get("/diff", response_model=GitDiffResponse)
def git_diff(slug: str, path: str = Query(...), settings: WebSettings = Depends(_get_settings)) -> GitDiffResponse:
    return GitDiffResponse(path=path, diff=_run(gitops.diff, _repo(slug, settings), path))


@router.get("/log", response_model=GitLogResponse)
def git_log(slug: str, limit: int = 10, settings: WebSettings = Depends(_get_settings)) -> GitLogResponse:
    commits = _run(gitops.log, _repo(slug, settings), limit)
    return GitLogResponse(commits=[GitCommitModel(**asdict(c)) for c in commits])


@router.post("/commit", response_model=GitCommitResponse)
def git_commit(slug: str, req: GitCommitRequest, settings: WebSettings = Depends(_get_settings)) -> GitCommitResponse:
    return GitCommitResponse(commit=_run(gitops.commit, _repo(slug, settings), req.message, req.paths))


@router.post("/fetch", response_model=GitResultModel)
def git_fetch(slug: str, settings: WebSettings = Depends(_get_settings)) -> GitResultModel:
    return GitResultModel(**asdict(_run(gitops.fetch, _repo(slug, settings))))


@router.post("/pull", response_model=GitResultModel)
def git_pull(slug: str, settings: WebSettings = Depends(_get_settings)) -> GitResultModel:
    return GitResultModel(**asdict(_run(gitops.pull, _repo(slug, settings))))


@router.post("/push", response_model=GitResultModel)
def git_push(slug: str, settings: WebSettings = Depends(_get_settings)) -> GitResultModel:
    return GitResultModel(**asdict(_run(gitops.push, _repo(slug, settings))))


@router.put("/remote", response_model=GitResultModel)
def git_set_remote(slug: str, req: GitRemoteRequest, settings: WebSettings = Depends(_get_settings)) -> GitResultModel:
    _run(gitops.set_remote_url, _repo(slug, settings), req.url)
    inv = socle.publish_inventory(settings.books_root, f"inventaire : {slug.replace('~', '/')}")
    return GitResultModel(
        success=True, output=f"origin → {req.url.strip()}" + (f"\nSocle : {inv.output}" if inv else "")
    )


@router.post("/remote/create", response_model=GitResultModel)
def git_create_remote(
    slug: str, req: GitCreateRemoteRequest, settings: WebSettings = Depends(_get_settings)
) -> GitResultModel:
    project_dir, cfg = _project(slug, settings)
    if not gitops.is_repo(project_dir):
        raise HTTPException(status_code=409, detail="Ce projet n'est pas un dépôt Git")
    eff = _effective(slug, cfg)
    provider = req.provider or eff["provider"]
    owner = req.owner or eff["owner"]
    if not owner:
        raise HTTPException(status_code=400, detail="Compte ou espace non renseigné (Réglages ou book.toml)")
    result = _run(
        lambda: gitops.create_remote(
            project_dir,
            provider=provider,
            owner=owner,
            name=req.name or eff["suggested_repo_name"],
            visibility=req.visibility or eff["visibility"],
            gitlab_host=eff["gitlab_host"],
        )
    )
    inv = socle.publish_inventory(settings.books_root, f"inventaire : {slug.replace('~', '/')}")
    if inv is not None:
        result = gitops.GitResult(result.success, f"{result.output}\nSocle : {inv.output}".strip())
    return GitResultModel(**asdict(result))


@router.get("/settings", response_model=ProjectGitSettingsModel)
def get_project_git_settings(slug: str, settings: WebSettings = Depends(_get_settings)) -> ProjectGitSettingsModel:
    _, cfg = _project(slug, settings)
    return ProjectGitSettingsModel(**{k: getattr(cfg.git, k) for k in gitops.PROJECT_GIT_KEYS})


@router.put("/settings", response_model=ProjectGitSettingsModel)
def put_project_git_settings(
    slug: str, req: ProjectGitSettingsModel, settings: WebSettings = Depends(_get_settings)
) -> ProjectGitSettingsModel:
    project_dir, _ = _project(slug, settings)
    gitops.save_project_git_settings(project_dir, req.model_dump())
    try:
        cfg = load_book_toml(project_dir / "book.toml")
    except Exception as exc:  # noqa: BLE001 - valeur refusée par la validation du book.toml
        raise HTTPException(status_code=400, detail=f"Réglage invalide : {exc}") from exc
    return ProjectGitSettingsModel(**{k: getattr(cfg.git, k) for k in gitops.PROJECT_GIT_KEYS})
