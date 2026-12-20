"""Opérations Git de la vue « Git » d'un projet : statut, diff, commit, synchronisation.

Toutes les commandes passent par ``git`` sans shell, avec ``GIT_TERMINAL_PROMPT=0``
(jamais de demande interactive qui bloquerait le serveur) et
``GIT_LITERAL_PATHSPECS=1`` (un nom de fichier n'est jamais interprété comme motif
ou option). Les chemins reçus de l'interface doivent figurer dans la liste des
fichiers modifiés renvoyée par :func:`status`.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import tomlkit

from bookai.errors import BookaiError
from bookai.git import isolated_env
from bookai.user_settings import GitSettings

_ENV = {"GIT_TERMINAL_PROMPT": "0", "GIT_LITERAL_PATHSPECS": "1", "LC_ALL": "C"}
_NAME = re.compile(r"^[A-Za-z0-9._-]+$")
_OWNER = re.compile(r"^[A-Za-z0-9._-]+(/[A-Za-z0-9._-]+)*$")
_URL = re.compile(
    r"^(https://[A-Za-z0-9.-]+(:\d+)?/[\w./~-]+"
    r"|git@[A-Za-z0-9.-]+:[\w./~-]+"
    r"|ssh://[\w.@-]+(:\d+)?/[\w./~-]+"
    r"|/[^\0]+)$"
)
_KINDS = {"M": "modifié", "A": "ajouté", "D": "supprimé", "R": "renommé", "C": "copié", "T": "modifié"}
MAX_DIFF_BYTES = 400_000


class GitOpsError(BookaiError):
    """Opération Git refusée ou impossible."""


@dataclass(frozen=True)
class FileChange:
    path: str
    index: str  # état dans l'index (X de git status)
    worktree: str  # état dans l'arbre de travail (Y)
    kind: str  # modifié | nouveau | supprimé | ajouté | renommé | conflit


@dataclass(frozen=True)
class RepoStatus:
    is_repo: bool
    branch: str | None = None
    upstream: str | None = None
    ahead: int = 0
    behind: int = 0
    remote_url: str = ""
    has_commits: bool = False
    files: list[FileChange] = field(default_factory=list)


@dataclass(frozen=True)
class Commit:
    hash: str
    short: str
    author: str
    date: str  # ISO 8601
    subject: str


@dataclass(frozen=True)
class GitResult:
    success: bool
    output: str


@dataclass(frozen=True)
class AuthStatus:
    logged_in: bool
    account: str
    detail: str


def git_available() -> bool:
    return shutil.which("git") is not None


def _git(
    workdir: Path,
    *args: str,
    timeout: int = 30,
    check: bool = True,
    env: Mapping[str, str] | None = None,
    input: str | None = None,  # noqa: A002 — même nom que subprocess.run
) -> subprocess.CompletedProcess[str]:
    try:
        proc = subprocess.run(  # noqa: S603
            ["git", *args],  # noqa: S607
            cwd=workdir,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
            env={**isolated_env(workdir), **_ENV, **(env or {})},
            input=input,
        )
    except subprocess.TimeoutExpired as exc:
        raise GitOpsError(f"git {args[0]} : délai de {timeout}s dépassé") from exc
    if check and proc.returncode != 0:
        raise GitOpsError(f"git {args[0]} : {(proc.stderr or proc.stdout).strip()}")
    return proc


def _run_cli(cmd: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
    """Lance gh/glab (point d'injection des tests)."""
    return subprocess.run(  # noqa: S603
        cmd, capture_output=True, text=True, timeout=120, check=False, **kwargs
    )


def is_repo(workdir: Path) -> bool:
    return (workdir / ".git").exists()


def init(workdir: Path) -> None:
    _git(workdir, "init", "-b", "main")


def init_with_commit(workdir: Path, message: str) -> str:
    """Dépôt d'un nouveau projet : ``git init`` si besoin, puis premier commit de tout l'arbre.

    Retourne le hash court. Un dépôt avec un commit peut être poussé tel quel
    (création du distant juste après).
    """
    if not is_repo(workdir):
        init(workdir)
    _git(workdir, "add", "-A")
    _git(workdir, "commit", "-q", "-m", message)
    return _git(workdir, "rev-parse", "--short", "HEAD").stdout.strip()


def _parse_branch_line(line: str) -> tuple[str | None, str | None, int, int]:
    head = line[3:]
    m = re.match(r"No commits yet on (\S+)", head)
    if m:
        return m.group(1), None, 0, 0
    if head.startswith("HEAD (no branch)"):
        return None, None, 0, 0
    branch, _, rest = head.partition("...")
    upstream = rest.split(" ")[0] if rest else None
    ahead = int(a.group(1)) if (a := re.search(r"ahead (\d+)", head)) else 0
    behind = int(b.group(1)) if (b := re.search(r"behind (\d+)", head)) else 0
    return branch.split(" ")[0] or None, upstream or None, ahead, behind


def status(workdir: Path) -> RepoStatus:
    if not is_repo(workdir):
        return RepoStatus(is_repo=False)
    raw = _git(workdir, "status", "--porcelain=v1", "-z", "-b", "--untracked-files=all").stdout
    entries = raw.split("\0")
    branch = upstream = None
    ahead = behind = 0
    files: list[FileChange] = []
    i = 0
    while i < len(entries):
        entry = entries[i]
        i += 1
        if not entry:
            continue
        if entry.startswith("## "):
            branch, upstream, ahead, behind = _parse_branch_line(entry)
            continue
        x, y, path = entry[0], entry[1], entry[3:]
        if x in "RC":
            i += 1  # chemin d'origine du renommage/de la copie
        if x == "?":
            kind = "nouveau"
        elif "U" in (x, y) or (x, y) in (("A", "A"), ("D", "D")):
            kind = "conflit"
        else:
            kind = _KINDS.get(x if x != " " else y, "modifié")
        files.append(FileChange(path, x, y, kind))
    remote = _git(workdir, "remote", "get-url", "origin", check=False).stdout.strip()
    has_commits = _git(workdir, "rev-parse", "--verify", "-q", "HEAD", check=False).returncode == 0
    return RepoStatus(True, branch, upstream, ahead, behind, remote, has_commits, files)


def _changed(workdir: Path) -> dict[str, FileChange]:
    return {f.path: f for f in status(workdir).files}


def diff(workdir: Path, path: str) -> str:
    """Différences d'un fichier modifié par rapport au dernier commit."""
    change = _changed(workdir).get(path)
    if change is None:
        raise GitOpsError(f"Fichier non modifié ou inconnu : {path}")
    if change.kind in ("nouveau", "ajouté") and change.index != "M":
        target = workdir / path
        data = target.read_bytes()[:MAX_DIFF_BYTES]
        if b"\0" in data:
            return f"Fichier binaire nouveau : {path}"
        lines = data.decode("utf-8", errors="replace").splitlines()
        return f"--- /dev/null\n+++ b/{path}\n" + "\n".join(f"+{line}" for line in lines)
    ref = "HEAD" if status(workdir).has_commits else "--cached"
    out = _git(workdir, "diff", ref, "--", path).stdout
    return out[:MAX_DIFF_BYTES]


def log(workdir: Path, limit: int = 10) -> list[Commit]:
    if not is_repo(workdir) or not status(workdir).has_commits:
        return []
    fmt = "%H%x1f%h%x1f%an%x1f%aI%x1f%s%x1e"
    out = _git(workdir, "log", f"-n{max(1, min(limit, 200))}", f"--pretty=format:{fmt}").stdout
    commits = []
    for record in out.split("\x1e"):
        parts = record.strip("\n").split("\x1f")
        if len(parts) == 5:
            commits.append(Commit(*parts))
    return commits


def commit(workdir: Path, message: str, paths: list[str]) -> str:
    """Commite uniquement ``paths`` (créations, modifications, suppressions). Retourne le hash court."""
    message = message.strip()
    if not message:
        raise GitOpsError("Message de commit vide")
    if not paths:
        raise GitOpsError("Aucun fichier sélectionné")
    changed = _changed(workdir)
    unknown = [p for p in paths if p not in changed]
    if unknown:
        raise GitOpsError(f"Fichiers non modifiés ou inconnus : {', '.join(unknown)}")
    _git(workdir, "add", "-A", "--", *paths)
    _git(workdir, "commit", "-m", message, "--", *paths)
    return _git(workdir, "rev-parse", "--short", "HEAD").stdout.strip()


def _result(proc: subprocess.CompletedProcess[str]) -> GitResult:
    return GitResult(proc.returncode == 0, (proc.stdout + proc.stderr).strip())


def fetch(workdir: Path) -> GitResult:
    return _result(_git(workdir, "fetch", "--prune", "origin", timeout=120, check=False))


def pull(workdir: Path) -> GitResult:
    """Récupère en avance rapide uniquement (jamais de fusion implicite)."""
    return _result(_git(workdir, "pull", "--ff-only", timeout=120, check=False))


def push(workdir: Path) -> GitResult:
    st = status(workdir)
    if not st.remote_url:
        return GitResult(False, "Aucun dépôt distant « origin » configuré")
    if st.upstream:
        return _result(_git(workdir, "push", timeout=180, check=False))
    if not st.branch:
        return GitResult(False, "Aucune branche courante")
    return _result(_git(workdir, "push", "-u", "origin", st.branch, timeout=180, check=False))


def set_remote_url(workdir: Path, url: str) -> None:
    url = url.strip()
    if not _URL.match(url) or url.startswith("-") or "::" in url:
        raise GitOpsError(f"Adresse de dépôt distant invalide : {url!r}")
    has_origin = _git(workdir, "remote", "get-url", "origin", check=False).returncode == 0
    _git(workdir, "remote", "set-url" if has_origin else "add", "origin", url)


def suggest_repo_name(slug: str, settings: GitSettings, series_dir: str | None = None) -> str:
    """Nom de dépôt proposé : ``livre-<dossier>`` ou ``peda-<niveaux>-<dossier>``.

    Le dossier de série (``series_dir``) qui contient le projet n'entre pas dans le nom.
    """
    parts = slug.split("~")
    if series_dir and len(parts) > 1 and parts[-2] == series_dir:
        del parts[-2]
    if parts[0] == settings.pedagogy_root and len(parts) > 1:
        levels = [p.lower() for p in parts[1:-1]]
        return settings.prefix_pedagogy + "-".join([*levels, parts[-1]])
    return settings.prefix_book + "-".join(parts)


def create_remote(
    workdir: Path,
    *,
    provider: str,
    owner: str,
    name: str,
    visibility: str = "private",
    gitlab_host: str | None = None,
) -> GitResult:
    """Crée le dépôt distant (gh / glab), le déclare comme ``origin`` et pousse."""
    if not _NAME.match(name) or not _OWNER.match(owner):
        raise GitOpsError(f"Nom de dépôt ou propriétaire invalide : {owner}/{name}")
    if visibility not in ("private", "internal", "public"):
        raise GitOpsError(f"Visibilité inconnue : {visibility}")
    if status(workdir).remote_url:
        raise GitOpsError("Ce projet a déjà un dépôt distant « origin »")
    if provider == "github":
        vis = "private" if visibility == "internal" else visibility
        proc = _run_cli(
            [
                "gh",
                "repo",
                "create",
                f"{owner}/{name}",
                f"--{vis}",
                "--source",
                str(workdir),
                "--remote",
                "origin",
                "--push",
            ]
        )
        return _result(proc)
    if provider == "gitlab":
        host = gitlab_host or "gitlab.com"
        with tempfile.TemporaryDirectory() as tmp:  # glab ne doit pas toucher au dépôt local
            proc = _run_cli(
                ["glab", "repo", "create", f"{owner}/{name}", f"--{visibility}"],
                cwd=tmp,
                env={**os.environ, "GITLAB_HOST": host},
            )
        if proc.returncode != 0:
            return _result(proc)
        set_remote_url(workdir, f"https://{host}/{owner}/{name}.git")
        return push(workdir)
    raise GitOpsError(f"Hébergeur inconnu : {provider}")


def auth_status(provider: str, host: str | None = None) -> AuthStatus:
    """Connexion du CLI gh (GitHub) ou glab (GitLab) pour ``host``."""
    tool = "gh" if provider == "github" else "glab"
    if shutil.which(tool) is None:
        return AuthStatus(False, "", f"{tool} n'est pas installé")
    hostname = host or ("github.com" if provider == "github" else "gitlab.com")
    proc = _run_cli([tool, "auth", "status", "--hostname", hostname])
    text = (proc.stdout + proc.stderr).strip()
    m = re.search(r"account (\S+)|Logged in to \S+ as (\S+)", text)
    account = next((g for g in (m.groups() if m else ()) if g), "")
    return AuthStatus(proc.returncode == 0, account, text.splitlines()[0] if text else "")


@dataclass(frozen=True)
class SyncState:
    """Écart local/distant d'un projet, sans réseau (relatif au dernier fetch)."""

    ahead: int | None = None  # commits à pousser ; None sans branche suivie
    behind: int | None = None  # commits à récupérer ; None sans branche suivie
    has_remote: bool = False


def sync_state(workdir: Path) -> SyncState:
    """Commits à pousser / à récupérer par rapport à la branche suivie, et présence d'un distant."""
    if not is_repo(workdir):
        return SyncState()
    has_remote = bool(_git(workdir, "remote", check=False).stdout.strip())
    proc = _git(workdir, "rev-list", "--left-right", "--count", "@{upstream}...HEAD", check=False)
    if proc.returncode != 0:
        return SyncState(None, None, has_remote)
    behind, ahead = (int(n) for n in proc.stdout.split())
    return SyncState(ahead, behind, has_remote)


def ahead_and_remote(workdir: Path) -> tuple[int | None, bool]:
    """(commits non poussés ou None sans branche suivie, présence d'un distant) — sans réseau."""
    st = sync_state(workdir)
    return st.ahead, st.has_remote


PROJECT_GIT_KEYS = ("provider", "owner", "repo_name", "visibility")


def save_project_git_settings(project_dir: Path, values: Mapping[str, str | None]) -> None:
    """Écrit les surcharges Git dans ``[git]`` du book.toml, commentaires préservés."""
    path = project_dir / "book.toml"
    doc = tomlkit.parse(path.read_text(encoding="utf-8"))
    table = doc.get("git")
    if table is None:
        table = tomlkit.table()
        doc["git"] = table
    for key in PROJECT_GIT_KEYS:
        if key not in values:
            continue
        value = values[key]
        if value in (None, ""):
            table.pop(key, None)
        else:
            table[key] = value
    if not table:
        doc.pop("git", None)
    path.write_text(tomlkit.dumps(doc), encoding="utf-8")


# --- Clonage et dépôts de l'hébergeur (socle : récupérer les livres d'une autre machine) ---


@dataclass(frozen=True)
class RemoteRepo:
    name: str
    url: str  # adresse de clonage HTTPS
    updated_at: str  # ISO 8601 (dernière activité)


def clone(dest: Path, url: str, branch: str | None = None) -> GitResult:
    """``git clone`` de ``url`` dans ``dest`` (qui ne doit pas exister encore)."""
    url = url.strip()
    if not _URL.match(url) or url.startswith("-") or "::" in url:
        raise GitOpsError(f"Adresse de dépôt distant invalide : {url!r}")
    if branch and (branch.startswith("-") or not _NAME.match(branch.replace("/", "-"))):
        raise GitOpsError(f"Nom de branche invalide : {branch!r}")
    if dest.exists():
        raise GitOpsError(f"Le dossier existe déjà : {dest}")
    dest.parent.mkdir(parents=True, exist_ok=True)
    args = ["clone", "--quiet", *(["--branch", branch] if branch else []), "--", url, dest.name]
    return _result(_git(dest.parent, *args, timeout=600, check=False))


def list_remote_repos(provider: str, owner: str, host: str | None = None) -> list[RemoteRepo]:
    """Dépôts de ``owner`` chez l'hébergeur, via ``gh`` (GitHub) ou ``glab`` (GitLab)."""
    if not _OWNER.match(owner):
        raise GitOpsError(f"Propriétaire invalide : {owner!r}")
    if provider == "github":
        if shutil.which("gh") is None:
            raise GitOpsError("gh n'est pas installé (https://cli.github.com)")
        proc = _run_cli(["gh", "repo", "list", owner, "--limit", "500", "--json", "name,url,updatedAt"])
        if proc.returncode != 0:
            raise GitOpsError(f"gh repo list : {(proc.stderr or proc.stdout).strip()}")
        rows = json.loads(proc.stdout or "[]")
        return [RemoteRepo(str(r["name"]), f"{r['url']}.git", str(r.get("updatedAt", ""))) for r in rows]
    if provider == "gitlab":
        if shutil.which("glab") is None:
            raise GitOpsError("glab n'est pas installé (https://gitlab.com/gitlab-org/cli)")
        proc = _run_cli(
            ["glab", "api", "projects?membership=true&simple=true&per_page=100&order_by=last_activity_at"],
            env={**os.environ, "GITLAB_HOST": host or "gitlab.com"},
        )
        if proc.returncode != 0:
            raise GitOpsError(f"glab api : {(proc.stderr or proc.stdout).strip()}")
        out: list[RemoteRepo] = []
        for r in json.loads(proc.stdout or "[]"):
            namespace = str((r.get("namespace") or {}).get("full_path", ""))
            if namespace.lower() != owner.lower():
                continue
            out.append(RemoteRepo(str(r["path"]), str(r["http_url_to_repo"]), str(r.get("last_activity_at", ""))))
        return out
    raise GitOpsError(f"Hébergeur inconnu : {provider}")
