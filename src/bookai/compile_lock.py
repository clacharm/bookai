"""Verrou de compilation par projet.

Deux latexmk lancés en même temps dans le même dossier (double clic, bouton
relancé après un changement de page, ``make`` en parallèle de la GUI…) se
marchent dessus : ``.aux``/``.bcf`` tronqués (biber laisse un
``.bcf-SAVE-ERROR``), log et PDF écrits par deux processus différents, échec
« code 1 » sans aucune erreur visible dans le ``.log``. On n'autorise donc
qu'une compilation à la fois par projet ; la seconde est refusée aussitôt
(HTTP 409 côté web) plutôt que mise en attente, pour que l'utilisateur sache
qu'une compilation tourne déjà.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path


class CompileBusy(Exception):
    """Une compilation est déjà en cours pour ce projet."""


_registry_lock = threading.Lock()
_locks: dict[Path, threading.Lock] = {}


def _lock_for(project_dir: Path) -> threading.Lock:
    key = project_dir.resolve()
    with _registry_lock:
        return _locks.setdefault(key, threading.Lock())


def is_busy(project_dir: Path) -> bool:
    return _lock_for(project_dir).locked()


def try_acquire(project_dir: Path) -> threading.Lock:
    """Prend le verrou du projet sans attendre ; lève CompileBusy s'il est pris.

    L'appelant doit appeler ``release()`` sur le verrou rendu (voir ``compile_slot``
    pour la forme ``with``).
    """
    lock = _lock_for(project_dir)
    if not lock.acquire(blocking=False):
        raise CompileBusy(
            f"Une compilation est déjà en cours pour « {project_dir.name} » : "
            "attendez qu'elle se termine avant d'en relancer une."
        )
    return lock


@contextmanager
def compile_slot(project_dir: Path) -> Iterator[None]:
    """``with compile_slot(project_dir):`` — un seul latexmk à la fois par projet."""
    lock = try_acquire(project_dir)
    try:
        yield
    finally:
        lock.release()
