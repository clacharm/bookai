"""Endpoint « Apparence » : palette du livre + fichiers de style.

L2 (v0.13). Convention observee dans ~/Mes_Livres :

- ``livre-couleur.sty`` (par livre) : 9 slots ``\\definecolor{colX}{HTML}{HEX}``
  qui pilotent toutes les couleurs du style ;
- ``livre-commun.sty`` : style canonique partage (_shared), jamais modifie
  pour changer le look d'un livre ;
- option ``ereader`` du style commun pour les liseuses (cf. compilation L1).

La palette est editable slot par slot (PUT) ; les autres ``.sty`` du projet
sont listes et editables via la route fichiers (extension .sty autorisee).
"""

from __future__ import annotations

import re
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api/projects/{slug}", tags=["appearance"])

_DEFINECOLOR_RE = re.compile(r"\\definecolor\{([A-Za-z@]+)\}\{HTML\}\{([0-9A-Fa-f]{6})\}")
_HEX_RE = re.compile(r"^[0-9A-Fa-f]{6}$")
_PALETTE_FILE = "livre-couleur.sty"


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


def _project_dir(slug: str, settings: WebSettings) -> Path:
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    return project_dir


class ColorSlot(BaseModel):
    name: str
    hex: str


class StyFile(BaseModel):
    path: str  # relatif au projet (source=project) ou a _shared (source=shared)
    source: str  # "project" | "shared"
    editable: bool
    link_target: str | None = None  # I8 : fichier du projet en lien symbolique vers _shared/<nom>


class AppearanceResponse(BaseModel):
    palette_file: str | None = None  # None si le livre n'a pas de livre-couleur.sty
    palette: list[ColorSlot] = Field(default_factory=list)
    sty_files: list[StyFile] = Field(default_factory=list)


class UpdatePaletteRequest(BaseModel):
    colors: dict[str, str] = Field(default_factory=dict)  # name -> hex (6 digits)


def _project_sty(p: Path, shared_dir: Path) -> StyFile:
    """Un .sty du projet ; s'il pointe vers _shared, il s'édite là-bas (I8)."""
    if p.is_symlink():
        real = p.resolve()
        if real.is_relative_to(shared_dir.resolve()):
            target = real.relative_to(shared_dir.resolve()).as_posix()
            return StyFile(path=p.name, source="project", editable=False, link_target=target)
    return StyFile(path=p.name, source="project", editable=True)


@router.get("/appearance", response_model=AppearanceResponse)
def get_appearance(
    slug: str,
    settings: WebSettings = Depends(_get_settings),
) -> AppearanceResponse:
    """Palette du livre + fichiers .sty (projet et partagés)."""
    project_dir = _project_dir(slug, settings)
    shared_dir = settings.books_root / "_shared"

    palette: list[ColorSlot] = []
    palette_file: str | None = None
    couleur = project_dir / _PALETTE_FILE
    if couleur.is_file():
        palette_file = _PALETTE_FILE
        for m in _DEFINECOLOR_RE.finditer(couleur.read_text(encoding="utf-8")):
            palette.append(ColorSlot(name=m.group(1), hex=m.group(2).upper()))

    sty_files = [_project_sty(p, shared_dir) for p in sorted(project_dir.glob("*.sty"))]
    if shared_dir.is_dir():
        sty_files += [StyFile(path=p.name, source="shared", editable=False) for p in sorted(shared_dir.glob("*.sty"))]

    return AppearanceResponse(palette_file=palette_file, palette=palette, sty_files=sty_files)


@router.put("/appearance/palette", response_model=AppearanceResponse)
def put_palette(
    slug: str,
    req: UpdatePaletteRequest,
    settings: WebSettings = Depends(_get_settings),
) -> AppearanceResponse:
    """Met à jour les slots de couleur dans ``livre-couleur.sty``.

    Seuls les slots déjà présents dans le fichier sont modifiables (pas
    d'ajout : le style commun attend exactement ces noms). Écriture atomique.
    """
    project_dir = _project_dir(slug, settings)
    couleur = project_dir / _PALETTE_FILE
    if not couleur.is_file():
        raise HTTPException(status_code=404, detail=f"{_PALETTE_FILE} absent de ce livre")

    for name, hexval in req.colors.items():
        if not _HEX_RE.match(hexval):
            raise HTTPException(status_code=400, detail=f"Hex invalide pour {name} : {hexval}")

    content = couleur.read_text(encoding="utf-8")
    existing = {m.group(1) for m in _DEFINECOLOR_RE.finditer(content)}
    unknown = set(req.colors) - existing
    if unknown:
        raise HTTPException(status_code=400, detail=f"Slots inconnus : {sorted(unknown)}")

    def _sub(m: re.Match[str]) -> str:
        name = m.group(1)
        if name in req.colors:
            return f"\\definecolor{{{name}}}{{HTML}}{{{req.colors[name].upper()}}}"
        return m.group(0)

    new_content = _DEFINECOLOR_RE.sub(_sub, content)
    tmp = couleur.with_suffix(".sty.tmp")
    tmp.write_text(new_content, encoding="utf-8")
    tmp.replace(couleur)
    return get_appearance(slug, settings)
