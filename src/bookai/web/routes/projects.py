"""Endpoints projets."""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from bookai.errors import GitError
from bookai.git import git_snapshot
from bookai.web.models import ProjectDetail, ProjectSummary
from bookai.web.scanner import get_project_detail, list_projects, resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects", tags=["projects"])


def _get_settings() -> WebSettings:
    # En production, injection via app.state. Pour les tests, override via Depends.
    from bookai.web.server import get_settings

    return get_settings()


@router.get("", response_model=list[ProjectSummary])
def list_all(settings: WebSettings = Depends(_get_settings)) -> list[ProjectSummary]:
    """Liste tous les projets bookai dans books_root."""
    return list_projects(settings.books_root)


@router.get("/{slug}", response_model=ProjectDetail)
def detail(slug: str, settings: WebSettings = Depends(_get_settings)) -> ProjectDetail:
    """Détail d'un projet par slug (nom du répertoire)."""
    result = get_project_detail(settings.books_root, slug)
    if result is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    return result


@router.delete("/{slug}/decisions")
def reset_decisions(
    slug: str,
    settings: WebSettings = Depends(_get_settings),
) -> dict[str, str | int]:
    """Supprime le fichier ``.latex-correct/decisions.json`` du projet.

    Apres reset, les suggestions precedemment rejetees seront a nouveau
    proposees lors d'une prochaine session de correction.
    """
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")

    decisions_file = project_dir / ".latex-correct" / "decisions.json"
    if not decisions_file.is_file():
        return {"status": "no-op", "message": "Aucun fichier decisions.json a supprimer"}

    try:
        bytes_removed = decisions_file.stat().st_size
        decisions_file.unlink()
    except OSError as exc:
        raise HTTPException(status_code=500, detail=f"Erreur suppression : {exc}") from exc
    return {"status": "ok", "bytes_removed": bytes_removed}


# ---------------------------------------------------------------------------
# v0.9.1 (I1) : snapshot Git en 1 clic.
# ---------------------------------------------------------------------------


class SnapshotRequest(BaseModel):
    """Message de commit optionnel pour le snapshot."""

    message: str | None = None


class SnapshotResponse(BaseModel):
    """Resultat d'un snapshot Git."""

    status: str  # "ok" | "clean"
    commit: str | None = None
    message: str | None = None


@router.post("/{slug}/snapshot", response_model=SnapshotResponse)
def snapshot(
    slug: str,
    req: SnapshotRequest | None = None,
    settings: WebSettings = Depends(_get_settings),
) -> SnapshotResponse:
    """Commit l'ensemble des modifications (`git add -A && git commit`).

    Si l'arbre est propre, retourne ``status="clean"`` sans rien committer.
    """
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")

    stamp = datetime.now(ZoneInfo("Europe/Paris")).strftime("%Y-%m-%d %H:%M")
    message = (req.message if req and req.message else None) or f"wip {stamp}"
    try:
        commit = git_snapshot(project_dir, message)
    except GitError as exc:
        raise HTTPException(status_code=500, detail=str(exc)) from exc
    if commit is None:
        return SnapshotResponse(status="clean")
    return SnapshotResponse(status="ok", commit=commit, message=message)


# ---------------------------------------------------------------------------
# v0.12 (A4) : allowlist de termes techniques (latex-correct.toml [terms]).
# ---------------------------------------------------------------------------


class AllowlistResponse(BaseModel):
    """Allowlist inline du projet + contexte."""

    terms: list[str] = Field(default_factory=list)
    config_path: str = "latex-correct.toml"
    config_exists: bool = False
    n_from_files: int = 0  # termes venant de allow_files (lecture seule ici)


class UpdateAllowlistRequest(BaseModel):
    """Remplacement complet de la liste inline ``[terms].allow``."""

    terms: list[str] = Field(default_factory=list)


