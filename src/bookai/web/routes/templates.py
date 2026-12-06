"""Endpoints templates."""

from __future__ import annotations

import re
import shutil
from dataclasses import asdict
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from bookai import gitops, socle
from bookai.remote import create_project_remote
from bookai.templates.registry import TEMPLATES
from bookai.web.models import GitResultModel
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api", tags=["templates"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


class TemplateParamInfo(BaseModel):
    name: str
    label: str
    type: str
    default: Any
    description: str = ""
    choices: list[str] = Field(default_factory=list)
    min_value: int | None = None
    max_value: int | None = None


class TemplateInfo(BaseModel):
    id: str
    name: str
    description: str
    params: list[TemplateParamInfo]


@router.get("/templates", response_model=list[TemplateInfo])
def list_templates() -> list[TemplateInfo]:
    """Liste les templates de projet disponibles."""
    return [
        TemplateInfo(
            id=t.id,
            name=t.name,
            description=t.description,
            params=[
                TemplateParamInfo(
                    name=p.name,
                    label=p.label,
                    type=p.type,
                    default=p.default,
                    description=p.description,
                    choices=p.choices,
                    min_value=p.min_value,
                    max_value=p.max_value,
                )
                for p in t.params
            ],
        )
        for t in TEMPLATES.values()
    ]


class CreateProjectRequest(BaseModel):
    template_id: str
    slug: str = Field(..., min_length=1, max_length=64)
    params: dict[str, Any] = Field(default_factory=dict)


class CreateProjectResponse(BaseModel):
    slug: str
    path: str
    template_id: str
    # Création du dépôt distant (params.create_remote) ; None si non demandée
    remote: GitResultModel | None = None
    # Inventaire du socle commité et poussé ; None sans socle
    socle: GitResultModel | None = None


SLUG_RE = re.compile(r"^[a-z0-9_-]+$")


@router.post("/projects/create", response_model=CreateProjectResponse, status_code=201)
def create_project(
    req: CreateProjectRequest,
    settings: WebSettings = Depends(_get_settings),
) -> CreateProjectResponse:
    """Cree un nouveau projet a partir d'un template.

    Le projet est cree dans `{books_root}/{slug}/`. Le slug doit etre
    [a-z0-9_-]+ (pas d'espaces, pas de majuscules) pour rester compatible
    avec les URLs et les chemins de fichier portables.
    """
    if not SLUG_RE.match(req.slug):
        raise HTTPException(
            status_code=400,
            detail=f"Slug invalide : {req.slug}. Format attendu : [a-z0-9_-]+",
        )
    template = TEMPLATES.get(req.template_id)
    if template is None:
        raise HTTPException(status_code=404, detail=f"Template inconnu : {req.template_id}")

    project_dir = settings.books_root / req.slug
    if project_dir.exists():
        raise HTTPException(
            status_code=409,
            detail=f"Le repertoire {project_dir} existe deja",
        )

    settings.books_root.mkdir(parents=True, exist_ok=True)
    project_dir.mkdir(parents=True, exist_ok=False)

    try:
        template.generate(project_dir, req.params)
    except Exception as exc:  # noqa: BLE001
        shutil.rmtree(project_dir, ignore_errors=True)
        raise HTTPException(status_code=500, detail=f"Generation echec : {exc}") from exc

    # Dépôt distant au nom conventionnel (livre-<slug>...) ; un échec n'annule pas le projet.
    remote: GitResultModel | None = None
    if req.params.get("create_remote") and gitops.is_repo(project_dir):
        try:
            result = create_project_remote(project_dir, req.slug)
        except gitops.GitOpsError as exc:
            result = gitops.GitResult(False, str(exc))
        remote = GitResultModel(**asdict(result))
    # Le socle apprend le nouveau projet tout de suite (inventaire commité et poussé).
    inv = socle.publish_inventory(settings.books_root, f"inventaire : {req.slug}")

    return CreateProjectResponse(
        slug=req.slug,
        path=str(project_dir),
        template_id=req.template_id,
        remote=remote,
        socle=GitResultModel(**asdict(inv)) if inv else None,
    )
