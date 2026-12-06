"""bookai sync-config : génère latex-correct.toml depuis book.toml."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from bookai.errors import BookaiError
from bookai.project import BookaiProject

console = Console()


LATEX_CORRECT_TOML_TEMPLATE = """\
# Généré automatiquement par `bookai sync-config` depuis book.toml.
# NE PAS éditer manuellement — modifier book.toml puis relancer la commande.

[language]
default = "{language}"

[providers]
default = {providers}

[terms]
allow = {allow_terms}

[latex]
compile = "{compile_command}"
"""


def sync_config(
    output: Path = typer.Option(
        None,
        "--output",
        "-o",
        help="Chemin du latex-correct.toml généré (défaut : ./latex-correct.toml).",
    ),
) -> None:
    """Génère latex-correct.toml depuis book.toml (dérivation unidirectionnelle)."""
    cwd = Path.cwd()
    try:
        project = BookaiProject.from_root(cwd)
    except BookaiError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    target = output or (cwd / "latex-correct.toml")

    # Mapping book.toml → latex-correct.toml
    providers_list = project.config.correction.default_providers
    providers_repr = repr(providers_list).replace("'", '"')

    content = LATEX_CORRECT_TOML_TEMPLATE.format(
        language=project.config.project.language,
        providers=providers_repr,
        allow_terms="[]",  # vide par défaut, à compléter à la main
        compile_command=project.config.latex.command,
    )

    target.write_text(content, encoding="utf-8")
    console.print(f"[green]Généré : {target}[/green]")
    raise typer.Exit(code=0)
