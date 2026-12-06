"""Point d'entrée du sidecar PyInstaller : équivalent de la commande `bookai`.

L'app desktop (Tauri) le lance avec `serve --port N --root <dossier>` et
ouvre la fenêtre sur http://127.0.0.1:N une fois le port ouvert.

Garde-fou orphelin : en mode « un seul fichier », PyInstaller lance un
processus amorce qui exécute ce code dans un fils. Si l'app est tuée
brutalement (SIGKILL sur l'amorce, plantage, SIGTERM sur la fenêtre Tauri),
le fils serait orphelin et garderait le port et les JVM LanguageTool : un fil
surveille le parent direct (l'amorce) et, si `BOOKAI_PARENT_PID` est défini
(l'app Tauri y met son pid), ce processus-là aussi ; dès que l'un des deux
disparaît, SIGTERM est envoyé au processus courant (uvicorn s'arrête
proprement, les `atexit` de bookai ferment LanguageTool).
"""

from __future__ import annotations

import multiprocessing
import os
import signal
import sys
import threading
import time


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    # Sous Linux, un zombie répond encore à kill(0) : lire son état.
    try:
        with open(f"/proc/{pid}/stat", encoding="ascii", errors="replace") as f:
            state = f.read().rsplit(")", 1)[-1].split()[0]
        return state not in ("Z", "X")
    except OSError:
        return True


def _watch_parent(interval: float = 1.0) -> None:
    parent = os.getppid()
    watched = {parent} if parent > 1 else set()
    try:
        app_pid = int(os.environ.get("BOOKAI_PARENT_PID", "0"))
    except ValueError:
        app_pid = 0
    if app_pid > 1:
        watched.add(app_pid)
    if not watched:
        return
    while True:
        time.sleep(interval)
        gone = (parent > 1 and os.getppid() != parent) or any(not _alive(p) for p in watched)
        if gone:
            os.kill(os.getpid(), signal.SIGTERM)
            time.sleep(10)
            os._exit(0)  # uvicorn n'a pas répondu : sortie forcée


def main() -> None:
    multiprocessing.freeze_support()
    sys.argv[0] = "bookai"
    if os.environ.get("BOOKAI_NO_PARENT_WATCH") != "1":
        threading.Thread(target=_watch_parent, name="parent-watch", daemon=True).start()
    from bookai.cli import app

    app()


if __name__ == "__main__":
    main()
