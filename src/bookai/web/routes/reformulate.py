"""Endpoint de reformulation d'une sélection de texte via LLM local.

U3 (v0.12) : l'utilisateur sélectionne un passage dans le panneau source et
demande une reformulation. On reçoit un fragment LaTeX brut : avant l'appel
LLM, les commandes LaTeX et le math inline sont remplacés par des marqueurs
``__LATEX_TOKEN_N__`` (le prompt du moteur est déjà entraîné à les préserver,
et le garde-fou tokens du provider vérifie leur intégrité). Les marqueurs
sont restaurés dans la proposition avant le retour. Sans cette protection,
le LLM supprime typiquement ``\\emph{...}`` en reformulant (constaté en réel
avec qwen2.5:7b).
"""

from __future__ import annotations

import logging
import re
from collections import Counter

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from bookai.config import load_book_toml
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/projects/{slug}", tags=["reformulate"])

_LATEX_CMD_RE = re.compile(r"\\[a-zA-Z@]+")
# Fragment à proteger : math inline ($...$) ou commande LaTeX avec ses
# arguments optionnels/obligatoires simples (non imbriqués).
_PROTECT_RE = re.compile(r"\$[^$]*\$|\\[a-zA-Z@]+\*?(?:\[[^\]]*\])?(?:\{[^{}]*\})*")
_MAX_SELECTION_CHARS = 4000


def _protect_fragment(text: str) -> tuple[str, dict[str, str]]:
    """Remplace commandes LaTeX / math inline par des __LATEX_TOKEN_N__."""
    token_map: dict[str, str] = {}

    def _sub(m: re.Match[str]) -> str:
        token = f"__LATEX_TOKEN_{len(token_map)}__"
        token_map[token] = m.group(0)
        return token

    return _PROTECT_RE.sub(_sub, text), token_map


def _restore_fragment(text: str, token_map: dict[str, str]) -> str:
    """Restaure les fragments LaTeX dans la proposition LLM."""
    for token, original in token_map.items():
        text = text.replace(token, original)
    return text


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


class ReformulateRequest(BaseModel):
    """Sélection à reformuler + config LLM optionnelle."""

    text: str = Field(min_length=1, max_length=_MAX_SELECTION_CHARS)
    model: str = ""
    base_url: str = ""


class ReformulateResponse(BaseModel):
    """Proposition de reformulation (ou refus motivé)."""

    ok: bool
    proposal: str | None = None
    message: str | None = None


def _latex_commands_preserved(original: str, proposal: str) -> bool:
    """True si les commandes LaTeX sont identiques (multiset) avant/après."""
    return Counter(_LATEX_CMD_RE.findall(original)) == Counter(_LATEX_CMD_RE.findall(proposal))


@router.post("/reformulate", response_model=ReformulateResponse)
def reformulate_selection(
    slug: str,
    req: ReformulateRequest,
    settings: WebSettings = Depends(_get_settings),
) -> ReformulateResponse:
    """Reformule un fragment sélectionné (LLM local, mode reformulation)."""
    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    cfg = load_book_toml(project_dir / "book.toml")
    language = cfg.project.language or "fr"

    try:
        from latex_correct import LLMProvider
    except ImportError as exc:
        raise HTTPException(status_code=500, detail=f"latex-correct indisponible : {exc}") from exc

    kwargs: dict[str, str] = {}
    if req.model.strip():
        kwargs["model"] = req.model.strip()
    if req.base_url.strip():
        kwargs["base_url"] = req.base_url.strip()
    # Protection des fragments LaTeX par tokens : le garde-fou natif du
    # provider verifie leur integrite (presents, ordonnes, sans doublon).
    protected, token_map = _protect_fragment(req.text)

    provider = LLMProvider(language=language, mode="reformulation", **kwargs)
    try:
        suggestions = provider.check(protected, language)
    except Exception as exc:  # noqa: BLE001
        logger.warning("Reformulation échec : %s", exc)
        return ReformulateResponse(ok=False, message=f"LLM indisponible : {exc}")
    finally:
        provider.close()

    if not suggestions:
        return ReformulateResponse(
            ok=False,
            message="Aucune proposition (texte inchangé ou rejeté par les garde-fous du moteur).",
        )
    proposal = _restore_fragment(suggestions[0].replacements[0], token_map)
    # Ceinture + bretelles apres restauration.
    if not _latex_commands_preserved(req.text, proposal):
        return ReformulateResponse(
            ok=False,
            message="Proposition rejetée : les commandes LaTeX du fragment ont été altérées.",
        )
    return ReformulateResponse(ok=True, proposal=proposal)
