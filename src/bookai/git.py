"""Wrapper minimal subprocess git pour bookai."""

from __future__ import annotations

import logging
import os
import shutil
import subprocess
from pathlib import Path

from bookai.errors import GitError

logger = logging.getLogger(__name__)


def git_available() -> bool:
    return shutil.which("git") is not None


def isolated_env(workdir: Path) -> dict[str, str]:
    """Environnement qui empêche git de remonter au-dessus de ``workdir``.

    La racine des livres peut être elle-même un dépôt (le socle, cf.
    :mod:`bookai.socle`) : sans cette barrière, une commande lancée dans un
    projet sans ``.git`` agirait silencieusement sur le socle.
    """
    return {**os.environ, "GIT_CEILING_DIRECTORIES": str(Path(workdir).resolve().parent)}


def git_init(workdir: Path) -> None:
    """git init avec branche main par défaut."""
    if not git_available():
        raise GitError("git non installé")
    try:
        subprocess.run(  # noqa: S603, S607
            ["git", "init", "-b", "main"],
            cwd=workdir,
            env=isolated_env(workdir),
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except subprocess.CalledProcessError as exc:
        raise GitError(f"git init échoué : {exc.stderr}") from exc


def git_status_porcelain(workdir: Path) -> str:
    """Retourne la sortie de `git status --porcelain`. Vide = clean."""
    if not git_available():
        raise GitError("git non installé")
    try:
        result = subprocess.run(  # noqa: S603, S607
            ["git", "status", "--porcelain"],
            cwd=workdir,
            env=isolated_env(workdir),
            check=True,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except subprocess.CalledProcessError as exc:
        raise GitError(f"git status échoué : {exc.stderr}") from exc
    return result.stdout


def git_branch(workdir: Path) -> str | None:
    """Branche courante, ou None si pas un dépôt Git.

    Utilise `git symbolic-ref` qui fonctionne même sans aucun commit
    (où `git rev-parse --abbrev-ref HEAD` retourne `HEAD`).
    """
    if not git_available():
        return None
    # symbolic-ref : marche même sur un dépôt fraîchement initialisé sans commit
    try:
        result = subprocess.run(  # noqa: S603, S607
            ["git", "symbolic-ref", "--short", "HEAD"],
            cwd=workdir,
            env=isolated_env(workdir),
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except subprocess.CalledProcessError:
        return None
    return result.stdout.strip() or None


def git_snapshot(workdir: Path, message: str) -> str | None:
    """Stage tout (`git add -A`) puis commit avec ``message``.

    Retourne le hash court du commit créé, ou ``None`` s'il n'y avait rien à
    committer (arbre propre). Lève ``GitError`` en cas d'échec réel.
    """
    if not git_available():
        raise GitError("git non installé")
    if not git_status_porcelain(workdir).strip():
        return None  # rien à committer
    try:
        subprocess.run(  # noqa: S603, S607
            ["git", "add", "-A"],
            cwd=workdir,
            env=isolated_env(workdir),
            check=True,
            capture_output=True,
            text=True,
            timeout=15,
        )
        subprocess.run(  # noqa: S603, S607
            ["git", "commit", "-m", message],
            cwd=workdir,
            env=isolated_env(workdir),
            check=True,
            capture_output=True,
            text=True,
            timeout=15,
        )
        rev = subprocess.run(  # noqa: S603, S607
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=workdir,
            env=isolated_env(workdir),
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except subprocess.CalledProcessError as exc:
        raise GitError(f"git snapshot échoué : {exc.stderr}") from exc
    return rev.stdout.strip() or None


def git_has_commits(workdir: Path) -> bool:
    """True si le dépôt a au moins un commit."""
    if not git_available():
        return False
    try:
        subprocess.run(  # noqa: S603, S607
            ["git", "rev-parse", "--verify", "HEAD"],
            cwd=workdir,
            env=isolated_env(workdir),
            check=True,
            capture_output=True,
            text=True,
            timeout=5,
        )
    except subprocess.CalledProcessError:
        return False
    return True
