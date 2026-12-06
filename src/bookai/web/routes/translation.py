"""Traduction d'un projet : modèles et liens, état, glossaire et style, estimation, traduction, revue, copie."""

from __future__ import annotations

import re
import threading
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from starlette.concurrency import run_in_threadpool

from bookai import ai_models, ai_settings
from bookai.compile_lock import CompileBusy, compile_slot
from bookai.errors import LatexCompileError
from bookai.translation import build as build_mod
from bookai.translation import engine
from bookai.translation.catalog import CLAUDE_SUGGESTED, catalog, claude_label, default_fallbacks, profile_for_model
from bookai.translation.render import plain, render
from bookai.translation.units import fix_pasted, latex_problems, protect, split, units_of
from bookai.translation.workspace import STATUSES, TranslationError, Workspace
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

router = APIRouter(prefix="/api", tags=["translation"])
_RUNNING: set[str] = set()
_JOBS: dict[str, dict[str, Any]] = {}  # tâche de fond par projet : avancement, demande d'arrêt
_LOCK = threading.Lock()


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


def _workspace(settings: WebSettings, slug: str, lang: str) -> Workspace:
    project = resolve_project_dir(settings.books_root, slug)
    if project is None:
        raise HTTPException(status_code=404, detail=f"Projet introuvable : {slug}")
    try:
        return Workspace(project, lang)
    except TranslationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


def _profile(profile_id: str) -> tuple[ai_settings.AIProfile, str]:
    profile = next((p for p in ai_settings.load().profiles if p.id == profile_id), None)
    if profile is None:
        raise HTTPException(status_code=404, detail=f"Profil IA inconnu : {profile_id}")
    if not profile.model:
        raise HTTPException(status_code=400, detail="Choisissez le modèle de ce profil dans Réglages → IA")
    key = ai_settings.key_for(profile)
    if profile.provider in {"anthropic", "openai"} and not key:
        raise HTTPException(status_code=400, detail=f"Aucune clé API pour {profile.label} : Réglages → IA")
    return profile, key


def _fail(exc: TranslationError) -> HTTPException:
    return HTTPException(status_code=400, detail=str(exc))


class ModelChoice(BaseModel):
    """Profil (clé, adresse) et, au besoin, un autre modèle que le sien avec ses tarifs."""

    profile_id: str
    model: str | None = Field(default=None, max_length=200)
    input_price: float | None = Field(default=None, ge=0, le=10_000)
    output_price: float | None = Field(default=None, ge=0, le=10_000)


def _chosen(body: ModelChoice) -> tuple[ai_settings.AIProfile, str]:
    profile, key = _profile(body.profile_id)
    try:
        return (
            profile_for_model(profile, body.model, input_price=body.input_price, output_price=body.output_price),
            key,
        )
    except TranslationError as exc:
        raise _fail(exc) from exc


@router.get("/translation/profiles/{profile_id}/models")
def live_models(profile_id: str) -> dict[str, Any]:
    """Modèles que la clé du profil donne réellement (liste du fournisseur, comme Réglages → IA)."""
    profile = next((p for p in ai_settings.load().profiles if p.id == profile_id), None)
    if profile is None:
        raise HTTPException(status_code=404, detail=f"Profil IA inconnu : {profile_id}")
    try:
        found = ai_models.list_models(profile.provider, profile.base_url, ai_settings.key_for(profile))
    except ai_models.ModelListError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
    return {"models": [m.model_dump() for m in found]}


@router.get("/translation/models")
def models() -> dict[str, Any]:
    """Profils IA utilisables (sans clé), liens des fournisseurs, modèles conseillés, sites de traduction."""
    profiles = [
        {**p.model_dump(), "key_set": bool(ai_settings.key_for(p)) or p.provider in {"ollama", "compatible"}}
        for p in ai_settings.load().profiles
    ]
    return {"profiles": profiles, **catalog()}


