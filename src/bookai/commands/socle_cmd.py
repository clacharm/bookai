"""bookai socle : dépôt Git de la racine des livres (_shared, _ressources, projets.tsv)."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from bookai import gitops, socle, user_settings

console = Console()
socle_app = typer.Typer(help="Socle : dépôt Git de la racine des livres.", no_args_is_help=True)

_ROOT = typer.Option(Path.home() / "Mes_Livres", "--root", help="Racine des livres (le socle).")


def _require_socle(root: Path) -> Path:
    root = root.resolve()
    if not socle.is_socle(root):
        console.print(f"[red]{root} n'est pas un dépôt Git : pas de socle.[/red]")
        raise typer.Exit(code=1)
    return root


@socle_app.command("status")
def status_cmd(books_root: Path = _ROOT) -> None:
    """État du socle : modifications, inventaire, projets non restaurables ou non exclus."""
    root = _require_socle(books_root)
    st = socle.status(root)
    repo = st.repo
    sync = f"↑{repo.ahead} ↓{repo.behind}" if repo.upstream else "pas de branche suivie"
    console.print(f"[bold]Socle[/bold] {root}  [cyan]{repo.branch}[/cyan]  {sync}  {repo.remote_url}")
    console.print(f"  {len(repo.files)} fichier(s) modifié(s) · {st.n_repos} dépôt(s) de projets")
    if st.inventory_stale:
        console.print(f"  [yellow]{socle.INVENTORY_FILE} n'est plus à jour : bookai socle inventaire[/yellow]")
    for label, paths in (
        ("sans distant (non restaurable)", st.without_remote),
        ("projet sans dépôt Git", st.without_repo),
        ("NON exclu du socle (.gitignore)", st.not_excluded),
    ):
        for p in paths:
            console.print(f"  [yellow]![/yellow] {label} : {p}")
    if st.not_excluded:
        raise typer.Exit(code=4)


@socle_app.command("inventaire")
def inventaire_cmd(books_root: Path = _ROOT) -> None:
    """Régénère projets.tsv (chemin, distant, branche de chaque dépôt de projet)."""
    root = _require_socle(books_root)
    written = socle.write_inventory(root)
    n = len(socle.inventory(root))
    console.print(f"{socle.INVENTORY_FILE} : {n} dépôt(s), " + ("mis à jour" if written else "déjà à jour"))


def _print_ops(ops: list[socle.ProjectOp]) -> int:
    failures = 0
    for op in ops:
        mark = "[green]✓[/green]" if op.success else "[red]✗[/red]"
        failures += 0 if op.success else 1
        console.print(f"  {mark} {op.path} : {op.output}")
    return failures


@socle_app.command("update")
def update_cmd(books_root: Path = _ROOT) -> None:
    """Met à jour les projets : tire le socle, clone les projets de l'inventaire absents, régénère l'inventaire."""
    root = _require_socle(books_root)
    report = socle.update(root)
    if report.socle is not None:
        mark = "[green]✓[/green]" if report.socle.success else "[red]✗[/red]"
        console.print(f"{mark} socle : {socle.pull_summary(report.socle)}")
    else:
        console.print("  socle : pas de branche suivie, pas de pull")
    failures = 0
    if report.relocated:
        console.print(f"{len(report.relocated)} projet(s) déplacé(s) au chemin de l'inventaire")
        failures += _print_ops(report.relocated)
    console.print(f"{len(report.restored)} projet(s) à restaurer")
    failures += _print_ops(report.restored)
    console.print(f"{socle.INVENTORY_FILE} : " + ("mis à jour" if report.inventory_updated else "déjà à jour"))
    if failures:
        raise typer.Exit(code=1)


@socle_app.command("pull")
def pull_cmd(books_root: Path = _ROOT) -> None:
    """git pull --ff-only dans chaque dépôt de projet qui suit une branche distante."""
    root = _require_socle(books_root)
    ops = socle.pull_all(root)
    console.print(f"{len(ops)} dépôt(s)")
    if _print_ops(ops):
        raise typer.Exit(code=1)


@socle_app.command("nouveaux")
def nouveaux_cmd(
    books_root: Path = _ROOT,
    cloner: bool = typer.Option(False, "--cloner", help="Cloner chaque dépôt trouvé à l'emplacement proposé."),
) -> None:
    """Dépôts de l'hébergeur (préfixes livre/peda) absents de l'inventaire : livres créés sur une autre machine."""
    root = _require_socle(books_root)
    try:
        cands = socle.remote_candidates(root, user_settings.load().git)
    except gitops.GitOpsError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from exc
    if not cands:
        console.print("Aucun nouveau dépôt chez l'hébergeur.")
        return
    failures = 0
    for c in cands:
        note = "  (dossier déjà présent)" if c.exists_locally else ""
        console.print(f"  [bold]{c.name}[/bold]  {c.updated_at[:10]}  → {c.suggested_path}{note}")
        if cloner and not c.exists_locally:
            op = socle.clone_project(root, c.url, c.suggested_path)
            failures += _print_ops([op])
    if not cloner:
        console.print("Relancer avec --cloner pour les récupérer, ou depuis la page Socle de la GUI.")
    if failures:
        raise typer.Exit(code=1)
