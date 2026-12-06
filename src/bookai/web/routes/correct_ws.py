"""WebSocket de correction interactive."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import uuid
from typing import Any

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

logger = logging.getLogger(__name__)

router = APIRouter()

# Sentinel pour next() via asyncio.to_thread : StopIteration ne peut pas
# remonter a travers un executor (PEP 479) — sur Python 3.14 ca crashe
# l'ASGI app. On utilise le defaut de next() qui le convertit en valeur
# retournee, identifiable par identite.
_END_OF_ITER = object()


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


@router.websocket("/api/projects/{slug}/correct")
async def correct_ws(  # noqa: PLR0915, C901, PLR0912
    websocket: WebSocket,
    slug: str,
    file: str = Query(..., description="Chemin relatif du fichier .tex"),
    providers: str = Query("languagetool"),
    mode: str = Query(
        "orthographe",
        description="Mode de correction : 'orthographe', 'style-leger' ou 'reformulation' (LLM).",
    ),
    picky: bool = Query(False),
    llm_model: str = Query("", description="Modèle Ollama (vide = défaut moteur)."),
    llm_base_url: str = Query("", description="URL serveur Ollama (vide = défaut moteur)."),
    allow_dirty: bool = Query(False),  # noqa: ARG001
    start_paragraph: int = Query(0, description="Index du premier paragraphe (0-based)"),
    end_paragraph: int = Query(-1, description="Index du dernier paragraphe inclus (-1 = jusqu'au bout)"),
    prescan: bool = Query(
        False,
        description="Mode pre-scan : envoie toutes les suggestions sans attendre de decision client",
    ),
    settings: WebSettings = Depends(_get_settings),
) -> None:
    """Boucle interactive de correction via WebSocket.

    v0.5.4 : modele batch.
        Les decisions client (``decision``) sont memorisees cote serveur
        sans declencher d'``accept``/``reject`` immediat. Le client envoie
        ``apply_batch`` (avec la liste finale des decisions, eventuellement
        modifiees dans la modale de revision) pour declencher l'application
        reelle des corrections au fichier source.

    Compatibilite : les anciens messages ``accept``/``reject``/``ignore``
        (sans ``session_id``) restent acceptes et appliquent immediatement
        les decisions a la fin via ``apply()`` lors du ``StopIteration``.

    Cycle :
        - ``{type: 'ready', n_paragraphs}``
        - pour chaque suggestion : ``{type: 'suggestion', session_id, ...}``
            client repond ``{type: 'decision', decision, session_id, index?}``
            (ou ancien ``accept``/``reject``/``ignore``/``edit``/``quit``)
        - en fin d'iteration : ``{type: 'await_batch'}`` puis attente d'un
            ``apply_batch`` du client
        - ``{type: 'done', stats}``
    """
    await websocket.accept()

    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        await websocket.send_json({"type": "error", "message": f"Projet introuvable : {slug}"})
        await websocket.close()
        return

    target = (project_dir / file).resolve()
    try:
        target.relative_to(project_dir)
    except ValueError:
        await websocket.send_json({"type": "error", "message": "Chemin invalide"})
        await websocket.close()
        return
    if not target.is_file():
        await websocket.send_json({"type": "error", "message": f"Fichier introuvable : {file}"})
        await websocket.close()
        return

    # Import lazy de latex-correct
    try:
        from latex_correct import (
            CorrectionMode,
            CorrectionSession,
            Project,
            extract_token_indices,
            restore_latex_fragments,
        )
        from latex_correct.config import find_config, load_config
    except ImportError as exc:
        await websocket.send_json({"type": "error", "message": f"latex-correct indisponible : {exc}"})
        await websocket.close()
        return

    # C1 (v0.10) : le mode de correction est piloté depuis la GUI. On valide
    # tot pour renvoyer une erreur claire plutot qu'une 500 dans le thread.
    try:
        correction_mode = CorrectionMode(mode)
    except ValueError:
        valid = ", ".join(m.value for m in CorrectionMode)
        await websocket.send_json({"type": "error", "message": f"Mode inconnu : {mode} (attendus : {valid})"})
        await websocket.close()
        return

    # Construit la session via thread (parsing fichier, init providers, ...)
    def _build_session() -> tuple[Any, Any]:
        cfg_path = find_config(target)
        cfg = load_config(cfg_path)
        base_dir = cfg_path.parent if cfg_path else target.parent
        allowlist = frozenset(cfg.resolve_allowlist(base_dir))
        project = Project.from_path(target)
        provider_names = [p.strip() for p in providers.split(",") if p.strip()]
        session = CorrectionSession(
            project=project,
            providers=provider_names,
            mode=correction_mode,
            language=cfg.language.default,
            interactive=True,
            allowlist=allowlist,
            picky=picky,
            llm_model=llm_model or None,
            llm_base_url=llm_base_url or None,
        )
        return session, project

    try:
        session, project = await asyncio.to_thread(_build_session)
    except Exception as exc:  # noqa: BLE001
        await websocket.send_json({"type": "error", "message": f"Init échec : {exc}"})
        await websocket.close()
        return

    # Compte les paragraphes pour le message ready
    from latex_correct import collect_paragraphs

    paragraphs = await asyncio.to_thread(collect_paragraphs, project.root, project.source)
    total_paragraphs = len(paragraphs)

    # Normalise le scope
    scope_start = max(0, start_paragraph)
    scope_end = end_paragraph if 0 <= end_paragraph < total_paragraphs else total_paragraphs - 1
    if scope_end < scope_start:
        scope_end = scope_start
    n_scoped = max(0, scope_end - scope_start + 1) if total_paragraphs > 0 else 0

    await websocket.send_json(
        {
            "type": "ready",
            "n_paragraphs": n_scoped,
            "total_paragraphs": total_paragraphs,
            "scope": {"start": scope_start, "end": scope_end},
            "prescan": prescan,
        }
    )

    # Iterateur sur les suggestions (sync : on l'avance via to_thread).
    # v0.9.1 : on passe le scope a iter_suggestions() pour ne pas analyser
    # tous les paragraphes du document quand l'utilisateur a restreint la
    # plage (sinon la latence du provider s'accumulait sur les paragraphes
    # hors scope avant qu'on ne filtre).
    #
    # Callback de progression appele depuis le thread analyse : on schedule
    # un send_json sur la loop asyncio principale via
    # asyncio.run_coroutine_threadsafe. Permet au client d'avancer son
    # compteur meme pour les paragraphes silencieux (sans suggestion).
    main_loop = asyncio.get_running_loop()

    # C3 : providers deja signales morts au client (evite les doublons). Reset
    # lors d'un reload_source (nouvelle session).
    known_dead: set[str] = set()

    async def _send_progress(current: int, total_para: int, new_dead: list[str]) -> None:
        # client deconnecte → on jette silencieusement
        with contextlib.suppress(Exception):
            await websocket.send_json({"type": "progress", "current": current, "total": total_para})
            if new_dead:
                await websocket.send_json({"type": "provider_status", "dead": new_dead})

    # M7 : streaming de la generation LLM. Le provider local-llm appelle
    # on_chunk depuis le thread d'analyse pour chaque fragment genere ; on
    # le relaie au client pour rendre l'attente visible.
    async def _send_llm_chunk(fragment: str) -> None:
        with contextlib.suppress(Exception):
            await websocket.send_json({"type": "llm_chunk", "text": fragment})

    def _wire_llm_stream(sess: Any) -> None:
        for prov in getattr(sess, "active_providers", []):
            if getattr(prov, "name", "") == "local-llm":
                prov.on_chunk = lambda fragment: asyncio.run_coroutine_threadsafe(_send_llm_chunk(fragment), main_loop)

    _wire_llm_stream(session)

    def _progress_cb(current: int, total_para: int) -> None:
        # session est capture par closure et reassigne lors d'un reload : on
        # lit donc toujours la session active.
        dead = set(session.dead_providers)
        new_dead = sorted(dead - known_dead)
        known_dead.update(dead)
        asyncio.run_coroutine_threadsafe(_send_progress(current, total_para, new_dead), main_loop)

    iterator = session.iter_suggestions(
        paragraph_range=(scope_start, scope_end) if n_scoped > 0 else None,
        on_paragraph_analyzed=_progress_cb,
    )

    # v0.5.4 : index batch des suggestions envoyees, indexees par session_id.
    swc_by_session_id: dict[str, Any] = {}
    # Decisions provisoires du client (mode batch). session_id -> dict.
    client_decisions: dict[str, dict[str, Any]] = {}
    # Compteurs (pour le retour stats).
    accepted = 0
    rejected = 0
    ignored = 0
    quit_flag = False
    # Mode legacy : true si le client envoie encore accept/reject/ignore
    # directs (sans session_id). On applique alors apply() en fin de boucle
    # comme avant.
    legacy_mode = False

    async def _apply_batch(decisions: list[dict[str, Any]]) -> dict[str, int]:
        """Applique le batch final de decisions cote latex-correct.

        Format attendu de chaque entree :
            ``{session_id: str, action: "accept"|"reject"|"skip",
               index?: int, custom_text?: str}``
        """
        local_accepted = 0
        local_rejected = 0
        local_skipped = 0
        for item in decisions:
            sid = item.get("session_id")
            if not sid:
                continue
            swc = swc_by_session_id.get(sid)
            if not swc:
                continue
            action = item.get("action") or "skip"
            if action == "accept":
                custom = item.get("custom_text")
                if custom:
                    # Validation tokens identique au mode interactif.
                    orig_tokens = sorted(extract_token_indices(swc.suggestion.original))
                    edited_tokens = sorted(extract_token_indices(custom))
                    if orig_tokens != edited_tokens:
                        local_skipped += 1
                        continue
                    await asyncio.to_thread(session.accept, swc, custom_replacement=custom)
                else:
                    idx = int(item.get("index", 0) or 0)
                    if idx < 0 or idx >= len(swc.suggestion.replacements):
                        idx = 0
                    await asyncio.to_thread(session.accept, swc, replacement_index=idx)
                local_accepted += 1
            elif action == "reject":
                await asyncio.to_thread(session.reject, swc)
                local_rejected += 1
            else:
                # "skip" / "ignore" : on ne fait rien
                local_skipped += 1
        applied_count = await asyncio.to_thread(session.apply, False) if local_accepted > 0 else 0
        return {
            "accepted": local_accepted,
            "rejected": local_rejected,
            "ignored": local_skipped,
            "applied": applied_count,
        }

    try:
        while not quit_flag:
            # swc est un SuggestionWithContext (latex-correct) ou le sentinel
            # _END_OF_ITER ; typé Any car next(..., sentinel) donne une union
            # object que mypy ne sait pas affiner sur les accès .paragraph/.suggestion.
            swc: Any = await asyncio.to_thread(next, iterator, _END_OF_ITER)
            if swc is _END_OF_ITER:
                break

            # v0.9.1 : le scope est applique dans iter_suggestions(),
            # plus besoin de filtrer ici.

            # Restaure le texte du paragraphe pour affichage
            paragraph_text = await asyncio.to_thread(
                restore_latex_fragments,
                swc.paragraph.protected_text,
                swc.paragraph.token_map,
            )

            session_id = str(uuid.uuid4())
            swc_by_session_id[session_id] = swc
            await websocket.send_json(
                {
                    "type": "suggestion",
                    "session_id": session_id,
                    "paragraph_start": swc.paragraph.start,
                    "paragraph_end": swc.paragraph.end,
                    "paragraph_text": paragraph_text,
                    "original": swc.suggestion.original,
                    "replacements": list(swc.suggestion.replacements[:9]),
                    "message": swc.suggestion.message,
                    "provider": swc.suggestion.provider,
                }
            )

            if prescan:
                # Mode pre-scan : on n'attend aucune decision client, on enchaine.
                # Aucune correction n'est appliquee (accepted=0 a la fin).
                ignored += 1
                continue

            try:
                msg = await websocket.receive_json()
            except WebSocketDisconnect:
                logger.info("Client disconnect pendant suggestion ; flush apply (mode legacy)...")
                # IMPORTANT : flusher uniquement les decisions deja acceptees en
                # mode legacy. En mode batch, rien n'a ete accepte cote session,
                # donc rien a perdre.
                if legacy_mode and accepted > 0:
                    try:
                        await asyncio.to_thread(session.apply, False)
                        logger.info("Flush apply OK (%d corrections)", accepted)
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("Flush apply echoue : %s", exc)
                return

            kind = msg.get("type")
            # ---- v0.5.4 : nouveau message batch "decision" -----------------
            if kind == "decision":
                sid = str(msg.get("session_id") or session_id)
                decision = str(msg.get("decision") or "ignore")
                client_decisions[sid] = {
                    "kind": decision,
                    "index": int(msg.get("index", 0) or 0),
                    "text": msg.get("text"),
                }
                # Mise a jour des compteurs uniquement informatifs.
                if decision == "accept":
                    accepted += 1
                elif decision == "reject":
                    rejected += 1
                else:
                    ignored += 1
                # Pas d'apply ici.
                continue
            # ---- v0.5.4 : apply_batch ---------------------------------------
            if kind == "apply_batch":
                batch = msg.get("decisions") or []
                stats = await _apply_batch(list(batch))
                await websocket.send_json(
                    {
                        "type": "done",
                        "stats": stats,
                    }
                )
                return
            # ---- Compat legacy ---------------------------------------------
            if kind == "accept":
                legacy_mode = True
                idx = int(msg.get("index", 0))
                if idx < 0 or idx >= len(swc.suggestion.replacements):
                    idx = 0
                await asyncio.to_thread(session.accept, swc, replacement_index=idx)
                accepted += 1
            elif kind == "edit":
                legacy_mode = True
                text = str(msg.get("text", "")).strip()
                if not text:
                    ignored += 1
                    continue
                # Validation : les tokens LaTeX doivent être conservés
                orig_tokens = sorted(extract_token_indices(swc.suggestion.original))
                edited_tokens = sorted(extract_token_indices(text))
                if orig_tokens != edited_tokens:
                    await websocket.send_json(
                        {
                            "type": "error",
                            "message": "Tokens LaTeX absents dans l'édition. Suggestion ignorée.",
                        }
                    )
                    ignored += 1
                    continue
                await asyncio.to_thread(session.accept, swc, custom_replacement=text)
                accepted += 1
            elif kind == "reject":
                legacy_mode = True
                await asyncio.to_thread(session.reject, swc)
                rejected += 1
            elif kind == "ignore":
                legacy_mode = True
                ignored += 1
            elif kind == "quit":
                quit_flag = True
            elif kind == "reload_source":
                # v0.9 (F1) : l'utilisateur a sauvegarde le fichier source
                # pendant la correction. On flush les decisions deja
                # acceptees (mode legacy), on reconstruit la Session sur
                # le contenu disque, on recalcule paragraphes/scope, et
                # on repart sur le nouvel iterator.
                flushed = 0
                if legacy_mode and accepted > 0:
                    try:
                        flushed = await asyncio.to_thread(session.apply, False)
                    except Exception as exc:  # noqa: BLE001
                        logger.warning("Flush apply avant reload : %s", exc)
                await asyncio.to_thread(session.close)
                try:
                    session, project = await asyncio.to_thread(_build_session)
                except Exception as exc:  # noqa: BLE001
                    await websocket.send_json({"type": "error", "message": f"Reload échec : {exc}"})
                    return
                paragraphs = await asyncio.to_thread(collect_paragraphs, project.root, project.source)
                total_paragraphs = len(paragraphs)
                scope_start = max(0, start_paragraph)
                scope_end = end_paragraph if 0 <= end_paragraph < total_paragraphs else total_paragraphs - 1
                if scope_end < scope_start:
                    scope_end = scope_start
                n_scoped = max(0, scope_end - scope_start + 1) if total_paragraphs > 0 else 0
                # Reset compteurs et caches batch : tout repart de zero.
                accepted = 0
                rejected = 0
                ignored = 0
                legacy_mode = False
                swc_by_session_id.clear()
                client_decisions.clear()
                known_dead.clear()  # C3 : nouvelle session, providers re-evalues
                _wire_llm_stream(session)  # M7 : recable le streaming LLM
                iterator = session.iter_suggestions(
                    paragraph_range=(scope_start, scope_end) if n_scoped > 0 else None,
                    on_paragraph_analyzed=_progress_cb,
                )
                await websocket.send_json(
                    {
                        "type": "reloaded",
                        "n_paragraphs": n_scoped,
                        "total_paragraphs": total_paragraphs,
                        "flushed": flushed,
                    }
                )
                continue
            elif kind == "save_now":
                # Compat v0.5.3 : flush legacy. En mode batch ce message est
                # ignore (rien a flusher cote session) mais on conserve la
                # semantique pour ne pas casser un client mixte.
                applied_mid = 0
                if legacy_mode and accepted > 0:
                    try:
                        applied_mid = await asyncio.to_thread(session.apply, False)
                    except Exception as exc:  # noqa: BLE001
                        await websocket.send_json({"type": "error", "message": f"Apply echoue : {exc}"})
                        return
                await websocket.send_json(
                    {
                        "type": "saved",
                        "applied": applied_mid,
                        "accepted_so_far": accepted,
                    }
                )
                return
            else:
                logger.warning("Message client inconnu : %s", msg)

        # -------- Fin d'iteration des suggestions --------
        if legacy_mode:
            # Mode compat : on applique tout de suite comme avant.
            applied = await asyncio.to_thread(session.apply, False) if accepted > 0 else 0
            await websocket.send_json(
                {
                    "type": "done",
                    "stats": {
                        "accepted": accepted,
                        "rejected": rejected,
                        "ignored": ignored,
                        "applied": applied,
                    },
                }
            )
            return

        if prescan:
            # Pas de batch a appliquer en pre-scan.
            await websocket.send_json(
                {
                    "type": "done",
                    "stats": {
                        "accepted": 0,
                        "rejected": 0,
                        "ignored": ignored,
                        "applied": 0,
                    },
                }
            )
            return

        # Mode batch : on signale au client qu'il peut envoyer apply_batch.
        await websocket.send_json(
            {
                "type": "await_batch",
                "counts": {
                    "accepted": accepted,
                    "rejected": rejected,
                    "ignored": ignored,
                },
            }
        )
        # On attend que le client envoie apply_batch (ou quit).
        try:
            while True:
                msg = await websocket.receive_json()
                kind = msg.get("type")
                if kind == "apply_batch":
                    batch = msg.get("decisions") or []
                    stats = await _apply_batch(list(batch))
                    await websocket.send_json({"type": "done", "stats": stats})
                    return
                if kind == "quit":
                    # Abandon sans ecriture.
                    await websocket.send_json(
                        {
                            "type": "done",
                            "stats": {
                                "accepted": 0,
                                "rejected": 0,
                                "ignored": 0,
                                "applied": 0,
                            },
                        }
                    )
                    return
                logger.warning("Message attendu apply_batch/quit, recu : %s", msg)
        except WebSocketDisconnect:
            logger.info("Client disconnect en attente du batch ; abandon.")
            return

    except WebSocketDisconnect:
        logger.info("Client disconnect (top-level) ; flush apply (mode legacy)...")
        if legacy_mode and accepted > 0:
            try:
                await asyncio.to_thread(session.apply, False)
                logger.info("Flush apply top-level OK (%d corrections)", accepted)
            except Exception as exc:  # noqa: BLE001
                logger.warning("Flush apply top-level echoue : %s", exc)
    finally:
        await asyncio.to_thread(session.close)
        with contextlib.suppress(Exception):
            await websocket.close()