@router.get("/projects/{slug}/translation")
def status(slug: str, lang: str = Query("fr"), settings: WebSettings = Depends(_get_settings)) -> dict[str, Any]:
    ws = _workspace(settings, slug, lang)
    files = []
    for rel in ws.tex_files():
        units = units_of((ws.project / rel).read_text(encoding="utf-8"))
        if not units:
            continue
        done = ws.load_units(rel)
        counts = dict.fromkeys(STATUSES, 0)
        for u in units:
            entry = done.get(u.key)
            if entry is not None:
                counts[entry.get("status", "ia")] = counts.get(entry.get("status", "ia"), 0) + 1
        files.append(
            {
                "file": rel,
                "units": len(units),
                "words": sum(u.words for u in units),
                "done": sum(counts.values()),
                **{s.replace("-", "_"): n for s, n in counts.items()},
            }
        )
    ws.ensure()
    return {
        "lang": lang,
        "source_lang": ws.source_lang,
        "files": files,
        "glossary": ws.glossary_path.read_text(encoding="utf-8"),
        "style": ws.style_path.read_text(encoding="utf-8"),
        "spent_usd": ws.journal().get("spent_usd", 0),
        "main": ws.translated_main,
        "pdf": Path(ws.translated_main).with_suffix(".pdf").as_posix(),
        "pdf_exists": (ws.project / ws.translated_main).with_suffix(".pdf").is_file(),
        "original_pdf": Path(ws.config.latex.main).with_suffix(".pdf").as_posix(),
        "untranslated": next((t.untranslated for t in ws.config.translations if t.lang == lang), "couleur"),
        "old_copy": str(old) if (old := build_mod.old_copy(ws)) else None,
        "running": slug in _RUNNING,
        "job": job["progress"] if (job := _JOBS.get(slug)) is not None and job["lang"] == lang else None,
        "last_run": ws.last_run(),
    }


class TextBody(BaseModel):
    text: str = Field(max_length=200_000)


@router.put("/projects/{slug}/translation/glossary")
def save_glossary(
    slug: str, body: TextBody, lang: str = Query("fr"), settings: WebSettings = Depends(_get_settings)
) -> dict[str, bool]:
    try:
        _workspace(settings, slug, lang).save_glossary(body.text)
    except TranslationError as exc:
        raise _fail(exc) from exc
    return {"ok": True}


@router.put("/projects/{slug}/translation/style")
def save_style(
    slug: str, body: TextBody, lang: str = Query("fr"), settings: WebSettings = Depends(_get_settings)
) -> dict[str, bool]:
    _workspace(settings, slug, lang).save_style(body.text)
    return {"ok": True}


class Plan(ModelChoice):
    lang: str = "fr"
    files: list[str] | None = None


class RunRequest(Plan):
    max_usd: float = Field(ge=0, le=500)
    # Profils de repli (leur propre clé) ; modèles de repli avec la même clé (None : ceux du catalogue)
    fallbacks: list[str] = Field(default_factory=list, max_length=4)
    fallback_models: list[str] | None = Field(default=None, max_length=4)
    confirm: bool = False


def _estimate_row(ws: Workspace, profile: ai_settings.AIProfile, files: list[str] | None) -> dict[str, Any]:
    return {
        **engine.estimate(ws, profile, files).to_dict(),
        "model": profile.model,
        "label": claude_label(profile.model),
    }


@router.post("/projects/{slug}/translation/estimate")
def estimate(slug: str, body: Plan, settings: WebSettings = Depends(_get_settings)) -> dict[str, Any]:
    ws = _workspace(settings, slug, body.lang)
    profile, _key = _chosen(body)
    try:
        return _estimate_row(ws, profile, body.files)
    except TranslationError as exc:
        raise _fail(exc) from exc


@router.post("/projects/{slug}/translation/estimate/compare")
def estimate_compare(slug: str, body: Plan, settings: WebSettings = Depends(_get_settings)) -> dict[str, Any]:
    """Coût de la sélection pour chaque modèle Claude conseillé (profil Anthropic), et pour le modèle choisi.

    Un modèle sans tarif connu donne une ligne ``error`` au lieu de faire échouer tout le comparatif."""
    ws = _workspace(settings, slug, body.lang)
    base, _key = _profile(body.profile_id)
    wanted = body.model or base.model
    models = [m for m, *_ in CLAUDE_SUGGESTED] if base.provider == "anthropic" else []
    for extra in (wanted, base.model):
        if extra not in models:
            models.append(extra)
    rows: list[dict[str, Any]] = []
    for model in models:
        try:
            if model == wanted:
                prices = {"input_price": body.input_price, "output_price": body.output_price}
                profile = profile_for_model(base, model, **prices)
            else:
                profile = profile_for_model(base, model)
            row = _estimate_row(ws, profile, body.files)
        except TranslationError as exc:
            row = {"model": model, "label": claude_label(model), "error": str(exc)}
        rows.append({**row, "current": model == base.model, "chosen": model == wanted})
    return {"estimates": rows}


