"""Socle : le dépôt Git de la racine des livres (``books_root``).

La racine (``~/Mes_Livres``) peut être elle-même un dépôt qui ne versionne que
les éléments communs (``_shared/``, ``_ressources/``, outils) ; chaque livre ou
projet pédagogique reste un dépôt autonome, exclu du socle par son
``.gitignore`` (liste blanche : ``/*`` puis ``!/_shared/``...).

Le socle tient l'inventaire ``projets.tsv`` (chemin, distant, branche de chaque
dépôt de projet) qui permet de tout recloner sur une autre machine
(``_outils/restaurer.sh``). Même format que ``_outils/inventaire.sh``.
"""

from __future__ import annotations

import logging
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path

from bookai import gitops
from bookai.git import git_branch, isolated_env
from bookai.user_settings import GitSettings
from bookai.web.scanner import MAX_DEPTH, find_project_dirs, is_ignored_name

logger = logging.getLogger(__name__)

INVENTORY_FILE = "projets.tsv"
INVENTORY_HEADER = "# chemin\turl_origin\tbranche"


@dataclass(frozen=True)
class InventoryEntry:
    path: str  # relatif à books_root, séparateur « / »
    url: str  # vide : pas de distant
    branch: str


@dataclass(frozen=True)
class SocleStatus:
    is_socle: bool
    repo: gitops.RepoStatus
    inventory_exists: bool = False
    inventory_stale: bool = False  # projets.tsv ne reflète plus les dépôts présents
    n_repos: int = 0
    without_remote: list[str] = field(default_factory=list)  # dépôts non restaurables
    without_repo: list[str] = field(default_factory=list)  # projets bookai sans .git
    not_excluded: list[str] = field(default_factory=list)  # projets que le socle versionnerait


def is_socle(books_root: Path) -> bool:
    return gitops.is_repo(books_root)


def _find_repos(directory: Path, depth: int) -> list[Path]:
    """Dépôts Git sous ``directory`` (sans descendre dans un dépôt)."""
    found: list[Path] = []
    try:
        children = sorted(directory.iterdir())
    except OSError as exc:
        logger.warning("Lecture impossible %s : %s", directory, exc)
        return found
    for d in children:
        if is_ignored_name(d.name) or d.is_symlink() or not d.is_dir():
            continue
        if gitops.is_repo(d):
            found.append(d)
        elif depth < MAX_DEPTH:
            found.extend(_find_repos(d, depth + 1))
    return found


def _rel(books_root: Path, d: Path) -> str:
    return d.resolve().relative_to(books_root.resolve()).as_posix()


def inventory(books_root: Path) -> list[InventoryEntry]:
    """Dépôts des projets sous ``books_root``, triés par chemin (ordre octet, comme ``LC_ALL=C sort``)."""

    def entry(d: Path) -> InventoryEntry:
        url = gitops._git(d, "remote", "get-url", "origin", check=False).stdout.strip()  # noqa: SLF001
        return InventoryEntry(_rel(books_root, d), url, git_branch(d) or "")

    with ThreadPoolExecutor(max_workers=8) as pool:
        entries = list(pool.map(entry, _find_repos(books_root, 1)))
    return sorted(entries, key=lambda e: e.path.encode())


def render_inventory(entries: list[InventoryEntry]) -> str:
    lines = [INVENTORY_HEADER, *(f"{e.path}\t{e.url}\t{e.branch}" for e in entries)]
    return "\n".join(lines) + "\n"


def write_inventory(books_root: Path) -> bool:
    """Réécrit ``projets.tsv`` si le socle existe et que le contenu a changé. True si écrit."""
    if not is_socle(books_root):
        return False
    target = books_root / INVENTORY_FILE
    content = render_inventory(inventory(books_root))
    if target.is_file() and target.read_text(encoding="utf-8") == content:
        return False
    target.write_text(content, encoding="utf-8")
    return True


def refresh_inventory_quietly(books_root: Path) -> None:
    """Variante sans erreur, appelée après une opération Git sur un projet."""
    try:
        write_inventory(books_root)
    except Exception as exc:  # noqa: BLE001 - l'inventaire ne doit jamais faire échouer l'opération
        logger.warning("Inventaire %s non mis à jour : %s", INVENTORY_FILE, exc)


