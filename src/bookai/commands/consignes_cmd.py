"""bookai consignes : consignes en cascade (_shared → collection → sous-collection → livre → tome)."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape

from bookai import consignes
from bookai.errors import BookaiError

console = Console()


def _maj(root: Path, commit: bool) -> None:
    """Liste blanche du socle et fichiers d'agent de tous les livres ; commit et push si demandé."""
    from bookai import gitops, socle
    from bookai.web.scanner import find_project_dirs

    if socle.write_collection_whitelist(root):
        console.print("[green]✓[/green] .gitignore du socle : specs/ des collections à jour")
    for project_dir in find_project_dirs(root):
        try:
            changed = consignes.write_agent_files(root, project_dir)
        except (BookaiError, OSError) as exc:
            console.print(f"[red]✗ {escape(project_dir.relative_to(root).as_posix())} : {escape(str(exc))}[/red]")
            continue
        if not changed:
            continue
        rel = project_dir.relative_to(root).as_posix()
        names = [p.name for p in changed]
        note = ""
        if commit and gitops.is_repo(project_dir):
            try:
                sha = gitops.commit(project_dir, "docs(consignes) : consignes héritées des collections", names)
                pushed = gitops.push(project_dir) if gitops.status(project_dir).upstream else None
                note = f" — commit {sha}" + (
                    "" if pushed is None else (", poussé" if pushed.success else ", push échoué")
                )
            except gitops.GitOpsError as exc:
                note = f" — commit impossible : {exc}"
        console.print(f"  {escape(rel)} : {', '.join(names)}{escape(note)}")
    if commit:
        result = socle.publish_collection_specs(root, "consignes : specs/ des collections")
        if result is not None:
            mark = "[green]✓[/green]" if result.success else "[yellow]![/yellow]"
            console.print(f"{mark} socle : {escape(result.output)}")


def consignes_cmd(
    chemin: Path = typer.Argument(Path("."), help="Dossier d'un livre ou d'un tome (défaut : dossier courant)."),
    contenu: bool = typer.Option(False, "--contenu", "-c", help="Assembler le texte de toutes les consignes."),
    maj: bool = typer.Option(
        False, "--maj", help="Mettre à jour le .gitignore du socle et les AGENTS.md/CLAUDE.md de tous les livres."
    ),
    commit: bool = typer.Option(False, "--commit", help="Avec --maj : commiter et pousser ces fichiers seuls."),
    books_root: Path = typer.Option(Path.home() / "Mes_Livres", "--root", help="Racine des livres (avec --maj)."),
) -> None:
    """Consignes qui s'appliquent à un livre ou à un tome, du plus général au plus particulier.

    Chaque niveau a son dossier specs/ et s'ajoute aux précédents : _shared, collection,
    sous-collection, livre, tome.
    """
    if maj:
        _maj(books_root.expanduser().resolve(), commit)
        return
    try:
        root, project_dir, tome = consignes.locate(chemin)
        lvls = consignes.levels(root, project_dir, tome)
    except BookaiError as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(code=1) from exc
    if contenu:
        typer.echo(consignes.assemble(root, lvls), nl=False)
        return
    for lv in lvls:
        console.print(
            f"[bold]{escape(lv.label)}[/bold]  [dim]{escape(lv.directory.relative_to(root).as_posix())}[/dim]"
        )
        for f in lv.files:
            console.print(f"  {escape(f.relative_to(root).as_posix())}")
        if not lv.files:
            console.print("  [dim](aucune)[/dim]")
