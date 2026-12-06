"""bookai import-epub : un EPUB devient un projet Bookai (LaTeX) prêt à compiler."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from bookai.config import load_book_toml
from bookai.epub_import import REPORT_FILE, EpubImportError, default_slug, import_epub
from bookai.epub_import.reader import read_epub
from bookai.errors import LatexCompileError

console = Console()


def import_epub_cmd(
    epub: Path = typer.Argument(..., exists=True, dir_okay=False, help="Fichier .epub à importer."),
    dest: Path = typer.Option(None, "--dest", help="Dossier du projet à créer (défaut : <racine>/<slug>)."),
    slug: str = typer.Option(None, "--slug", help="Nom du dossier du projet (défaut : tiré du titre)."),
    root: Path = typer.Option(Path.home() / "Mes_Livres", "--root", help="Racine des projets bookai."),
    git: bool = typer.Option(True, "--git/--no-git", help="Créer le dépôt Git du projet (premier commit)."),
    compile_now: bool = typer.Option(False, "--compile", help="Compiler le livre juste après l'import."),
) -> None:
    """Importe un EPUB : chapitres, titres, notes, figures, tableaux, code, images converties."""
    try:
        title = read_epub(epub).metadata.title
        target = (dest or root.expanduser() / (slug or default_slug(epub, title))).expanduser()
        console.print(f"[dim]Import de {epub.name} → {target}[/dim]")
        report = import_epub(epub, target, git_init=git)
    except EpubImportError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    console.print(f"[green]Projet créé :[/green] {report.path}")
    console.print(
        f"{len(report.chapters)} chapitres, {report.images} images ({len(report.converted_images)} converties), "
        f"{report.figures} figures, {report.tables} tableaux, {report.code_blocks} blocs de code, "
        f"{report.footnotes} notes"
    )
    for line in report.dropped:
        console.print(f"écarté : {line}", style="dim", markup=False)
    for line in report.warnings:
        console.print(f"⚠ {line}", style="yellow", markup=False)
    console.print(f"[dim]Rapport : {Path(report.path) / REPORT_FILE}[/dim]")
    if not compile_now:
        return
    from bookai.compile_runner import run_latexmk

    cfg = load_book_toml(Path(report.path) / "book.toml")
    console.print("[dim]Compilation (LuaLaTeX, quelques minutes pour un gros livre)…[/dim]")
    try:
        result = run_latexmk(Path(report.path) / cfg.latex.main, cfg.latex.command, timeout=cfg.latex.timeout)
    except LatexCompileError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from exc
    if not result.success:
        console.print(result.log_tail, markup=False)
        raise typer.Exit(code=2)
    console.print(f"[green]Compilation OK[/green] ({result.duration_seconds:.0f} s)")
