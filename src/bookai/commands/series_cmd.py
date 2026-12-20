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
series_app = typer.Typer(
    help="Séries : rangs des volumes, cohérence, migration, rangement sur disque.", no_args_is_help=True
)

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


@series_app.command("ranger")
def ranger_cmd(
    books_root: Path = _ROOT,
    dry_run: bool = typer.Option(False, "--dry-run", help="Afficher sans rien déplacer."),
) -> None:
    """Range chaque projet de série dans le dossier de sa série (liens recalculés et commités, projets.tsv réécrit)."""
    from bookai import series_layout, socle

    root = books_root.expanduser().resolve()
    plan = series_layout.plan(root)
    for issue in plan.issues:
        console.print(f"[red]{issue.level}[/red] {escape(issue.series)} : {escape(issue.message)}")
    if not plan.moves:
        console.print("Tous les projets de série sont rangés.")
        raise typer.Exit(code=1 if plan.issues else 0)
    if dry_run:
        for m in plan.moves:
            src, dst = m.source.relative_to(root).as_posix(), m.target.relative_to(root).as_posix()
            n = len(series_layout.outgoing_links(m.source))
            console.print(f"  {src} → {dst}" + (f"  ({n} lien(s) à recalculer)" if n else ""), markup=False)
        console.print(f"{len(plan.moves)} projet(s) à ranger.")
        return
    results = series_layout.apply(plan)
    for r in results:
        mark = "[green]✓[/green]" if r.success else "[red]✗[/red]"
        console.print(f"  {mark} {escape(r.move.source.relative_to(root).as_posix())} : {escape(r.message)}")
    if socle.is_socle(root) and socle.write_inventory(root):
        console.print(f"{socle.INVENTORY_FILE} réécrit (à commiter et pousser dans le socle).")
    failures = sum(not r.success for r in results)
    console.print(f"{len(results) - failures} projet(s) rangé(s), {failures} refus.")
    if failures or plan.issues:
        raise typer.Exit(code=1)


def _publish(root: Path, created: list[Path], remote: bool) -> None:
    """Dépôt distant de chaque projet créé, puis consignes des nouvelles collections et inventaire du socle.

    Le socle ne reçoit que ce que la commande a créé ; ``remote=False`` (``--no-remote``) : commits
    locaux, rien n'est poussé, ni les livres ni le socle.
    """
    from bookai import gitops, socle
    from bookai.remote import create_project_remote

    for d in created:
        rel = d.relative_to(root).as_posix()
        if remote and gitops.is_repo(d):
            try:
                r = create_project_remote(d, rel.replace("/", "~"))
            except gitops.GitOpsError as exc:
                r = gitops.GitResult(False, str(exc))
            why = r.output.strip().splitlines()[-1] if r.output.strip() else ""
            mark = "[green]✓[/green]" if r.success else "[yellow]![/yellow]"
            console.print(
                f"  {mark} {escape(rel)} : dépôt distant " + ("créé" if r.success else f"non créé ({escape(why)})")
            )
    if socle.is_socle(root):
        # Seules les collections que cette commande a créées, jamais le travail en cours d'une
        # autre session ; --no-remote : commits locaux, rien n'est poussé.
        folders = socle.new_collection_folders(root, created)
        if folders:
            specs = socle.publish_collection_specs(
                root, "consignes : specs/ des nouvelles collections", folders=folders, push=remote
            )
            if specs is not None:
                mark = "[green]✓[/green]" if specs.success else "[yellow]![/yellow]"
                console.print(f"{mark} socle : {escape(specs.output)}")
        inv = socle.publish_inventory(root, f"inventaire : {len(created)} projet(s) de série", push=remote)
        if inv is not None:
            console.print(
                ("[green]✓[/green]" if inv.success else "[yellow]![/yellow]") + f" socle : {escape(inv.output)}"
            )


@series_app.command("new")
def new_cmd(
    name: str = typer.Argument(..., help="Nom de la série (« Fondements de l'informatique »)."),
    titre: list[str] = typer.Option([], "--titre", "-t", help="Titre d'un tome, dans l'ordre (répéter)."),
    tomes: int = typer.Option(0, "--tomes", "-n", min=0, help="Nombre de tomes sans titre (si pas de --titre)."),
    dossier: str = typer.Option(None, "--dir", help="Nom court du dossier de série ([library] series_dir)."),
    groupe: str = typer.Option("", "--groupe", help="Dossier de regroupement (ex. Pedagogie/BUT/GEII)."),
    un_depot: bool = typer.Option(False, "--un-depot", help="Un seul dépôt multi-volume au lieu d'un dépôt par tome."),
    parent: str = typer.Option(None, "--parent", help="Collection mère (sous-collection : « Mathématiques »)."),
    parent_dir: str = typer.Option(None, "--parent-dir", help="Nom court du dossier de la collection mère."),
    rang_collection: int = typer.Option(
        None, "--rang-collection", min=0, help="Avec --parent : rang de la sous-collection dans la collection mère."
    ),
    remote: bool = typer.Option(True, "--remote/--no-remote", help="Créer les dépôts distants et pousser."),
    books_root: Path = _ROOT,
) -> None:
    """Crée une série rangée : dossier de série, tomes (livre standard), rangs dans book.toml, dépôts."""
    from bookai import series_bootstrap

    root = books_root.expanduser().resolve()
    try:
        created = series_bootstrap.create_series(
            root,
            name,
            titles=titre or None,
            count=tomes or None,
            series_dir=dossier,
            group=groupe,
            one_repo=un_depot,
            parent=parent,
            parent_dir=parent_dir,
            collection_rank=rang_collection,
        )
    except (BookaiError, ValueError) as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(code=1) from exc
    for d in created:
        console.print(f"[green]✓[/green] {escape(d.relative_to(root).as_posix())}")
    _publish(root, created, remote)


@series_app.command("ajouter")
def ajouter_cmd(
    name: str = typer.Argument(..., help="Nom de la série existante."),
    titre: str = typer.Option(None, "--titre", "-t", help="Titre du nouveau tome."),
    remote: bool = typer.Option(True, "--remote/--no-remote", help="Créer le dépôt distant et pousser."),
    books_root: Path = _ROOT,
) -> None:
    """Ajoute un tome (projet séparé) au rang suivant de la série, dans son dossier de série."""
    from bookai import series_bootstrap

    root = books_root.expanduser().resolve()
    try:
        created = series_bootstrap.add_volume(root, name, title=titre)
    except (BookaiError, ValueError) as exc:
        console.print(f"[red]{escape(str(exc))}[/red]")
        raise typer.Exit(code=1) from exc
    console.print(f"[green]✓[/green] {escape(created.relative_to(root).as_posix())}")
    _publish(root, [created], remote)
