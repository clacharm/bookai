"""bookai open pdf : ouvre le PDF avec le viewer système."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from bookai.errors import BookaiError, ViewerError
from bookai.project import BookaiProject
from bookai.viewer import open_pdf as do_open

console = Console()

open_app = typer.Typer(help="Ouvrir un fichier généré.")


@open_app.command("pdf")
def open_pdf_cmd(
    tome: str = typer.Argument(None, help="Nom du tome (multi-volume)."),
) -> None:
    """Ouvre le PDF généré du projet."""
    cwd = Path.cwd()
    try:
        project = BookaiProject.from_root(cwd)
    except BookaiError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    # PDF = même nom que le main.tex, avec extension .pdf, dans le même dir.
    pdf = project.main_tex.with_suffix(".pdf")
    if tome and project.config.structure.mode == "multi-volume":
        pdf = project.root / "sources" / tome / "main.pdf"

    try:
        do_open(pdf)
    except ViewerError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Ouvert : {pdf}[/green]")
    raise typer.Exit(code=0)