def not_excluded(books_root: Path, paths: list[str]) -> list[str]:
    """Chemins de ``paths`` que le socle versionne ou versionnerait (non ignorés)."""
    if not paths:
        return []
    # check-ignore refuse GIT_LITERAL_PATHSPECS (cf. gitops._ENV) : appel direct.
    # Les chemins viennent du parcours du disque, jamais de l'interface.
    proc = subprocess.run(  # noqa: S603
        ["git", "check-ignore", "--", *(f"{p}/" for p in paths)],  # noqa: S607
        cwd=books_root,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
        env={**isolated_env(books_root), "LC_ALL": "C"},
    )
    if proc.returncode not in (0, 1):
        raise gitops.GitOpsError(f"git check-ignore : {proc.stderr.strip()}")
    ignored = {line.rstrip("/") for line in proc.stdout.splitlines()}
    return [p for p in paths if p not in ignored]


def status(books_root: Path) -> SocleStatus:
    repo = gitops.status(books_root)
    if not repo.is_repo:
        return SocleStatus(is_socle=False, repo=repo)
    entries = inventory(books_root)
    target = books_root / INVENTORY_FILE
    exists = target.is_file()
    stale = not exists or target.read_text(encoding="utf-8") != render_inventory(entries)
    projects = [_rel(books_root, d) for d in find_project_dirs(books_root)]
    repos = {e.path for e in entries}
    return SocleStatus(
        is_socle=True,
        repo=repo,
        inventory_exists=exists,
        inventory_stale=stale,
        n_repos=len(entries),
        without_remote=[e.path for e in entries if not e.url],
        without_repo=[p for p in projects if not any(p == r or p.startswith(f"{r}/") for r in repos)],
        not_excluded=not_excluded(books_root, sorted(repos | set(projects))),
    )


# --- Synchronisation multi-machines ----------------------------------------------
#
# Un livre écrit sur une autre machine arrive ici de deux façons : il figure déjà
# dans projets.tsv (poussé avec le socle) et il suffit de le cloner ; ou il n'a
# été poussé que chez l'hébergeur et on le découvre par son nom (préfixes
# ``livre-`` / ``peda-`` des réglages Git).


@dataclass(frozen=True)
class ProjectOp:
    """Résultat d'une opération sur un projet (clonage, pull)."""

    path: str
    success: bool
    output: str


@dataclass(frozen=True)
class UpdateReport:
    socle: gitops.GitResult | None  # None : le socle n'a pas de branche suivie
    restored: list[ProjectOp]
    inventory_updated: bool
    remotes: list[ProjectOp] = field(default_factory=list)  # clones dont « origin » a été aligné sur l'inventaire
    relocated: list[ProjectOp] = field(default_factory=list)  # clones déplacés au chemin de l'inventaire


@dataclass(frozen=True)
class RemoteCandidate:
    """Dépôt de l'hébergeur absent de l'inventaire : un livre à récupérer."""

    name: str
    url: str
    updated_at: str
    suggested_path: str
    exists_locally: bool


def read_inventory(books_root: Path) -> list[InventoryEntry]:
    """Lit ``projets.tsv`` (tel qu'il a été poussé, même s'il ne reflète plus le disque)."""
    target = books_root / INVENTORY_FILE
    if not target.is_file():
        return []
    entries: list[InventoryEntry] = []
    for line in target.read_text(encoding="utf-8").splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        parts = [c.strip() for c in line.split("\t")] + ["", ""]
        if parts[0]:
            entries.append(InventoryEntry(parts[0], parts[1], parts[2]))
    return entries


def safe_project_path(books_root: Path, rel: str) -> Path:
    """``books_root / rel`` si ``rel`` est un chemin relatif sain (sinon ``GitOpsError``)."""
    raw = rel.strip().replace("\\", "/")
    if not raw or raw.startswith("/") or Path(raw).is_absolute() or "\0" in raw:
        raise gitops.GitOpsError(f"Chemin de projet invalide : {rel!r}")
    parts = [p for p in raw.split("/") if p]
    if not parts:
        raise gitops.GitOpsError(f"Chemin de projet invalide : {rel!r}")
    if any(p in (".", "..") or is_ignored_name(p) for p in parts):
        raise gitops.GitOpsError(f"Chemin de projet invalide : {rel!r}")
    if len(parts) > MAX_DEPTH:
        raise gitops.GitOpsError(f"Chemin trop profond ({len(parts)} niveaux, maximum {MAX_DEPTH}) : {rel!r}")
    return books_root / Path(*parts)


