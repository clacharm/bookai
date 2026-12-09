"""Vue Git du socle : le dépôt de books_root (_shared, _ressources, projets.tsv)."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Query

from bookai import gitops, socle, user_settings
from bookai.web import startup_sync
from bookai.web.models import (
    GitCommitModel,
    GitCommitRequest,
    GitCommitResponse,
    GitDiffResponse,
    GitFileModel,
    GitLogResponse,
    GitResultModel,
    ProjectOpModel,
    RemoteCandidateModel,
    RemoteNewResponse,
    SocleCloneRequest,
    SoclePullAllResponse,
    SocleStatusResponse,
    SocleUpdateResponse,
    StartupSyncResponse,
)
from bookai.web.routes.git import _run
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/socle", tags=["socle"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


def _repo(settings: WebSettings) -> Path:
    root = settings.books_root
    if not socle.is_socle(root):
        raise HTTPException(status_code=409, detail=f"{root} n'est pas un dépôt Git (pas de socle)")
    return root


@router.get("", response_model=SocleStatusResponse)
def socle_status(settings: WebSettings = Depends(_get_settings)) -> SocleStatusResponse:
    st = _run(socle.status, settings.books_root)
    data: dict[str, object] = {**asdict(st.repo), **asdict(st)}
    data.pop("repo")
    data["files"] = [GitFileModel(**asdict(f)) for f in st.repo.files]
    data["books_root"] = str(settings.books_root)
    return SocleStatusResponse.model_validate(data)


@router.post("/inventory", response_model=GitResultModel)
def socle_inventory(settings: WebSettings = Depends(_get_settings)) -> GitResultModel:
    root = _repo(settings)
    written = _run(socle.write_inventory, root)
    state = "mis à jour" if written else "déjà à jour"
    return GitResultModel(success=True, output=f"{socle.INVENTORY_FILE} {state}")


@router.get("/diff", response_model=GitDiffResponse)
def socle_diff(path: str = Query(...), settings: WebSettings = Depends(_get_settings)) -> GitDiffResponse:
    return GitDiffResponse(path=path, diff=_run(gitops.diff, _repo(settings), path))


@router.get("/log", response_model=GitLogResponse)
def socle_log(limit: int = 10, settings: WebSettings = Depends(_get_settings)) -> GitLogResponse:
    commits = _run(gitops.log, _repo(settings), limit)
    return GitLogResponse(commits=[GitCommitModel(**asdict(c)) for c in commits])


@router.post("/commit", response_model=GitCommitResponse)
def socle_commit(req: GitCommitRequest, settings: WebSettings = Depends(_get_settings)) -> GitCommitResponse:
    return GitCommitResponse(commit=_run(gitops.commit, _repo(settings), req.message, req.paths))


@router.post("/fetch", response_model=GitResultModel)
def socle_fetch(settings: WebSettings = Depends(_get_settings)) -> GitResultModel:
    return GitResultModel(**asdict(_run(gitops.fetch, _repo(settings))))


@router.post("/pull", response_model=GitResultModel)
def socle_pull(settings: WebSettings = Depends(_get_settings)) -> GitResultModel:
    return GitResultModel(**asdict(_run(gitops.pull, _repo(settings))))


@router.post("/push", response_model=GitResultModel)
def socle_push(settings: WebSettings = Depends(_get_settings)) -> GitResultModel:
    return GitResultModel(**asdict(_run(gitops.push, _repo(settings))))


# --- Synchronisation multi-machines ---


@router.post("/update", response_model=SocleUpdateResponse)
def socle_update(settings: WebSettings = Depends(_get_settings)) -> SocleUpdateResponse:
    """Tire le socle, clone les projets de l'inventaire absents du disque, régénère l'inventaire."""
    report = _run(socle.update, _repo(settings))
    return SocleUpdateResponse(
        socle=GitResultModel(**asdict(report.socle)) if report.socle else None,
        restored=[ProjectOpModel(**asdict(o)) for o in report.restored],
        inventory_updated=report.inventory_updated,
        remotes=[ProjectOpModel(**asdict(o)) for o in report.remotes],
        relocated=[ProjectOpModel(**asdict(o)) for o in report.relocated],
    )


@router.post("/pull-all", response_model=SoclePullAllResponse)
def socle_pull_all(settings: WebSettings = Depends(_get_settings)) -> SoclePullAllResponse:
    """``git pull --ff-only`` dans chaque dépôt de projet qui suit une branche distante."""
    results = _run(socle.pull_all, _repo(settings))
    return SoclePullAllResponse(results=[ProjectOpModel(**asdict(o)) for o in results])


@router.get("/remote-new", response_model=RemoteNewResponse)
def socle_remote_new(settings: WebSettings = Depends(_get_settings)) -> RemoteNewResponse:
    """Dépôts de l'hébergeur (préfixes livre/peda) inconnus de l'inventaire : livres créés ailleurs."""
    root = _repo(settings)
    git = user_settings.load().git
    owner = git.github_owner if git.provider == "github" else git.gitlab_namespace
    try:
        cands = socle.remote_candidates(root, git)
    except gitops.GitOpsError as exc:
        return RemoteNewResponse(provider=git.provider, owner=owner, error=str(exc))
    return RemoteNewResponse(
        provider=git.provider, owner=owner, candidates=[RemoteCandidateModel(**asdict(c)) for c in cands]
    )


@router.post("/clone", response_model=ProjectOpModel)
def socle_clone(req: SocleCloneRequest, settings: WebSettings = Depends(_get_settings)) -> ProjectOpModel:
    """Clone un dépôt distant à l'emplacement demandé (relatif à la racine des livres)."""
    return ProjectOpModel(**asdict(_run(socle.clone_project, _repo(settings), req.url, req.path)))


@router.get("/startup", response_model=StartupSyncResponse)
def socle_startup() -> StartupSyncResponse:
    """État de la synchronisation du socle lancée au démarrage du serveur (jamais 409 : « skipped » sans socle)."""
    st = startup_sync.get()
    return StartupSyncResponse(
        status=st.status,
        started_at=st.started_at,
        finished_at=st.finished_at,
        socle=GitResultModel(**asdict(st.socle)) if st.socle else None,
        restored=[ProjectOpModel(**asdict(o)) for o in st.restored],
        inventory_updated=st.inventory_updated,
        inventory=GitResultModel(**asdict(st.inventory)) if st.inventory else None,
        error=st.error,
        remotes=[ProjectOpModel(**asdict(o)) for o in st.remotes],
        relocated=[ProjectOpModel(**asdict(o)) for o in st.relocated],
    )
