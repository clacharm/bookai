"""bookai status : état du projet (git, fichiers, dernière compilation)."""

from __future__ import annotations

from pathlib import Path

from rich.console import Console
from rich.table import Table

from bookai.config import load_book_toml
from bookai.errors import ConfigError
from bookai.git import git_branch, git_has_commits, git_status_porcelain

console = Console()


def status() -> None:
    """Affiche l'état du projet bookai courant."""
    cwd = Path.cwd()
    book_toml = cwd / "book.toml"

    table = Table(title=f"bookai status — {cwd.name}", show_header=False)
    table.add_column("Champ", style="cyan")
    table.add_column("Valeur")

    # book.toml
    cfg = None
    if book_toml.is_file():
        try:
            cfg = load_book_toml(book_toml)
            table.add_row("Projet", cfg.project.name)
            mode_str: str = cfg.project.type
            if cfg.structure.mode == "multi-volume":
                mode_str = f"{mode_str} ({len(cfg.structure.volumes)} volume(s))"
            table.add_row("Type", mode_str)
            table.add_row("Langue", cfg.project.language)
            table.add_row("Format", cfg.formats.primary)
            main_label = "Main LaTeX"
            if cfg.structure.mode == "multi-volume":
                main_label += " (défaut)"
            table.add_row(main_label, cfg.latex.main)
        except ConfigError as exc:
            table.add_row("book.toml", f"[red]{exc}[/red]")
    else:
        table.add_row("book.toml", "[red]absent[/red] — lancer `bookai init`")

    # Git
    if (cwd / ".git").exists():
        branch = git_branch(cwd) or "détachée"
        has_commits = git_has_commits(cwd)
        try:
            porcelain = git_status_porcelain(cwd)
            n_modified = sum(1 for line in porcelain.splitlines() if line.strip())
        except Exception as exc:  # noqa: BLE001
            git_state = f"erreur : {exc}"
        else:
            if has_commits:
                git_state = f"branche {branch}, {n_modified} fichier(s) modifié(s)"
            elif n_modified > 0:
                git_state = f"branche {branch} (aucun commit), {n_modified} fichier(s) à committer"
            else:
                git_state = f"branche {branch} (aucun commit)"
        table.add_row("Git", git_state)
    else:
        table.add_row("Git", "[dim]non initialisé[/dim]")

    # Fichiers .tex
    tex_files = list(cwd.rglob("*.tex"))
    table.add_row("Fichiers .tex", str(len(tex_files)))

    # Dernière compilation
    compil_dir = cwd / "reports" / "compilation"
    log_files = list(compil_dir.glob("*.log")) if compil_dir.exists() else []
    if log_files:
        latest = max(log_files, key=lambda p: p.stat().st_mtime)
        table.add_row("Dernière compil", latest.name)
    else:
        table.add_row("Dernière compil", "[dim]aucune[/dim]")

    console.print(table)

    # Table dédiée aux volumes si collection multi-volume
    if cfg is not None and cfg.structure.mode == "multi-volume" and cfg.structure.volumes:
        vol_table = Table(
            title=f"Volumes ({len(cfg.structure.volumes)})",
            show_header=True,
        )
        vol_table.add_column("Volume", style="cyan")
        vol_table.add_column("Fichiers .tex", justify="right", style="yellow")
        vol_table.add_column("Présent ?", justify="center")
        for vol in cfg.structure.volume_dirs:
            vol_path = cwd / vol
            if vol_path.is_dir():
                n_tex = len(list(vol_path.rglob("*.tex")))
                presence = "[green]✓[/green]"
            else:
                n_tex = 0
                presence = "[red]✗[/red]"
            vol_table.add_row(vol, str(n_tex), presence)
        console.print(vol_table)