def missing_entries(books_root: Path) -> list[InventoryEntry]:
    """Projets de ``projets.tsv`` absents du disque."""
    return [e for e in read_inventory(books_root) if not (books_root / e.path).exists()]


def restore_missing(books_root: Path) -> list[ProjectOp]:
    """Clone chaque projet de l'inventaire absent du disque (équivalent de ``restaurer.sh --livres``)."""
    ops: list[ProjectOp] = []
    for e in missing_entries(books_root):
        if not e.url:
            ops.append(ProjectOp(e.path, False, "aucun distant enregistré : impossible à restaurer"))
            continue
        try:
            dest = safe_project_path(books_root, e.path)
            r = gitops.clone(dest, e.url, e.branch or None)
            ops.append(ProjectOp(e.path, r.success, "cloné" if r.success else r.output))
        except gitops.GitOpsError as exc:
            ops.append(ProjectOp(e.path, False, str(exc)))
    return ops


_UPDATING = re.compile(r"Updating ([0-9a-f]+)\.\.([0-9a-f]+)")


def pull_summary(r: gitops.GitResult) -> str:
    """Résumé d'un ``git pull`` : « déjà à jour », « mis à jour a → b » ou la sortie d'erreur."""
    if not r.success:
        return r.output or "échec"
    if "Already up to date" in r.output or not r.output.strip():
        return "déjà à jour"
    m = _UPDATING.search(r.output)
    return f"mis à jour {m.group(1)} → {m.group(2)}" if m else r.output.strip().splitlines()[-1][:160]


def pull_all(books_root: Path) -> list[ProjectOp]:
    """``git pull --ff-only`` dans chaque dépôt de projet qui suit une branche distante."""

    def one(e: InventoryEntry) -> ProjectOp:
        d = books_root / e.path
        try:
            if not gitops.status(d).upstream:
                return ProjectOp(e.path, True, "ignoré : pas de branche suivie")
            return ProjectOp(e.path, *(lambda r: (r.success, pull_summary(r)))(gitops.pull(d)))
        except gitops.GitOpsError as exc:
            return ProjectOp(e.path, False, str(exc))

    entries = [e for e in inventory(books_root) if e.url]
    with ThreadPoolExecutor(max_workers=4) as pool:
        return list(pool.map(one, entries))


def realign_remotes(books_root: Path) -> list[ProjectOp]:
    """Aligne « origin » des clones présents sur l'URL de l'inventaire quand elle a changé.

    L'inventaire partagé fait foi pour l'adresse des dépôts (changement de propriétaire, transfert
    vers une organisation : l'ancienne adresse est redirigée mais l'inventaire serait réécrit avec
    elle par la machine restée en arrière). Un clone sans distant n'est pas touché.
    """
    ops: list[ProjectOp] = []
    for e in read_inventory(books_root):
        if not e.url:
            continue
        try:
            d = safe_project_path(books_root, e.path)
        except ValueError:
            continue
        if not gitops.is_repo(d):
            continue
        current = gitops.status(d).remote_url
        if not current or _norm_url(current) == _norm_url(e.url):
            continue
        try:
            gitops.set_remote_url(d, e.url)
            ops.append(ProjectOp(e.path, True, f"distant : {current} → {e.url}"))
        except gitops.GitOpsError as exc:
            ops.append(ProjectOp(e.path, False, str(exc)))
    return ops


