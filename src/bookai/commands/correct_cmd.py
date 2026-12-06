"""bookai correct : utilise l'API publique de latex-correct (v0.3.1+)."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from bookai.errors import LatexCorrectIntegrationError
from bookai.project import BookaiProject

console = Console()


def correct(
    target: Path = typer.Argument(..., exists=True, help="Fichier .tex à corriger."),
    providers: str = typer.Option("languagetool", "--providers"),
    allow_dirty: bool = typer.Option(False, "--allow-dirty"),
    backup: bool = typer.Option(False, "--backup"),
    dry_run: bool = typer.Option(False, "--dry-run"),
    picky: bool = typer.Option(
        False,
        "--picky",
        help="Active le mode 'picky' de LanguageTool (détecte plus de fautes : a/à, ce/se, etc.).",
    ),
) -> None:
    """Lance la correction interactive sur un fichier (via API latex-correct)."""
    # Import lazy pour permettre la collecte des tests même sans latex-correct
    try:
        from latex_correct import (
            CorrectionSession,
            GitDirtyError,
            InteractiveOptions,
            Project,
            find_config,
            load_config,
            require_clean,
            run_interactive_fix_loop,
        )
    except ImportError as exc:
        raise LatexCorrectIntegrationError(f"latex-correct n'est pas disponible : {exc}") from exc

    # Charge book.toml si présent — la racine = parent du target
    project_root = target.parent
    try:
        bookai_project = BookaiProject.from_root(project_root)
        lang = bookai_project.config.project.language
    except Exception:
        lang = "fr"  # fallback si pas de book.toml

    # Sécurité Git
    if not allow_dirty:
        try:
            require_clean(target, allow_dirty=False)
        except GitDirtyError as exc:
            console.print(f"[red]{exc}[/red]")
            raise typer.Exit(code=4) from exc

    # Config latex-correct (auto-détection ou book.toml dérivée)
    config_path = find_config(target)
    cfg = load_config(config_path)
    base_dir = config_path.parent if config_path else target.parent
    allowlist = frozenset(cfg.resolve_allowlist(base_dir))

    if config_path:
        console.print(f"[dim]Config latex-correct : {config_path}[/dim]")
    if allowlist:
        console.print(f"[dim]Allowlist : {len(allowlist)} terme(s)[/dim]")

    # Session
    project = Project.from_path(target)
    provider_names = [p.strip() for p in providers.split(",") if p.strip()]
    session = CorrectionSession(
        project=project,
        providers=provider_names,
        language=lang,
        interactive=True,
        allowlist=allowlist,
        picky=picky,
    )

    try:
        stats = run_interactive_fix_loop(
            session,
            console=console,
            options=InteractiveOptions(
                persist_decisions=True,
                project_root_for_decisions=project_root,
            ),
        )

        console.print()
        console.print(
            f"[green]Accepté : {stats.accepted}[/green]   "
            f"[red]Rejeté : {stats.rejected}[/red]   "
            f"[yellow]Ignoré : {stats.ignored}[/yellow]   "
            f"[dim]Auto-skip : {stats.auto_skipped}[/dim]"
        )

        if stats.accepted > 0 and not dry_run:
            n = session.apply(backup=backup)
            console.print(f"[green]{n} correction(s) écrite(s) dans {target}.[/green]")
        elif stats.accepted > 0 and dry_run:
            console.print("[dim]Dry-run : aucune écriture.[/dim]")
    finally:
        session.close()

    raise typer.Exit(code=0)
