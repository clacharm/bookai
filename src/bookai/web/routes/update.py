"""Recherche et installation des mises à jour de l'application de bureau (releases GitHub)."""

from __future__ import annotations

import os
from typing import Any

from fastapi import APIRouter, HTTPException

from bookai import __version__, updater

router = APIRouter(prefix="/api/update", tags=["update"])

CONFIG = updater.UpdaterConfig(repo="clacharm/bookai", app_name="bookai", current_version=__version__)


@router.get("/check")
def check_update() -> dict[str, Any]:
    return updater.check(CONFIG).to_dict()


@router.post("/install")
def install_update() -> dict[str, Any]:
    kind, app_pid, app_exe = updater.current_kind()
    status = updater.check(CONFIG, kind=kind)
    if status.error:
        raise HTTPException(status_code=502, detail=status.error)
    if not status.newer:
        raise HTTPException(status_code=409, detail="bookai est déjà à jour")
    if not status.can_install or not status.asset:
        raise HTTPException(status_code=409, detail=status.reason or "installation impossible ici")
    asset = updater.Asset(name=status.asset, url=status.asset_url or "", size=0)
    try:
        plan = updater.install(
            CONFIG,
            asset,
            kind=kind,
            app_exe=app_exe,
            app_pid=app_pid,
            own_pid=os.getpid(),
            cache_dir=updater.cache_dir(CONFIG.app_name),
        )
    except updater.UpdateError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    return {
        "version": status.install_version or status.latest,
        "package": plan.package,
        "restarting": plan.restarting,
        "message": plan.message,
    }