def relocate_moved(books_root: Path) -> list[ProjectOp]:
    """Déplace au chemin de l'inventaire un clone présent ailleurs (même adresse distante).

    Cas d'un projet rangé dans un dossier de série sur une autre machine : sans cela, la
    restauration clonerait un doublon. Le clone est ensuite tiré (``pull --ff-only``) s'il suit
    une branche : ce pull apporte les liens symboliques recalculés au rangement.
    """
    from bookai import series_layout

    listed = read_inventory(books_root)
    listed_paths = {e.path for e in listed}
    elsewhere = {_norm_url(e.url): e.path for e in inventory(books_root) if e.url and e.path not in listed_paths}
    ops: list[ProjectOp] = []
    for e in listed:
        current = elsewhere.get(_norm_url(e.url)) if e.url else None
        if current is None or (books_root / e.path).exists():
            continue
        source = books_root / current
        try:
            dest = safe_project_path(books_root, e.path)
            users = series_layout.busy_processes(source)
            if users:
                raise gitops.GitOpsError(f"{current} en cours d'utilisation par : {', '.join(users)}")
            dest.parent.mkdir(parents=True, exist_ok=True)
            source.rename(dest)
        except (gitops.GitOpsError, OSError) as exc:
            ops.append(ProjectOp(e.path, False, str(exc)))
            continue
        _mark_series_folder(dest)
        series_layout.remove_if_empty(source.parent, books_root)
        note = f"déplacé depuis {current}"
        if gitops.status(dest).upstream:
            note += f" ; pull : {pull_summary(gitops.pull(dest))}"
        ops.append(ProjectOp(e.path, True, note))
    return ops


def _mark_series_folder(project_dir: Path) -> None:
    """Pose le marqueur de dossier de série si le projet déplacé est rangé dans le dossier de sa série."""
    from bookai import series_layout
    from bookai.config import load_book_toml

    try:
        cfg = load_book_toml(project_dir / "book.toml")
    except Exception:  # noqa: BLE001 - un book.toml illisible n'empêche pas le déplacement
        return
    series = series_layout.project_series(cfg)
    if series is not None and series_layout.series_folder_of(project_dir, cfg) is not None:
        series_layout.mark(project_dir.parent, series)
        parent = cfg.library.parent_collection
        if parent and project_dir.parent.parent.name == (
            cfg.library.parent_dir or series_layout.default_series_dir(parent)
        ):
            series_layout.mark(project_dir.parent.parent, parent)


def update(books_root: Path) -> UpdateReport:
    """Met à jour les projets : tire le socle, aligne les distants sur l'inventaire, déplace les clones
    rangés ailleurs, clone les projets de l'inventaire absents, régénère l'inventaire."""
    socle_result = gitops.pull(books_root) if gitops.status(books_root).upstream else None
    remotes = realign_remotes(books_root)
    relocated = relocate_moved(books_root)
    restored = restore_missing(books_root)
    return UpdateReport(socle_result, restored, write_inventory(books_root), remotes, relocated)


def _dirs_below(directory: Path, depth: int) -> list[Path]:
    """Dossiers intermédiaires (ni projets ni dépôts) sous ``directory``."""
    out: list[Path] = []
    if depth <= 0:
        return out
    try:
        children = sorted(directory.iterdir())
    except OSError:
        return out
    for d in children:
        if d.is_dir() and not d.is_symlink() and not is_ignored_name(d.name) and not gitops.is_repo(d):
            out.append(d)
            out.extend(_dirs_below(d, depth - 1))
    return out


def suggest_path(name: str, settings: GitSettings, books_root: Path) -> str:
    """Emplacement local proposé pour un dépôt nommé selon les préfixes de bookai.

    Inverse de :func:`gitops.suggest_repo_name` : ``livre-radio`` → ``radio`` ;
    ``peda-but-geii-fibre_optique`` → ``Pedagogie/BUT/GEII/fibre_optique`` en
    retrouvant les dossiers existants (les niveaux sont en minuscules dans le nom).
    """
    if settings.prefix_pedagogy and name.startswith(settings.prefix_pedagogy):
        rest = name[len(settings.prefix_pedagogy) :]
        peda_root = books_root / settings.pedagogy_root
        best: tuple[str, Path] | None = None
        if peda_root.is_dir():
            for d in _dirs_below(peda_root, MAX_DEPTH - 2):
                key = "-".join(p.lower() for p in d.relative_to(peda_root).parts) + "-"
                if rest.startswith(key) and len(rest) > len(key) and (best is None or len(key) > len(best[0])):
                    best = (key, d)
        if best is not None:
            return f"{_rel(books_root, best[1])}/{rest[len(best[0]) :]}"
        return f"{settings.pedagogy_root}/{rest}"
    if settings.prefix_book and name.startswith(settings.prefix_book):
        return name[len(settings.prefix_book) :]
    return name


