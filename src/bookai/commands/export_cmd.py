"""bookai export : exports dans d'autres formats (EPUB 3)."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from bookai import epub
from bookai.documents import project_env
from bookai.errors import BookaiError, LatexCompileError
from bookai.project import BookaiProject
from bookai.series import prepare_series_file, volume_main
from bookai.titles import compilation_title

console = Console()
export_app = typer.Typer(help="Exporter le livre dans un autre format.", no_args_is_help=True)


@export_app.command("epub")
def export_epub_cmd(
    tome: str = typer.Argument(None, help="Nom du tome (collection multi-volume). Sinon : projet entier."),
    lang: str | None = typer.Option(
        None, "--lang", help="Exporter la traduction dans cette langue ([[translations]])."
    ),
) -> None:
    """EPUB 3 via tex4ebook, post-correction et validation EPUBCheck -> epub/<nom>.epub."""
    try:
        project = BookaiProject.from_root(Path.cwd())
    except BookaiError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    if not epub.tex4ebook_available():
        console.print("[red]tex4ebook n'est pas installé (TeX Live).[/red]")
        raise typer.Exit(code=1)

    main = project.main_tex
    if tome and project.config.structure.mode == "multi-volume":
        main = volume_main(project.root, project.config, tome)
    if lang:
        translation = next((t for t in project.config.translations if t.lang == lang), None)
        if translation is None:
            console.print(f"[red]Aucune traduction « {lang} » déclarée dans book.toml.[/red]")
            raise typer.Exit(code=1)
        main = project.root / translation.main
    if not main.is_file():
        console.print(f"[red]Fichier principal introuvable : {main}[/red]")
        raise typer.Exit(code=1)

    prepare_series_file(project.root, project.config, main)
    jar = epub.find_epubcheck_for_project(project.root)
    console.print(f"[dim]Export EPUB : {main.relative_to(project.root)} (quelques minutes pour un gros livre)[/dim]")
    try:
        result = epub.export_epub(
            project.root,
            epub.epub_source(project.root, project.config, main),
            tome=tome,
            epubcheck_jar=jar,
            timeout=project.config.latex.timeout,
            base_env=project_env(project.root, project.config),
            title=compilation_title(project.root, project.config, main),
        )
    except LatexCompileError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from exc

    if result.epub_path is None:
        console.print(f"[red]Aucun EPUB produit (exit={result.return_code}).[/red]")
        console.print(result.log_tail)
        raise typer.Exit(code=2)

    console.print(f"EPUB : {result.epub_path.relative_to(project.root)} ({result.duration_seconds:.0f}s)")
    report = result.report
    if report is None:
        console.print("[yellow]EPUBCheck non exécuté (JAR ou Java introuvable).[/yellow]")
    else:
        color = "green" if report.valid else "red"
        console.print(
            f"[{color}]EPUBCheck : {report.fatals} fatale(s), {report.errors} erreur(s), "
            f"{report.warnings} avertissement(s)[/{color}]"
        )
        for msg in report.messages[:20]:
            console.print(f"  {msg.severity} {msg.id} {msg.location or ''} {msg.message}")
    raise typer.Exit(code=0 if result.success else 2)
