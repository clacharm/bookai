"""bookai serve : lance le serveur web local."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

console = Console()


def serve(
    host: str = typer.Option("127.0.0.1", "--host"),
    port: int = typer.Option(8030, "--port", "-p"),
    books_root: Path = typer.Option(
        Path.home() / "Mes_Livres",
        "--root",
        help="Répertoire racine des projets bookai à scanner.",
    ),
    reload: bool = typer.Option(False, "--reload", help="Mode dev (autoreload)."),
    open_browser: bool = typer.Option(
        False, "--open", help="Ouvre la GUI dans le navigateur une fois le serveur prêt."
    ),
) -> None:
    """Lance le serveur HTTP local de l'API bookai (et la GUI si elle est compilée)."""
    try:
        import uvicorn
    except ImportError:
        console.print("[red]uvicorn n'est pas installé.[/red]")
        raise typer.Exit(code=1) from None

    import os

    from bookai import socle
    from bookai.env import extend_path
    from bookai.web.server import create_app, gui_dist
    from bookai.web.settings import WebSettings

    extend_path()  # gh dans ~/.local/bin, Homebrew, TeX Live : PATH réduit quand l'app est lancée depuis le bureau
    auto_sync = os.environ.get("BOOKAI_NO_AUTO_SYNC") != "1"
    settings = WebSettings(host=host, port=port, books_root=books_root.resolve(), auto_sync=auto_sync)
    app = create_app(settings)
    dist = gui_dist()

    console.print(
        f"[green]bookai web[/green] -> [cyan]http://{host}:{port}[/cyan]\n"
        f"[dim]Books root : {settings.books_root}[/dim]\n"
        f"[dim]Docs API : http://{host}:{port}/docs[/dim]\n"
        + (
            f"[dim]GUI : {dist}[/dim]"
            if dist
            else "[dim]GUI : non compilée (scripts/build-gui.sh) — utiliser le Vite de dev[/dim]"
        )
    )
    if socle.is_socle(settings.books_root):
        console.print(
            "[dim]Socle : synchronisation en arrière-plan (pull, projets manquants, inventaire)[/dim]"
            if auto_sync
            else "[dim]Socle : synchronisation désactivée (BOOKAI_NO_AUTO_SYNC=1)[/dim]"
        )
    if open_browser:
        import threading
        import webbrowser

        threading.Timer(1.5, lambda: webbrowser.open(f"http://{host}:{port}/")).start()

    uvicorn.run(
        app,
        host=host,
        port=port,
        reload=reload,
        log_level="info",
    )