def _norm_url(url: str) -> str:
    u = url.strip().lower().removesuffix(".git").rstrip("/")
    u = re.sub(r"^git@([^:]+):", r"https://\1/", u)
    return re.sub(r"^ssh://git@([^/]+)/", r"https://\1/", u)


def remote_candidates(books_root: Path, settings: GitSettings) -> list[RemoteCandidate]:
    """Dépôts de l'hébergeur (préfixes livre/peda) inconnus de l'inventaire : livres créés ailleurs."""
    if settings.provider == "github":
        owner = settings.github_owner or gitops.auth_status("github").account
        host = None
    else:
        owner = settings.gitlab_namespace
        host = settings.gitlab_host
    if not owner:
        raise gitops.GitOpsError("Compte de l'hébergeur non renseigné dans les réglages Git de bookai")
    known = {_norm_url(e.url) for e in [*inventory(books_root), *read_inventory(books_root)] if e.url}
    prefixes = tuple(p for p in (settings.prefix_book, settings.prefix_pedagogy) if p)
    out: list[RemoteCandidate] = []
    for r in gitops.list_remote_repos(settings.provider, owner, host):
        if (prefixes and not r.name.startswith(prefixes)) or _norm_url(r.url) in known:
            continue
        suggested = suggest_path(r.name, settings, books_root)
        out.append(RemoteCandidate(r.name, r.url, r.updated_at, suggested, (books_root / suggested).exists()))
    return sorted(out, key=lambda c: c.updated_at, reverse=True)


def clone_project(books_root: Path, url: str, rel: str) -> ProjectOp:
    """Clone ``url`` dans ``books_root/rel`` puis met l'inventaire à jour."""
    dest = safe_project_path(books_root, rel)
    rel_norm = dest.relative_to(books_root).as_posix()
    r = gitops.clone(dest, url)
    if r.success:
        refresh_inventory_quietly(books_root)
    return ProjectOp(rel_norm, r.success, "cloné" if r.success else r.output)


def find_socle(start: Path, max_up: int = 6) -> Path | None:
    """Socle englobant ``start`` : l'ancêtre le plus proche qui est un dépôt Git avec ``projets.tsv``."""
    p = start.resolve()
    for _ in range(max_up):
        parent = p.parent
        if parent == p:
            return None
        if is_socle(parent) and (parent / INVENTORY_FILE).is_file():
            return parent
        p = parent
    return None


def pull_socle(books_root: Path) -> gitops.GitResult | None:
    """``git pull --ff-only`` du socle ; ``None`` s'il n'y a pas de socle ou pas de branche suivie."""
    if not is_socle(books_root) or not gitops.status(books_root).upstream:
        return None
    return gitops.pull(books_root)


def _push_own_commit(books_root: Path, what: str, sha: str, ahead_before: int, push: bool) -> gitops.GitResult:
    """Pousse le commit ``sha`` que bookai vient de faire dans le socle, et lui seul.

    Le socle est partagé entre plusieurs sessions : s'il portait déjà des commits non poussés
    (``ahead_before``), un push les emporterait avec le nôtre ; on s'abstient et on le dit.
    """
    if not push:
        return gitops.GitResult(True, f"{what} ({sha}), non poussé (local)")
    if not gitops.status(books_root).upstream:
        return gitops.GitResult(True, f"{what} ({sha}) ; socle sans branche suivie, non poussé")
    if ahead_before:
        return gitops.GitResult(
            True, f"{what} ({sha}) ; le socle avait déjà {ahead_before} commit(s) non poussé(s) : non poussé"
        )
    pushed = gitops.push(books_root)
    if pushed.success:
        return gitops.GitResult(True, f"{what} ({sha}) et poussé")
    return gitops.GitResult(False, f"{what} ({sha}), push échoué : {pushed.output}")


def publish_inventory(books_root: Path, message: str, *, push: bool = True) -> gitops.GitResult | None:
    """Réécrit ``projets.tsv`` et, s'il a changé, le commite seul et le pousse (si branche suivie).

    ``None`` : pas de socle, ou inventaire déjà commité à l'identique. C'est ce qui
    fait connaître un nouveau projet (ou son nouveau distant) aux autres machines.
    ``push=False`` : commit local seulement. Jamais de push si le socle portait déjà des
    commits non poussés (ceux d'une autre session).
    """
    if not is_socle(books_root):
        return None
    try:
        write_inventory(books_root)
        st = gitops.status(books_root)
        if INVENTORY_FILE not in {f.path for f in st.files}:
            return None
        sha = gitops.commit(books_root, message, [INVENTORY_FILE])
        return _push_own_commit(books_root, "inventaire commité", sha, st.ahead, push)
    except gitops.GitOpsError as exc:
        return gitops.GitResult(False, f"inventaire : {exc}")