def _chain(body: RunRequest) -> list[tuple[ai_settings.AIProfile, str]]:
    """Modèle choisi, puis modèles de repli du catalogue (même clé), puis profils de repli."""
    chosen, key = _chosen(body)
    base, _key = _profile(body.profile_id)
    chain = [(chosen, key)]
    names = body.fallback_models if body.fallback_models is not None else default_fallbacks(chosen.model)
    try:
        chain += [(profile_for_model(base, m), key) for m in names if m != chosen.model]
    except TranslationError as exc:
        raise _fail(exc) from exc
    return chain + [_profile(f) for f in body.fallbacks]


def _reserve(slug: str) -> None:
    with _LOCK:
        if slug in _RUNNING:
            raise HTTPException(status_code=409, detail="Une traduction de ce projet est déjà en cours")
        _RUNNING.add(slug)


@router.post("/projects/{slug}/translation/run")
async def run(slug: str, body: RunRequest, settings: WebSettings = Depends(_get_settings)) -> dict[str, Any]:
    """Traduit les paragraphes restants (fichiers choisis), lot par lot, dans la limite de ``max_usd`` ;
    la requête dure tout le passage (CLI, scripts). L'interface lance plutôt une tâche de fond (``/jobs``)."""
    if not body.confirm:
        raise HTTPException(status_code=400, detail="Confirmez l'envoi après avoir lu l'estimation")
    ws = _workspace(settings, slug, body.lang)
    chain = _chain(body)
    _reserve(slug)
    try:
        result = await run_in_threadpool(engine.run, ws, chain, files=body.files, max_usd=body.max_usd)
    except TranslationError as exc:
        raise _fail(exc) from exc
    finally:
        _RUNNING.discard(slug)
    return result.to_dict()


@router.post("/projects/{slug}/translation/jobs", status_code=202)
def start_job(slug: str, body: RunRequest, settings: WebSettings = Depends(_get_settings)) -> dict[str, Any]:
    """Lance la traduction en tâche de fond ; l'avancement se lit dans ``GET …/translation`` (``job``)."""
    if not body.confirm:
        raise HTTPException(status_code=400, detail="Confirmez l'envoi après avoir lu l'estimation")
    ws = _workspace(settings, slug, body.lang)
    chain = _chain(body)
    _reserve(slug)
    stop = threading.Event()
    job: dict[str, Any] = {
        "lang": body.lang,
        "stop": stop,
        "progress": {
            "state": "en cours",
            "lang": body.lang,
            "model": chain[0][0].model,
            "current_model": chain[0][0].model,
            "batch": 0,
            "total_batches": 0,
            "translated": 0,
            "usd": 0.0,
            "events": [],
            "tally": {},
            "started": "",
        },
    }
    _JOBS[slug] = job

    def progress(result: engine.RunResult) -> None:
        job["progress"] = result.to_dict()

    def work() -> None:
        try:
            engine.run(ws, chain, files=body.files, max_usd=body.max_usd, should_stop=stop.is_set, on_progress=progress)
        except Exception as exc:  # noqa: BLE001 - l'état « erreur » est montré dans la page
            job["progress"] = {**job["progress"], "state": "erreur", "error": str(exc)}
        finally:
            _RUNNING.discard(slug)

    threading.Thread(target=work, name=f"bookai-traduction-{slug}", daemon=True).start()
    return {"started": True, "lang": body.lang}


@router.post("/projects/{slug}/translation/job/stop")
def stop_job(slug: str, lang: str = Query("fr")) -> dict[str, Any]:
    """Arrêt demandé : le lot en cours se termine (il est payé), les suivants ne partent pas."""
    job = _JOBS.get(slug)
    if job is None or job["lang"] != lang or job["progress"].get("state") != "en cours":
        raise HTTPException(status_code=404, detail="Aucune traduction en cours")
    job["stop"].set()
    return {"stopping": True}


_SHOWN_IMAGES = (".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp")


