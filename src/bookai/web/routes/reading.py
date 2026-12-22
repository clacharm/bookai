"""Lecture annotée par source et cycle estimation → proposition → validation."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import date
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from bookai import ai_models, ai_review, ai_settings, reading
from bookai.web.routes.notes import _project
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api", tags=["reading-ai"])
_apply_lock = threading.Lock()


def _settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


@router.get("/settings/ai")
def settings_ai() -> dict[str, Any]:
    config = ai_settings.load()
    return {"profiles": [{**p.model_dump(), "key_set": bool(ai_settings.key_for(p))} for p in config.profiles]}


@router.put("/settings/ai")
def save_settings_ai(body: ai_settings.AISettings) -> dict[str, Any]:
    ai_settings.save(body)
    return settings_ai()


class ModelListRequest(BaseModel):
    provider: str = Field(pattern=r"^(anthropic|openai|ollama|compatible)$")
    base_url: str = Field(default="", max_length=500)
    # Profil dont la clé enregistrée (ou la variable d'environnement) sert à défaut de `key`.
    profile_id: str = Field(default="", max_length=60)
    # Clé saisie mais pas encore enregistrée ; jamais renvoyée.
    key: str = Field(default="", max_length=1000)


@router.post("/settings/ai/models")
def list_ai_models(body: ModelListRequest) -> dict[str, Any]:
    """Modèles du fournisseur, pour pré-remplir un profil (identifiant, limites, tarifs connus)."""
    key = body.key.strip()
    if not key:
        stored = next((p for p in ai_settings.load().profiles if p.id == body.profile_id), None)
        probe = stored.model_copy(update={"provider": body.provider}) if stored else None
        if probe is None and body.provider in {"anthropic", "openai"}:
            probe = ai_settings.AIProfile(id="probe", label="probe", provider=body.provider)  # type: ignore[arg-type]
        key = ai_settings.key_for(probe) if probe else ""
    if not key and body.provider in {"anthropic", "openai"}:
        raise HTTPException(400, "Saisissez d'abord la clé API du profil")
    if body.provider == "compatible" and not body.base_url.strip():
        raise HTTPException(400, "Indiquez l'adresse de l'API (par exemple https://…/v1)")
    try:
        models = ai_models.list_models(body.provider, body.base_url, key)
    except ai_models.ModelListError as exc:
        raise HTTPException(502, str(exc)) from exc
    return {"models": [m.model_dump() for m in models]}


class KeyWrite(BaseModel):
    value: str = Field(max_length=1000)


@router.put("/settings/ai/{profile_id}/key")
def save_key(profile_id: str, body: KeyWrite) -> dict[str, bool]:
    if profile_id not in {p.id for p in ai_settings.load().profiles}:
        raise HTTPException(404, "Profil introuvable")
    ai_settings.save_key(profile_id, body.value)
    return {"saved": True}


def _source(project: Path, path: str) -> Path:
    try:
        return reading.source_path(project, path)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


class SourceNote(BaseModel):
    path: str
    content: str = Field(default="", max_length=200000)
    # Version lue avant modification ; absente : écriture sans contrôle.
    base_version: str | None = None


@router.get("/projects/{slug}/reading/note")
def get_note(slug: str, path: str, settings: WebSettings = Depends(_settings)) -> dict[str, str]:
    project = _project(slug, settings)
    _source(project, path)
    try:
        note = reading.note_path(project, path)
    except ValueError as exc:
        raise HTTPException(400, "Chemin de note invalide") from exc
    content, version = reading.read_note(note)
    return {
        "path": note.relative_to(project).as_posix(),
        "content": content if version else reading.note_template(path),
        "version": version,
    }


@router.put("/projects/{slug}/reading/note")
def put_note(slug: str, body: SourceNote, settings: WebSettings = Depends(_settings)) -> dict[str, str]:
    project = _project(slug, settings)
    _source(project, body.path)
    try:
        path = reading.note_path(project, body.path)
    except ValueError as exc:
        raise HTTPException(400, "Chemin de note invalide") from exc
    try:
        version = reading.save_note(path, body.content, body.base_version)
    except reading.NoteConflictError as exc:
        raise HTTPException(409, exc.detail()) from exc
    return {"saved": path.relative_to(project).as_posix(), "version": version}


@router.get("/projects/{slug}/reading/page-sources")
def page_sources(slug: str, pdf: str, settings: WebSettings = Depends(_settings)) -> dict[str, Any]:
    project = _project(slug, settings)
    path = (project / pdf).resolve()
    if not path.is_relative_to(project.resolve()) or path.suffix != ".pdf" or not path.is_file():
        raise HTTPException(400, "PDF invalide")
    try:
        pages, lines = reading.scan_synctex(project, path)
    except (OSError, ValueError):
        pages, lines = {}, {}
    return {"pages": pages, "lines": lines, "available": bool(pages)}


def _pdf(project: Path, pdf: str) -> Path:
    path = (project / pdf).resolve()
    if not path.is_relative_to(project.resolve()) or path.suffix != ".pdf" or not path.is_file():
        raise HTTPException(400, "PDF invalide")
    return path


@router.get("/projects/{slug}/reading/synctex/view")
def synctex_view(
    slug: str, pdf: str, path: str, line: int, settings: WebSettings = Depends(_settings)
) -> dict[str, Any]:
    """Source → PDF : page et boîte (points, depuis le haut gauche) de la ligne ; ``found`` faux sinon."""
    project = _project(slug, settings)
    target = _pdf(project, pdf)
    _source(project, path)
    box = reading.synctex_view(project, target, path, line)
    return {"found": False} if box is None else {"found": True, **box}


@router.get("/projects/{slug}/reading/synctex/edit")
def synctex_edit(
    slug: str, pdf: str, page: int, x: float, y: float, settings: WebSettings = Depends(_settings)
) -> dict[str, Any]:
    """PDF → source : fichier .tex du projet et ligne sous le point (page, x, y en points)."""
    project = _project(slug, settings)
    hit = reading.synctex_edit(project, _pdf(project, pdf), page, x, y)
    return {"found": False} if hit is None else {"found": True, **hit}


class ReviewRequest(BaseModel):
    path: str
    profile_id: str
    context_paths: list[str] = Field(default_factory=list, max_length=12)


class SendRequest(ReviewRequest):
    fingerprint: str


def _prepare(project: Path, body: ReviewRequest) -> tuple[ai_settings.AIProfile, str, str, dict[str, Any], list[str]]:
    source = _source(project, body.path).read_text(encoding="utf-8")
    try:
        note = reading.note_path(project, body.path)
        if not note.is_file():
            raise ValueError("Enregistrez d'abord les notes pour ce fichier")
        notes = note.read_text(encoding="utf-8")
        context = {
            p: _source(project, p).read_text(encoding="utf-8")
            for p in sorted(set(body.context_paths))
            if p != body.path
        }
        if len(source) + len(notes) + sum(map(len, context.values())) > 500000:
            raise ValueError("Envoi trop volumineux (500 000 caractères maximum)")
        profile = next((p for p in ai_settings.load().profiles if p.id == body.profile_id), None)
        if profile is None or not profile.model.strip():
            raise ValueError("Configurez le modèle de ce profil dans les réglages IA")
        if profile.provider != "ollama" and not ai_settings.key_for(profile):
            raise ValueError("Clé API manquante dans les réglages IA")
        items = reading.todo_items(notes)
        user = ai_review.prompt(source, body.path, notes, context, project.name, items)
        estimate = ai_review.estimate(profile, user)
        fingerprint = reading.digest(user + profile.model_dump_json() + reading.digest(ai_settings.key_for(profile)))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return (
        profile,
        source,
        user,
        {
            **estimate,
            "fingerprint": fingerprint,
            "files": [body.path, note.relative_to(project).as_posix(), *context],
            "items": items,
        },
        items,
    )


@router.post("/projects/{slug}/reading/estimate")
def estimate(slug: str, body: ReviewRequest, settings: WebSettings = Depends(_settings)) -> dict[str, Any]:
    return _prepare(_project(slug, settings), body)[3]


def _review_path(project: Path, review_id: str) -> Path:
    try:
        valid = str(uuid.UUID(review_id))
    except ValueError as exc:
        raise HTTPException(400, "Identifiant invalide") from exc
    path = project / "build" / "bookai-review" / f"{valid}.json"
    if not path.resolve().is_relative_to(project.resolve()):
        raise HTTPException(400, "Dossier de révision hors du projet")
    return path


@router.post("/projects/{slug}/reading/propose")
def propose(slug: str, body: SendRequest, settings: WebSettings = Depends(_settings)) -> dict[str, Any]:
    project = _project(slug, settings)
    profile, original, user, estimate, items = _prepare(project, body)
    if body.fingerprint != estimate["fingerprint"]:
        raise HTTPException(409, "Les notes, sources ou réglages ont changé : relancez l'estimation")
    review_id = str(uuid.uuid4())
    path = _review_path(project, review_id)
    try:
        reply = ai_review.ask(profile, ai_settings.key_for(profile), user)
    except ValueError as exc:
        raise HTTPException(502, str(exc)) from exc
    result = {
        "id": review_id,
        "path": body.path,
        "profile": profile.model_dump(),
        "original": original,
        "content": reply.content,
        "summary": reply.summary,
        "source_hash": reading.digest(original),
        "diff": ai_review.diff(body.path, original, reply.content),
        "usage": reply.usage,
        "estimate": estimate,
        "status": "pending",
        # Dialogue : consignes envoyées, consignes traitées, échanges rejoués dans les relances.
        "items": items,
        "handled": [n for n in reply.handled if n <= len(items)],
        "request": user,
        "history": [],
        "last_raw": reply.raw,
        "turns": [
            {"role": "user", "text": f"Notes envoyées ({len(items)} consigne(s) à traiter)."},
            {"role": "assistant", "text": reply.summary},
        ],
    }
    ai_settings.private_write(path, json.dumps(result, ensure_ascii=False))
    return result


@router.get("/projects/{slug}/reading/reviews")
def list_reviews(slug: str, settings: WebSettings = Depends(_settings)) -> list[dict[str, Any]]:
    project = _project(slug, settings)
    folder = _review_path(project, str(uuid.uuid4())).parent
    return [
        json.loads(p.read_text())
        for p in sorted(folder.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        if p.is_file() and not p.is_symlink()
    ][:50]


class FollowUp(BaseModel):
    message: str = Field(min_length=1, max_length=20000)
    # Absent : estimation seule ; présent : envoi, s'il correspond à l'estimation.
    fingerprint: str = ""


def _load_pending(project: Path, review_id: str) -> tuple[Path, dict[str, Any]]:
    path = _review_path(project, review_id)
    if not path.is_file():
        raise HTTPException(404, "Proposition introuvable")
    review = json.loads(path.read_text())
    if review["status"] != "pending":
        raise HTTPException(409, "Proposition déjà traitée")
    if "request" not in review:
        raise HTTPException(409, "Proposition antérieure au dialogue : relancez une demande")
    return path, review


@router.post("/projects/{slug}/reading/reviews/{review_id}/followup")
def followup(slug: str, review_id: str, body: FollowUp, settings: WebSettings = Depends(_settings)) -> dict[str, Any]:
    """Relance : l'auteur répond à la proposition ; le modèle renvoie le fichier entier à jour."""
    project = _project(slug, settings)
    path, review = _load_pending(project, review_id)
    profile = next((p for p in ai_settings.load().profiles if p.id == review["profile"]["id"]), None)
    if profile is None:
        raise HTTPException(400, "Le profil IA de cette proposition n'existe plus")
    target = _source(project, review["path"])
    if reading.digest(target.read_text(encoding="utf-8")) != review["source_hash"]:
        raise HTTPException(409, "Le fichier a changé depuis la demande : relancez une demande")
    history = [*map(tuple, review["history"]), (review["last_raw"], body.message)]
    text = review["request"] + "".join(a + f for a, f in history)
    try:
        estimate = ai_review.estimate(profile, text)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    key = ai_settings.key_for(profile)
    fingerprint = reading.digest(text + profile.model_dump_json() + reading.digest(key))
    if not body.fingerprint:
        return {**estimate, "fingerprint": fingerprint}
    if body.fingerprint != fingerprint:
        raise HTTPException(409, "La proposition ou les réglages ont changé : relancez l'estimation")
    try:
        reply = ai_review.ask(profile, key, review["request"], history)
    except ValueError as exc:
        raise HTTPException(502, str(exc)) from exc
    with _apply_lock:
        review["history"] = [list(h) for h in history]
        review["last_raw"] = reply.raw
        review["content"] = reply.content
        review["summary"] = reply.summary
        review["handled"] = [n for n in reply.handled if n <= len(review["items"])]
        review["diff"] = ai_review.diff(review["path"], review["original"], reply.content)
        review["turns"] += [{"role": "user", "text": body.message}, {"role": "assistant", "text": reply.summary}]
        review["usage"] = reply.usage
        ai_settings.private_write(path, json.dumps(review, ensure_ascii=False))
    return review


