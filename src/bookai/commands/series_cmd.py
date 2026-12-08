"""bookai series : cohérence des séries et migration des rangs (specification_series.md)."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape

from bookai import series
from bookai.errors import BookaiError
from bookai.web.scanner import find_project_dirs

console = Console()
series_app = typer.Typer(help="Séries : rangs des volumes, cohérence, migration.", no_args_is_help=True)

_ROOT = typer.Option(Path.home() / "Mes_Livres", "--root", help="Racine des livres.")


@series_app.command("check")
def check_cmd(books_root: Path = _ROOT) -> None:
    """Rangs en double, manquants ou absents, mots de rang différents dans une série."""
    root = books_root.expanduser().resolve()
    issues = series.check_series(root)
    for issue in issues:
        color = "red" if issue.level == "erreur" else "yellow"
        console.print(f"[{color}]{issue.level}[/{color}] {escape(issue.series)} : {escape(issue.message)}")
    errors = sum(i.level == "erreur" for i in issues)
    console.print(f"{errors} erreur(s), {len(issues) - errors} avertissement(s).")
    if errors:
        raise typer.Exit(code=1)


@series_app.command("migrate")
def migrate_cmd(
    books_root: Path = _ROOT,
    dry_run: bool = typer.Option(False, "--dry-run", help="Afficher sans écrire."),
) -> None:
    """Écrit le rang (deviné aujourd'hui) de chaque tome dans son book.toml et signale les titres à corriger."""
    root = books_root.expanduser().resolve()
    changed = 0
    for project_dir in find_project_dirs(root):
        try:
            report = series.migrate(project_dir, dry_run=dry_run)
        except (BookaiError, OSError) as exc:
            console.print(f"[red]✗ {project_dir.relative_to(root)} : {exc}[/red]")
            continue
        if not (report.changed or report.warnings):
            continue
        label = project_dir.relative_to(root).as_posix()
        console.print(f"[bold]{escape(label)}[/bold]")
        for directory, rank in report.ranks:
            console.print(f"  {directory} → volume = {rank}", markup=False)
        if report.volume_word:
            console.print(f"  [library] volume_word = {report.volume_word!r}", markup=False)
        for warning in report.warnings:
            console.print(f"  [yellow]! {escape(warning)}[/yellow]")
        changed += int(report.changed)
    verb = "à migrer" if dry_run else "migré(s)"
    console.print(f"{changed} projet(s) {verb}.")