def _asset_url(slug: str, project: Path) -> Any:
    """URL d'une image du livre que le navigateur sait afficher (``\\includegraphics`` sans extension compris)."""
    root = project.resolve()

    def url(path: str) -> str | None:
        rel = path.strip().lstrip("./")
        candidates = [rel] if Path(rel).suffix else [rel + ext for ext in _SHOWN_IMAGES]
        for cand in candidates:
            target = (project / cand).resolve()
            if root in target.parents and target.suffix.lower() in _SHOWN_IMAGES and target.is_file():
                return f"/api/projects/{slug}/files/{target.relative_to(root).as_posix()}/raw"
        return None

    return url


@router.get("/projects/{slug}/translation/document")
def document(
    slug: str, file: str, lang: str = Query("fr"), settings: WebSettings = Depends(_get_settings)
) -> dict[str, Any]:
    """Un fichier en entier, prêt pour la lecture côte à côte : une ligne par paragraphe (original rendu,
    traduction rendue ou rien), et une ligne commune pour ce qui ne se traduit pas (code, image seule…)."""
    ws = _workspace(settings, slug, lang)
    try:
        path = ws.check_file(file)
    except TranslationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    asset = _asset_url(slug, ws.project)
    done = ws.load_units(file)
    rows: list[dict[str, Any]] = []
    pending: list[str] = []

    def flush_static() -> None:
        html_text = render("".join(pending), asset)
        pending.clear()
        if html_text:
            rows.append({"kind": "static", "html": html_text})

    for segment in split(path.read_text(encoding="utf-8")):
        unit = segment.unit
        if unit is None:
            pending.append(segment.text)
            continue
        flush_static()
        entry = done.get(unit.key, {})
        translation = entry.get("latex")
        rows.append(
            {
                "kind": "unit",
                "key": unit.key,
                "source": unit.source,
                "masked": unit.masked,
                "source_html": render(unit.source, asset),
                "translation": translation,
                "translation_html": render(translation, asset) if translation else None,
                "status": entry.get("status"),
                "model": entry.get("model"),
                "reason": entry.get("reason"),
                "proposal": entry.get("proposal"),
            }
        )
    flush_static()
    with_units = [f for f in ws.tex_files() if f == file or units_of((ws.project / f).read_text(encoding="utf-8"))]
    index = with_units.index(file) if file in with_units else -1
    heading = re.search(r"<h[1-6][^>]*>(.*?)</h[1-6]>", "".join(r.get("source_html") or "" for r in rows[:5]))
    return {
        "file": file,
        "title": plain(heading.group(1)) if heading else file,
        "rows": rows,
        "previous": with_units[index - 1] if index > 0 else None,
        "next": with_units[index + 1] if 0 <= index < len(with_units) - 1 else None,
    }


@router.get("/projects/{slug}/translation/units")
def units(
    slug: str, file: str, lang: str = Query("fr"), settings: WebSettings = Depends(_get_settings)
) -> dict[str, Any]:
    """Paragraphes d'un fichier, côte à côte : source LaTeX, texte envoyé au modèle, traduction."""
    ws = _workspace(settings, slug, lang)
    try:
        path = ws.check_file(file)
    except TranslationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    done = ws.load_units(file)
    rows = []
    for u in units_of(path.read_text(encoding="utf-8")):
        entry = done.get(u.key, {})
        rows.append(
            {
                "key": u.key,
                "source": u.source,
                "masked": u.masked,
                "translation": entry.get("latex"),
                "status": entry.get("status"),
                "model": entry.get("model"),
                "reason": entry.get("reason"),
                "proposal": entry.get("proposal"),
            }
        )
    return {"file": file, "units": rows}


class UnitEdit(BaseModel):
    key: str = Field(max_length=40)
    translation: str | None = Field(default=None, max_length=100_000)
    status: str = "relu"


