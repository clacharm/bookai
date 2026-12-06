"""bookai check-clean et bookai snapshot : commandes Git de sécurité."""

from __future__ import annotations

import subprocess
from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from bookai.errors import GitError
from bookai.git import git_available, git_status_porcelain

console = Console()


def _parse_porcelain(porcelain: str) -> dict[str, list[str]]:
    """Catégorise les lignes de `git status --porcelain` par statut.

    Returns:
        Dict { categorie -> [fichiers] } parmi : non suivis, modifiés,
        ajoutés, supprimés, renommés, autres.
    """
    by_status: dict[str, list[str]] = {
        "non suivis": [],
        "modifiés": [],
        "ajoutés": [],
        "supprimés": [],
        "renommés": [],
        "autres": [],
    }
    for line in porcelain.splitlines():
        if len(line) < 3:
            continue
        code = line[:2]
        path = line[3:].strip()
        if code == "??":
            by_status["non suivis"].append(path)
        elif "M" in code:
            by_status["modifiés"].append(path)
        elif "A" in code:
            by_status["ajoutés"].append(path)
        elif "D" in code:
            by_status["supprimés"].append(path)
        elif "R" in code:
            by_status["renommés"].append(path)
        else:
            by_status["autres"].append(path)
    return by_status


def check_clean() -> None:
    """Vérifie que le dépôt Git du répertoire courant est propre."""
    cwd = Path.cwd()
    if not (cwd / ".git").exists():
        console.print("[yellow]Pas un dépôt Git.[/yellow]")
        raise typer.Exit(code=0)
    try:
        porcelain = git_status_porcelain(cwd)
    except GitError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if not porcelain.strip():
        console.print("[green]Dépôt propre.[/green]")
        raise typer.Exit(code=0)

    by_status = _parse_porcelain(porcelain)
    total = sum(len(v) for v in by_status.values())

    table = Table(
        title=f"Dépôt non propre — {total} fichier(s)",
        title_style="red",
        show_header=True,
    )
    table.add_column("Statut", style="cyan")
    table.add_column("Nombre", justify="right", style="yellow")
    table.add_column("Exemples", style="dim")

    for status_name, files in by_status.items():
        if not files:
            continue
        examples = ", ".join(files[:3])
        if len(files) > 3:
            examples += f" (+{len(files) - 3})"
        table.add_row(status_name, str(len(files)), examples)

    console.print(table)
    console.print(
        '[dim]Astuce : `bookai snapshot "wip"` pour committer en bloc, ou `git add . && git commit` manuellement.[/dim]'
    )
    raise typer.Exit(code=4)


def snapshot(
    message: str = typer.Argument(..., help="Message du commit snapshot."),
) -> None:
    """Crée un commit avec tous les changements (avant action IA risquée)."""
    cwd = Path.cwd()
    if not git_available():
        console.print("[red]git non installé.[/red]")
        raise typer.Exit(code=1)
    if not (cwd / ".git").exists():
        console.print("[red]Pas un dépôt Git.[/red]")
        raise typer.Exit(code=1)

    try:
        subprocess.run(  # noqa: S603, S607
            ["git", "add", "-A"],
            cwd=cwd,
            check=True,
            timeout=30,
        )
        result = subprocess.run(  # noqa: S603, S607
            ["git", "commit", "-m", message],
            cwd=cwd,
            check=False,
            capture_output=True,
            text=True,
            timeout=30,
        )
    except subprocess.CalledProcessError as exc:
        console.print(f"[red]git a échoué : {exc}[/red]")
        raise typer.Exit(code=1) from exc

    if result.returncode == 0:
        console.print(f"[green]Snapshot créé : {message}[/green]")
    elif "nothing to commit" in result.stdout.lower() or "nothing to commit" in result.stderr.lower():
        console.print("[yellow]Aucun changement à committer.[/yellow]")
    else:
        console.print(f"[red]git commit échoué : {result.stderr}[/red]")
        raise typer.Exit(code=1)
    raise typer.Exit(code=0)
