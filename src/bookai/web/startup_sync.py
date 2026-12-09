"""Synchronisation du socle au démarrage de ``bookai serve``.

Lancée dans un fil d'arrière-plan (le serveur répond tout de suite) : tire le
socle, clone les projets de l'inventaire absents du disque, puis commite et
pousse l'inventaire s'il a changé. La GUI interroge ``/api/socle/startup`` pour
signaler ce qui a été récupéré. ``BOOKAI_NO_AUTO_SYNC=1`` désactive.
"""

from __future__ import annotations

import logging
import threading
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path

from bookai import gitops, socle
from bookai.socle import ProjectOp

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class StartupSync:
    status: str = "skipped"  # skipped | running | done | error
    started_at: str = ""
    finished_at: str = ""
    socle: gitops.GitResult | None = None
    restored: list[ProjectOp] = field(default_factory=list)
    inventory_updated: bool = False
    inventory: gitops.GitResult | None = None  # commit + push de projets.tsv
    error: str | None = None
    remotes: list[ProjectOp] = field(default_factory=list)  # « origin » alignés sur l'inventaire
    relocated: list[ProjectOp] = field(default_factory=list)  # clones déplacés au chemin de l'inventaire


_state = StartupSync()
_lock = threading.Lock()
_thread: threading.Thread | None = None


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def get() -> StartupSync:
    with _lock:
        return _state


def start(books_root: Path) -> None:
    """Démarre la synchronisation en arrière-plan (une seule à la fois)."""
    global _state, _thread
    with _lock:
        if _thread is not None and _thread.is_alive():
            return
        _state = StartupSync(status="running", started_at=_now())
        _thread = threading.Thread(target=_run, args=(books_root,), name="socle-startup-sync", daemon=True)
        _thread.start()


def wait(timeout: float = 30.0) -> StartupSync:
    """Attend la fin de la synchronisation en cours (tests, CLI)."""
    t = _thread
    if t is not None:
        t.join(timeout)
    return get()


def _run(books_root: Path) -> None:
    global _state
    started = get().started_at
    try:
        report = socle.update(books_root)
        inv = socle.publish_inventory(books_root, "inventaire : mise à jour au démarrage de bookai")
        result = StartupSync(
            "done",
            started,
            _now(),
            report.socle,
            report.restored,
            report.inventory_updated,
            inv,
            remotes=report.remotes,
            relocated=report.relocated,
        )
        n = sum(1 for o in report.restored if o.success)
        logger.info(
            "Socle synchronisé : %s, %d projet(s) cloné(s)",
            socle.pull_summary(report.socle) if report.socle else "pas de branche suivie",
            n,
        )
    except Exception as exc:  # noqa: BLE001 - jamais fatal pour le serveur
        logger.warning("Synchronisation du socle échouée : %s", exc)
        result = replace(StartupSync("error", started, _now()), error=str(exc))
    with _lock:
        _state = result