# --- Consignes des collections (specification_series.md § 13) -------------------

WHITELIST_BEGIN = "# >>> bookai : specs/ et styles/ des dossiers de collection (généré, ne pas modifier)"
WHITELIST_BEGIN_OLD = "# >>> bookai : specs/ des dossiers de collection (généré, ne pas modifier)"
COLLECTION_DIRS = ("specs", "styles")
WHITELIST_END = "# <<< bookai"


def collection_folders(books_root: Path) -> list[str]:
    """Dossiers de collection (marqués) qui ont un ``specs/`` ou un ``styles/``, relatifs à la racine, triés."""
    from bookai import series_layout

    root = books_root.resolve()
    found = [
        d
        for d in _dirs_below(root, MAX_DEPTH)
        if (d / series_layout.MARKER).is_file() and any((d / sub).is_dir() for sub in COLLECTION_DIRS)
    ]
    return sorted(_rel(root, d) for d in found)


def collection_whitelist(books_root: Path, folders: list[str] | None = None) -> list[str]:
    """Lignes du .gitignore du socle : ``<collection>/specs/``, ``<collection>/styles/`` et le marqueur.

    Chaque dossier parent est réinclus puis son contenu réexclu (``!/a/`` puis ``/a/*``) : les
    dépôts des livres qu'il contient restent hors du socle. ``folders`` : limiter aux dossiers de
    collection donnés (défaut : tous ceux du disque).
    """
    from bookai import series_layout

    lines: list[str] = []
    for rel in collection_folders(books_root) if folders is None else folders:
        parts = rel.split("/")
        for i in range(1, len(parts) + 1):
            prefix = "/".join(parts[:i])
            lines += [f"!/{prefix}/", f"/{prefix}/*"]
            if (books_root / prefix / series_layout.MARKER).is_file():
                lines.append(f"!/{prefix}/{series_layout.MARKER}")
        lines += [f"!/{rel}/{sub}/" for sub in COLLECTION_DIRS if (books_root / rel / sub).is_dir()]
    return list(dict.fromkeys(lines))


def _with_whitelist(text: str, lines: list[str]) -> str:
    """``text`` (un .gitignore) avec son bloc généré remplacé par ``lines`` ; le reste intact."""
    block = "\n".join([WHITELIST_BEGIN, *lines, WHITELIST_END]) + "\n" if lines else ""
    start = text.find(WHITELIST_BEGIN)
    if start == -1:
        start = text.find(WHITELIST_BEGIN_OLD)  # bloc écrit par bookai ≤ 1.6.9
    end = text.find(WHITELIST_END, max(start, 0))
    if start != -1 and end != -1:
        return text[:start] + block + text[end + len(WHITELIST_END) :].lstrip("\n")
    return text + ("\n" if text and not text.endswith("\n") else "") + block


def write_collection_whitelist(books_root: Path) -> bool:
    """Réécrit le bloc généré du .gitignore du socle s'il a changé. True si écrit."""
    target = books_root / ".gitignore"
    current = target.read_text(encoding="utf-8") if target.is_file() else ""
    new = _with_whitelist(current, collection_whitelist(books_root))
    if new == current:
        return False
    target.write_text(new, encoding="utf-8")
    return True


def _tracked_collection_folders(books_root: Path, folders: list[str]) -> list[str]:
    """Ceux des ``folders`` dont le marqueur est déjà dans HEAD (collections déjà publiées)."""
    from bookai import series_layout

    proc = gitops._git(books_root, "ls-tree", "-r", "--name-only", "HEAD", check=False)  # noqa: SLF001
    tracked = set(proc.stdout.splitlines()) if proc.returncode == 0 else set()
    return [f for f in folders if f"{f}/{series_layout.MARKER}" in tracked]


