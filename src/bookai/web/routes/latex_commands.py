"""Endpoints « commandes LaTeX du style » (I8, v0.16).

Alimentent la palette de commandes et l'autocomplétion de l'éditeur LaTeX :
définitions (``\\newcommand``, ``\\newtcolorbox``…) trouvées dans les styles
du livre et de ``_shared/``.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from bookai import latex_commands
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api", tags=["latex-commands"])


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


class LatexCommandInfo(BaseModel):
    """Une commande ou un environnement défini par le style."""

    name: str
    kind: str  # "command" | "environment"
    nargs: int
    optional: str | None = None
    file: str
    line: int
    section: str = ""
    doc: str = ""
    definer: str
    usage: str
    snippet: str
    body: str | None = None


class LatexCommandsResponse(BaseModel):
    files: list[str] = Field(default_factory=list)
    commands: list[LatexCommandInfo] = Field(default_factory=list)


def _to_info(cmd: latex_commands.LatexCommand) -> LatexCommandInfo:
    return LatexCommandInfo(
        name=cmd.name,
        kind=cmd.kind,
        nargs=cmd.nargs,
        optional=cmd.optional,
        file=cmd.file,
        line=cmd.line,
        section=cmd.section,
        doc=cmd.doc,
        definer=cmd.definer,
        usage=cmd.usage,
        snippet=cmd.snippet,
        body=cmd.body,
    )


@router.get("/projects/{slug}/latex-commands", response_model=LatexCommandsResponse)
def project_latex_commands(
    slug: str,
    settings: WebSettings = Depends(_get_settings),
) -> LatexCommandsResponse:
    """Commandes et environnements disponibles dans un livre (styles du livre + _shared utilisés)."""
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    files = latex_commands.project_definition_files(project_dir, settings.books_root)
    cmds = latex_commands.scan_paths(files)
    return LatexCommandsResponse(files=[d for _, d in files], commands=[_to_info(c) for c in cmds])


@router.get("/shared/latex-commands", response_model=LatexCommandsResponse)
def shared_latex_commands(
    settings: WebSettings = Depends(_get_settings),
) -> LatexCommandsResponse:
    """Commandes et environnements définis par les styles de ``_shared/``."""
    files = latex_commands.shared_definition_files(settings.books_root)
    cmds = latex_commands.scan_paths(files)
    return LatexCommandsResponse(files=[d for _, d in files], commands=[_to_info(c) for c in cmds])