@router.get("/{slug}/allowlist", response_model=AllowlistResponse)
def get_allowlist(
    slug: str,
    settings: WebSettings = Depends(_get_settings),
) -> AllowlistResponse:
    """Termes techniques jamais corrigés (``[terms].allow`` du latex-correct.toml)."""
    import tomllib

    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    cfg_file = project_dir / "latex-correct.toml"
    if not cfg_file.is_file():
        return AllowlistResponse()
    try:
        data = tomllib.loads(cfg_file.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise HTTPException(status_code=500, detail=f"Lecture config : {exc}") from exc
    terms_section = data.get("terms", {})
    inline = [str(t) for t in terms_section.get("allow", [])]
    n_files = 0
    for rel in terms_section.get("allow_files", []):
        p = project_dir / str(rel)
        if p.is_file():
            n_files += sum(1 for line in p.read_text(encoding="utf-8").splitlines() if line.split("#", 1)[0].strip())
    return AllowlistResponse(terms=sorted(inline), config_exists=True, n_from_files=n_files)


@router.put("/{slug}/allowlist", response_model=AllowlistResponse)
def put_allowlist(
    slug: str,
    req: UpdateAllowlistRequest,
    settings: WebSettings = Depends(_get_settings),
) -> AllowlistResponse:
    """Remplace ``[terms].allow`` en préservant le reste du latex-correct.toml."""
    import tomllib

    import tomli_w

    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    cfg_file = project_dir / "latex-correct.toml"
    data: dict[str, Any] = {}
    if cfg_file.is_file():
        try:
            data = tomllib.loads(cfg_file.read_text(encoding="utf-8"))
        except (OSError, tomllib.TOMLDecodeError) as exc:
            raise HTTPException(status_code=500, detail=f"Lecture config : {exc}") from exc
    terms = sorted({t.strip() for t in req.terms if t.strip()})
    data.setdefault("terms", {})["allow"] = terms
    tmp = cfg_file.with_suffix(".toml.tmp")
    tmp.write_text(tomli_w.dumps(data), encoding="utf-8")
    tmp.replace(cfg_file)
    return AllowlistResponse(terms=terms, config_exists=True)


# ---------------------------------------------------------------------------
# v0.5.3 : editeur des decisions persistees.
# ---------------------------------------------------------------------------


class DecisionEntry(BaseModel):
    """Une suggestion rejetee memorisee dans decisions.json."""

    text_hash: str
    original: str
    suggestion: str
    provider: str
    decided_at: str


class DecisionsResponse(BaseModel):
    """Contenu du fichier .latex-correct/decisions.json."""

    ignored: list[DecisionEntry] = Field(default_factory=list)
    accepted_terms: list[str] = Field(default_factory=list)


class UpdateDecisionsRequest(BaseModel):
    """Payload pour remplacer le contenu de decisions.json."""

    ignored: list[DecisionEntry] = Field(default_factory=list)
    accepted_terms: list[str] = Field(default_factory=list)


@router.get("/{slug}/decisions", response_model=DecisionsResponse)
def get_decisions(
    slug: str,
    settings: WebSettings = Depends(_get_settings),
) -> DecisionsResponse:
    """Retourne le contenu de ``.latex-correct/decisions.json``."""
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    decisions_file = project_dir / ".latex-correct" / "decisions.json"
    if not decisions_file.is_file():
        return DecisionsResponse()
    try:
        data = json.loads(decisions_file.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise HTTPException(status_code=500, detail=f"Lecture echec : {exc}") from exc
    return DecisionsResponse(
        ignored=[DecisionEntry(**e) for e in data.get("ignored", [])],
        accepted_terms=data.get("accepted_terms", []),
    )


@router.put("/{slug}/decisions")
def put_decisions(
    slug: str,
    req: UpdateDecisionsRequest,
    settings: WebSettings = Depends(_get_settings),
) -> dict[str, int]:
    """Remplace le contenu de ``.latex-correct/decisions.json`` (ecriture atomique)."""
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    out_dir = project_dir / ".latex-correct"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / "decisions.json"
    tmp = out.with_suffix(".json.tmp")
    payload = {
        "ignored": [e.model_dump() for e in req.ignored],
        "accepted_terms": list(req.accepted_terms),
    }
    tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(out)
    return {
        "ignored_count": len(req.ignored),
        "accepted_terms_count": len(req.accepted_terms),
    }