@router.put("/projects/{slug}/translation/units")
def edit_unit(
    slug: str, file: str, body: UnitEdit, lang: str = Query("fr"), settings: WebSettings = Depends(_get_settings)
) -> dict[str, Any]:
    """Traduction corrigée à la main (ou collée depuis un site) ; ``translation`` nul : statut seul."""
    if body.status not in STATUSES:
        raise HTTPException(status_code=400, detail=f"État inconnu : {body.status}")
    ws = _workspace(settings, slug, lang)
    try:
        path = ws.check_file(file)
    except TranslationError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    unit = next((u for u in units_of(path.read_text(encoding="utf-8")) if u.key == body.key), None)
    if unit is None:
        raise HTTPException(status_code=404, detail="Paragraphe introuvable (la source a changé ?)")
    done = ws.load_units(file)
    entry = done.get(body.key, {})
    text = fix_pasted(body.translation) if body.translation is not None else entry.get("latex")
    if not text:
        raise HTTPException(status_code=400, detail="Aucune traduction à enregistrer")
    problems = latex_problems(text, unit.source)
    if problems:
        raise HTTPException(status_code=400, detail="Traduction refusée : " + " ; ".join(problems))
    # les commandes LaTeX de la source doivent toutes rester (même nombre de codes opaques)
    src_codes = sorted(v for k, v in protect(unit.source)[1].items() if k.startswith("x"))
    new_codes = sorted(v for k, v in protect(text)[1].items() if k.startswith("x"))
    warning = "" if src_codes == new_codes else "Le LaTeX diffère de la source (références, formules, code) : vérifiez"
    ws.record(file, body.key, text, body.status, entry.get("model", "main") if body.translation is None else "main")
    return {"ok": True, "warning": warning}


class OneRequest(ModelChoice):
    lang: str = "fr"
    file: str
    key: str = Field(max_length=40)
    instruction: str = Field(default="", max_length=4000)
    confirm: bool = False


@router.post("/projects/{slug}/translation/unit/estimate")
def unit_estimate(slug: str, body: OneRequest, settings: WebSettings = Depends(_get_settings)) -> dict[str, Any]:
    ws = _workspace(settings, slug, body.lang)
    profile, _key = _chosen(body)
    try:
        return {**engine.estimate_one(ws, profile, body.file, body.key, body.instruction), "model": profile.model}
    except TranslationError as exc:
        raise _fail(exc) from exc


@router.post("/projects/{slug}/translation/unit/retranslate")
async def unit_retranslate(
    slug: str, body: OneRequest, settings: WebSettings = Depends(_get_settings)
) -> dict[str, Any]:
    """Nouvelle proposition pour un paragraphe, avec la consigne de l'auteur ; rien n'est enregistré."""
    if not body.confirm:
        raise HTTPException(status_code=400, detail="Confirmez l'envoi après avoir lu l'estimation")
    ws = _workspace(settings, slug, body.lang)
    profile, key = _chosen(body)
    try:
        return await run_in_threadpool(engine.retranslate, ws, profile, key, body.file, body.key, body.instruction)
    except TranslationError as exc:
        raise _fail(exc) from exc


class BuildRequest(BaseModel):
    lang: str = "fr"
    compile: bool = True
    untranslated: str | None = Field(default=None, max_length=20)


def _build(ws: Workspace, body: BuildRequest) -> dict[str, Any]:
    with compile_slot(ws.project):
        return build_mod.build(ws, compile_pdf=body.compile, untranslated=body.untranslated).to_dict()


@router.post("/projects/{slug}/translation/build")
async def build(slug: str, body: BuildRequest, settings: WebSettings = Depends(_get_settings)) -> dict[str, Any]:
    """Sources traduites et ``livre-<langue>.tex`` régénérés dans le projet, puis ``livre-<langue>.pdf`` compilé."""
    ws = _workspace(settings, slug, body.lang)
    try:
        return await run_in_threadpool(_build, ws, body)
    except TranslationError as exc:
        raise _fail(exc) from exc
    except CompileBusy as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except LatexCompileError as exc:
        raise HTTPException(status_code=504, detail=f"{exc} : relancez ou augmentez [latex].timeout") from exc


@router.get("/projects/{slug}/translation/compare")
def compare(slug: str, lang: str = Query("fr"), settings: WebSettings = Depends(_get_settings)) -> dict[str, Any]:
    """Les deux PDF (original, traduction) et leurs titres repérés par étiquette (``\\label``), pour les
    faire défiler ensemble : les étiquettes sont les mêmes dans les deux versions."""
    ws = _workspace(settings, slug, lang)

    def side(main: str) -> dict[str, Any]:
        pdf = Path(main).with_suffix(".pdf").as_posix()
        return {
            "main": main,
            "pdf": pdf,
            "exists": (ws.project / pdf).is_file(),
            "sections": build_mod.sections(ws.project, main),
        }

    return {"lang": lang, "original": side(ws.config.latex.main), "translated": side(ws.translated_main)}
