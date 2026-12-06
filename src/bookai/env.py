"""Environnement du serveur : PATH complété pour les outils installés hors des dossiers système.

Lancée depuis GNOME ou le Finder, l'application de bureau hérite d'un PATH réduit
(`/usr/local/bin:/usr/bin`) : `gh` installé dans `~/.local/bin`, `rclone` ou `latexmk`
de Homebrew, TeX Live sous `/Library/TeX/texbin` deviennent invisibles et bookai
annonce à tort qu'ils ne sont pas installés.
"""

from __future__ import annotations

import os
from pathlib import Path

EXTRA_PATHS: tuple[str, ...] = (
    str(Path.home() / ".local" / "bin"),
    "/usr/local/bin",
    "/opt/homebrew/bin",
    "/opt/homebrew/sbin",
    "/Library/TeX/texbin",
    "/usr/bin",
)


def extend_path(extra: tuple[str, ...] = EXTRA_PATHS) -> str:
    """Ajoute à `PATH` les dossiers de `extra` qui existent et n'y sont pas déjà (en fin, l'ordre du
    PATH de l'utilisateur reste prioritaire). Renvoie le PATH résultant."""
    current = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    seen = set(current)
    for p in extra:
        if p not in seen and Path(p).is_dir():
            current.append(p)
            seen.add(p)
    os.environ["PATH"] = os.pathsep.join(current)
    return os.environ["PATH"]
