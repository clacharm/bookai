"""bookai avancement : état de rédaction des chapitres (``specs/avancement.json``)."""

from __future__ import annotations

import re
from pathlib import Path

import typer
from rich.console import Console
from rich.markup import escape

from bookai import progress
from bookai.config import load_book_toml
from bookai.consignes import locate
from bookai.errors import BookaiError

console = Console()
avancement_app = typer.Typer(help="État de rédaction des chapitres (specs/avancement.json).", no_args_is_help=True)

_PATH = typer.Argument(Path("."), help="Dossier d'un livre ou d'un tome (défaut : dossier courant).")


def _tomes(chemin: Path) -> list[tuple[str, Path, Path]]:
    """Tomes désignés par ``chemin`` : celui où l'on se trouve, sinon tous ceux du livre."""
    _, project_dir, tome = locate(chemin)
    dirs = progress.tome_dirs(project_dir, load_book_toml(project_dir / "book.toml"))
    return [d for d in dirs if tome is None or d[0] == tome]


def _init(tomes: list[tuple[str, Path, Path]], force: bool) -> int:
    """Crée ou complète les fichiers ; un statut déjà déclaré n'est jamais changé sans ``force``."""
    written = 0
    for name, directory, main in tomes:
        declared = progress.load(directory)
        chapters = {c.numero: c for c in progress.estimate(directory, main)}
        if declared and not force:
            chapters |= {c.numero: c for c in declared.chapitres}
        merged = [chapters[n] for n in sorted(chapters)]
        if not directory.is_dir() or not merged or (declared and declared.chapitres == merged):
            continue
        progress.save(directory, merged)
        written += 1
        console.print(f"  [green]✓[/green] {escape(name or directory.name)} : {len(merged)} chapitres")
    return written


@avancement_app.command("voir")
def voir(chemin: Path = _PATH) -> None:
    """Affiche le statut de chaque chapitre."""
    try:
        for name, directory, main in _tomes(chemin):
            result = progress.read(directory)
            declared = result[0] if result else None
            source = "déclaré" if declared else "estimé, sans avancement.json"
            console.print(f"[bold]{escape(name or directory.name)}[/bold] ({source})")
            for c in declared.chapitres if declared else progress.estimate(directory, main):
                console.print(f"  {c.numero:>3}  {c.statut:<9}  {escape(c.titre)}")
            for problem in result[1] if result else []:
                console.print(f"  [yellow]⚠ écarté — {escape(problem)}[/yellow]")
    except BookaiError as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1) from exc


@avancement_app.command("init")
def init(
    chemin: Path = _PATH,
    tous: bool = typer.Option(False, "--tous", help="Tous les livres de la racine (--root)."),
    force: bool = typer.Option(False, "--force", help="Réestimer aussi les statuts déjà déclarés."),
    books_root: Path = typer.Option(Path.home() / "Mes_Livres", "--root", help="Racine des livres (avec --tous)."),
) -> None:
    """Crée specs/avancement.json, ou y ajoute les chapitres nouveaux. Ne commite rien."""
    from bookai.web.scanner import find_project_dirs

    projects = find_project_dirs(books_root.expanduser().resolve()) if tous else [chemin]
    total, failed = 0, False
    for project in projects:
        try:
            total += _init(_tomes(project), force)
        except (BookaiError, OSError) as exc:
            failed = True
            console.print(f"[red]✗ {escape(str(exc))}[/red]")
    console.print(f"{total} fichier(s) écrit(s)")
    if failed:
        raise typer.Exit(1)


@avancement_app.command("statut")
def statut(
    chapitres: str = typer.Argument(..., help="Numéro de chapitre, ou intervalle : 3, 4-9."),
    valeur: str = typer.Argument(..., help="vide, squelette, ecrit ou relu."),
    chemin: Path = _PATH,
) -> None:
    """Change le statut d'un ou de plusieurs chapitres (crée le fichier au besoin)."""
    try:
        asked = valeur.lower().replace("é", "e")
        status = progress.ALIASES.get(asked) or next((s for s in progress.STATUSES if s == asked), None)
        if status is None:
            raise BookaiError(f"Statut inconnu : {valeur} (attendu : {', '.join(progress.STATUSES)})")
        span = re.fullmatch(r"(\d+)(?:-(\d+))?", chapitres)
        if span is None:
            raise BookaiError(f"Chapitres attendus sous la forme 3 ou 4-9 : {chapitres}")
        wanted = set(range(int(span.group(1)), int(span.group(2) or span.group(1)) + 1))
        tomes = _tomes(chemin)
        if len(tomes) != 1:
            raise BookaiError(
                "Ce livre a plusieurs tomes : se placer dans le dossier du tome, ou le donner en argument"
            )
        _, directory, main = tomes[0]
        declared = progress.load(directory)
        chapters = declared.chapitres if declared else progress.estimate(directory, main)
        missing = wanted - {c.numero for c in chapters}
        if missing or not wanted:
            raise BookaiError(f"Chapitre absent : {', '.join(map(str, sorted(missing))) or chapitres}")
        for c in chapters:
            if c.numero in wanted:
                c.statut = status
        progress.save(directory, chapters)
    except BookaiError as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(1) from exc
    console.print(f"[green]✓[/green] chapitre(s) {escape(chapitres)} : {status}")