class Decision(BaseModel):
    accept: bool


@router.post("/projects/{slug}/reading/reviews/{review_id}")
def decide(slug: str, review_id: str, body: Decision, settings: WebSettings = Depends(_settings)) -> dict[str, Any]:
    project = _project(slug, settings)
    path = _review_path(project, review_id)
    with _apply_lock:
        if not path.is_file():
            raise HTTPException(404, "Proposition introuvable")
        review = json.loads(path.read_text())
        if review["status"] != "pending":
            raise HTTPException(409, "Proposition déjà traitée")
        if body.accept:
            target = _source(project, review["path"])
            if reading.digest(target.read_text(encoding="utf-8")) != review["source_hash"]:
                raise HTTPException(
                    409, "Le fichier a changé depuis la demande : conservez vos modifications et relancez"
                )
            ai_settings.private_write(target, review["content"])
            moved = _mark_handled(project, review)
        review["status"] = "accepted" if body.accept else "rejected"
        ai_settings.private_write(path, json.dumps(review, ensure_ascii=False))
    return {"status": review["status"], "path": review["path"], "moved": moved if body.accept else 0}


def _mark_handled(project: Path, review: dict[str, Any]) -> int:
    """Consignes traitées par la proposition acceptée : « À traiter » → « Traité », datées."""
    items, handled = review.get("items") or [], review.get("handled") or []
    chosen = [items[n - 1] for n in handled if 0 < n <= len(items)]
    if not chosen:
        return 0
    note = reading.note_path(project, review["path"])
    if not note.is_file():
        return 0
    model = review["profile"].get("label") or review["profile"].get("model", "IA")
    stamp = f"→ {date.today():%d/%m/%Y} : traité par l'IA ({model}), proposition acceptée."
    with reading.note_lock:  # relire et réécrire sans enregistrement intercalé
        text = reading.read_note(note)[0]
        updated = reading.mark_done(text, chosen, stamp)
        if updated == text:
            return 0
        reading.save_note(note, updated)
    return sum(1 for c in chosen if c not in reading.todo_items(updated))
