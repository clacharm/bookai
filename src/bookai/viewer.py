"""Ouverture du PDF avec le viewer système."""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

from bookai.errors import ViewerError


def open_pdf(path: Path) -> None:
    """Ouvre un PDF avec `open` (macOS) ou `xdg-open` (Linux)."""
    if not path.is_file():
        raise ViewerError(f"PDF introuvable : {path}")
    if sys.platform == "darwin":
        # Aperçu explicitement (et non le lecteur par défaut, parfois un navigateur).
        cmd = ["open", "-a", "Preview", str(path)]
    elif sys.platform.startswith("linux"):
        if shutil.which("xdg-open") is None:
            raise ViewerError("xdg-open non disponible")
        cmd = ["xdg-open", str(path)]
    else:
        raise ViewerError(f"Plateforme non supportée : {sys.platform}")
    subprocess.run(cmd, check=False)  # noqa: S603


def open_folder(path: Path) -> None:
    """Ouvre un dossier dans le Finder (macOS) ou le gestionnaire de fichiers (Linux)."""
    if not path.is_dir():
        raise ViewerError(f"Dossier introuvable : {path}")
    if sys.platform == "darwin":
        # Finder explicitement : `open` seul lancerait un dossier nommé « x.app ».
        cmd = ["open", "-a", "Finder", str(path)]
    elif sys.platform.startswith("linux"):
        if shutil.which("xdg-open") is None:
            raise ViewerError("xdg-open non disponible")
        cmd = ["xdg-open", str(path)]
    else:
        raise ViewerError(f"Plateforme non supportée : {sys.platform}")
    subprocess.run(cmd, check=False)  # noqa: S603