def new_collection_folders(books_root: Path, projects: list[Path]) -> list[str]:
    """Dossiers de collection pas encore publiés dans le socle qui contiennent l'un des ``projects``."""
    root = books_root.resolve()
    rels = [_rel(root, p) for p in projects]
    folders = [f for f in collection_folders(root) if any(r == f or r.startswith(f + "/") for r in rels)]
    tracked = set(_tracked_collection_folders(root, folders))
    return [f for f in folders if f not in tracked]


def _commit_only(books_root: Path, message: str, paths: list[str], gitignore: str) -> str | None:
    """Commite exactement ``paths`` (contenu du disque) et ``.gitignore`` = ``gitignore``, rien d'autre.

    Index temporaire bâti sur HEAD : ni l'index du socle (ce qu'une autre session a mis de côté),
    ni les autres modifications de ``.gitignore`` n'entrent dans le commit. Hash court, ou None
    si rien ne change.
    """
    import tempfile

    g = gitops._git  # noqa: SLF001
    proc = g(books_root, "rev-parse", "--verify", "-q", "HEAD", check=False)
    head = proc.stdout.strip() if proc.returncode == 0 else None  # None : socle sans commit
    with tempfile.TemporaryDirectory() as tmp:
        env = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        g(books_root, "read-tree", *(["HEAD"] if head else ["--empty"]), env=env)
        if paths:
            g(books_root, "add", "-A", "--", *paths, env=env)
        blob = g(books_root, "hash-object", "-w", "--stdin", input=gitignore).stdout.strip()
        g(books_root, "update-index", "--add", "--cacheinfo", f"100644,{blob},.gitignore", env=env)
        tree = g(books_root, "write-tree", env=env).stdout.strip()
    if head and tree == g(books_root, "rev-parse", "HEAD^{tree}").stdout.strip():
        return None
    parent = ["-p", head] if head else []
    commit = g(books_root, "commit-tree", tree, *parent, "-m", message).stdout.strip()
    g(books_root, "update-ref", "-m", f"commit: {message}", "HEAD", commit, *([head] if head else []))
    g(books_root, "reset", "-q", "--", ".gitignore", *paths)  # index du socle aligné sur ces chemins
    return g(books_root, "rev-parse", "--short", "HEAD").stdout.strip()


def publish_collection_specs(
    books_root: Path, message: str, *, folders: list[str] | None = None, push: bool = True
) -> gitops.GitResult | None:
    """Liste blanche à jour, puis commit (et push) des ``specs/``, ``styles/`` et marqueurs.

    ``folders`` : dossiers de collection à publier (défaut : tous). Seuls ces chemins et le bloc
    généré du ``.gitignore`` sont commités : les autres modifications du ``.gitignore``, de
    l'index ou des autres collections (le travail en cours d'une autre session) restent locales.
    ``push=False`` : commit local seulement ; jamais de push si le socle portait déjà des
    commits non poussés. ``None`` : pas de socle ou rien à commiter.
    """
    from bookai import series_layout

    if not is_socle(books_root):
        return None
    try:
        write_collection_whitelist(books_root)
        everything = collection_folders(books_root)
        chosen = everything if folders is None else [f for f in everything if f in set(folders)]
        paths = [
            *(f"{f}/{sub}" for f in chosen for sub in COLLECTION_DIRS),
            *(f"{f}/{series_layout.MARKER}" for f in chosen),
        ]
        for f in chosen:  # collection mère sans specs propres : son marqueur suit aussi
            parent = f.rsplit("/", 1)[0] if "/" in f else None
            if parent and (books_root / parent / series_layout.MARKER).is_file():
                paths.append(f"{parent}/{series_layout.MARKER}")
        paths = [p for p in dict.fromkeys(paths) if (books_root / p).exists()]
        published = sorted({*_tracked_collection_folders(books_root, everything), *chosen})
        head_gitignore = gitops._git(books_root, "show", "HEAD:.gitignore", check=False)  # noqa: SLF001
        base = head_gitignore.stdout if head_gitignore.returncode == 0 else ""
        gitignore = _with_whitelist(base, collection_whitelist(books_root, published))
        ahead = gitops.status(books_root).ahead
        sha = _commit_only(books_root, message, paths, gitignore)
        if sha is None:
            return None
        return _push_own_commit(books_root, "consignes commitées", sha, ahead, push)
    except gitops.GitOpsError as exc:
        return gitops.GitResult(False, f"consignes : {exc}")
