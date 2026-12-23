"""WebSocket de compilation latexmk avec streaming temps reel.

v0.9 (F3) : la route POST /compile bloque le client 10-30s en aveugle ;
ici on streame stdout/stderr ligne par ligne via WebSocket. Le client
peut suivre la progression de latexmk (passes pdflatex/biber/etc.) et
voir aussitot les erreurs eventuelles.

Messages serveur :
    - ``{type: 'started', command, workdir}``
    - ``{type: 'line', text}`` (repete)
    - ``{type: 'done', return_code, success}``
    - ``{type: 'error', message}``

Cycle :
    - le client ouvre le WS, le serveur lance latexmk en sous-processus
      asyncio et streame stdout (stderr est merge dans stdout pour
      preserver l'ordre).
    - si le client deconnecte, le sous-processus est ``kill()``.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from pathlib import Path

from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect

from bookai.compile_lock import CompileBusy, try_acquire
from bookai.compile_runner import publish_pdf_copy, title_to_filename
from bookai.config import load_book_toml
from bookai.documents import project_env
from bookai.env import tex_memory_env
from bookai.series import prepare_series_file
from bookai.titles import compilation_title
from bookai.web.scanner import resolve_project_dir
from bookai.web.settings import WebSettings

logger = logging.getLogger(__name__)
router = APIRouter()


def _get_settings() -> WebSettings:
    from bookai.web.server import get_settings

    return get_settings()


@router.websocket("/api/projects/{slug}/compile/stream")
async def compile_stream_ws(
    websocket: WebSocket,
    slug: str,
    tome: str | None = Query(None),
    settings: WebSettings = Depends(_get_settings),
) -> None:
    """Compile via latexmk en streamant stdout/stderr au client en temps reel."""
    await websocket.accept()

    project_dir = resolve_project_dir(settings.books_root, slug)
    if project_dir is None:
        await websocket.send_json({"type": "error", "message": f"Projet introuvable : {slug}"})
        await websocket.close()
        return

    try:
        cfg = await asyncio.to_thread(load_book_toml, project_dir / "book.toml")
    except Exception as exc:  # noqa: BLE001
        await websocket.send_json({"type": "error", "message": f"book.toml invalide : {exc}"})
        await websocket.close()
        return

    main = project_dir / cfg.latex.main
    if tome and cfg.structure.mode == "multi-volume":
        main = project_dir / tome / Path(cfg.latex.main).name

    if not main.is_file():
        await websocket.send_json({"type": "error", "message": f"Main introuvable : {main}"})
        await websocket.close()
        return

    try:
        lock = try_acquire(project_dir)
    except CompileBusy as exc:
        await websocket.send_json({"type": "error", "message": str(exc)})
        await websocket.close()
        return
    try:
        prepare_series_file(project_dir, cfg, main)
        parts = cfg.latex.command.split() + [main.name]
        workdir = main.parent
        await websocket.send_json(
            {
                "type": "started",
                "command": " ".join(parts),
                "workdir": str(workdir),
            }
        )

        try:
            proc = await asyncio.create_subprocess_exec(
                *parts,
                cwd=workdir,
                env=tex_memory_env(project_env(project_dir, cfg)),
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.STDOUT,  # merge stderr dans stdout
            )
        except FileNotFoundError as exc:
            await websocket.send_json({"type": "error", "message": f"latexmk introuvable : {exc}"})
            await websocket.close()
            return

        async def stream_output() -> None:
            assert proc.stdout is not None
            while True:
                line_bytes = await proc.stdout.readline()
                if not line_bytes:
                    break
                # latexmk peut emettre du latin-1 sur certains messages
                line = line_bytes.decode("utf-8", errors="replace").rstrip("\n")
                try:
                    await websocket.send_json({"type": "line", "text": line})
                except Exception:  # noqa: BLE001
                    return  # client disconnected

        try:
            await stream_output()
            rc = await proc.wait()
            title = compilation_title(project_dir, cfg, main)
            pdf = main.with_suffix(".pdf")
            if title and pdf.is_file():
                stem = title_to_filename(title)
                if stem and pdf.stem != stem:
                    await asyncio.to_thread(publish_pdf_copy, pdf, pdf.with_name(f"{stem}.pdf"))
            await websocket.send_json({"type": "done", "return_code": rc, "success": rc == 0})
        except WebSocketDisconnect:
            logger.info("Client disconnect pendant compile stream ; kill subprocess")
            try:
                proc.kill()
                await proc.wait()
            except ProcessLookupError:
                pass
        finally:
            with contextlib.suppress(Exception):
                await websocket.close()
    finally:
        lock.release()
