"""Environnement du serveur : PATH complété pour les outils installés hors des dossiers système.

Lancée depuis GNOME ou le Finder, l'application de bureau hérite d'un PATH réduit
(`/usr/local/bin:/usr/bin`) : `gh` installé dans `~/.local/bin`, `rclone` ou `latexmk`
de Homebrew, TeX Live sous `/Library/TeX/texbin` deviennent invisibles et bookai
annonce à tort qu'ils ne sont pas installés.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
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


def user_cache_root() -> Path:
    """Dossier des caches de l'utilisateur (`~/Library/Caches`, `$XDG_CACHE_HOME` ou `~/.cache`)."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches"
    return Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")


def ensure_biber_cache(cache_root: Path | None = None) -> Path:
    """Donne à biber un cache d'extraction privé et durable (`PAR_GLOBAL_TEMP`), sauf réglage existant.

    biber est un exécutable PAR : à chaque lancement, il vérifie puis réutilise ses modules extraits
    dans `$TMPDIR/par-<utilisateur>/cache-<empreinte>`, un dossier partagé par toutes les compilations
    de la machine et que macOS purge partiellement. Un cache incomplet ou extrait par deux processus à
    la fois fait sortir biber en erreur sans aucun message (codes 25 ou 102 observés), et latexmk
    échoue sur « Error return from 'biber' ».
    """
    current = os.environ.get("PAR_GLOBAL_TEMP")
    if current:
        return Path(current)
    target = (cache_root or user_cache_root()) / "bookai" / "biber"
    target.mkdir(parents=True, exist_ok=True)
    os.environ["PAR_GLOBAL_TEMP"] = str(target)
    return target


# Mots mémoire ajoutés aux 5 millions de TeX Live : un livre de 950 pages et 650 sources les dépasse
# (« TeX capacity exceeded, sorry [main memory size=5000000] »).
TEX_EXTRA_MEM = "20000000"


def tex_memory_env(base: Mapping[str, str] | None = None) -> dict[str, str]:
    """Environnement (celui du processus par défaut) où TeX dispose de plus de mémoire.

    Une valeur déjà présente est conservée ; le `.latexmkrc` d'un livre garde aussi la main,
    latexmk l'appliquant après. LuaTeX, à mémoire dynamique, ignore ces variables.
    """
    env = dict(os.environ if base is None else base)
    env.setdefault("extra_mem_bot", TEX_EXTRA_MEM)
    env.setdefault("extra_mem_top", TEX_EXTRA_MEM)
    return env
