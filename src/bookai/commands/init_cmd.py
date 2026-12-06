"""bookai init : arborescence + book.toml + git init + dépôt distant + inventaire du socle poussé."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.panel import Panel

from bookai import gitops, socle
from bookai.remote import create_project_remote
from bookai.templates.book_toml import render_book_toml
from bookai.templates.tree import PROJECT_DIRS

console = Console()

GITIGNORE_TEMPLATE = """\
# LaTeX
*.aux
*.log
*.toc
*.out
*.bbl
*.bcf
*.blg
*.fdb_latexmk
*.fls
*.synctex.gz
*.run.xml

# Build / exports
build/
exports/
# EPUB générés par `bookai export epub`
/epub/

# macOS
.DS_Store

# Editor
.vscode/
.idea/

# IA
.latex-correct/
"""

README_TEMPLATE = """\
# {name}

Projet créé avec [bookai](https://github.com/clacharm/bookai).

## Commandes utiles

```bash
bookai status
bookai compile
bookai correct sources/main.tex
bookai open pdf
```
"""

MAIN_TEX_TEMPLATE = r"""\documentclass[a4paper,11pt]{article}

\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage[french]{babel}
\usepackage{lmodern}
\usepackage{microtype}

\title{{{name}}}
\author{}
\date{\today}

\begin{document}

\maketitle

\section{Introduction}

% TODO : écrire l'introduction de votre livre ici.

\end{document}
"""


def init(
    name: str = typer.Argument(None, help="Nom du projet (sinon : nom du répertoire courant)."),
    no_git: bool = typer.Option(False, "--no-git", help="Ne pas faire git init."),
    force: bool = typer.Option(False, "--force", help="Écraser un book.toml existant."),
    remote: bool = typer.Option(
        True,
        "--remote/--no-remote",
        help="Créer le dépôt distant (réglages Git) et pousser ; inventaire du socle commité et poussé.",
    ),
) -> None:
    """Initialise un projet bookai dans le répertoire courant.

    Si le répertoire est sous un socle (racine des livres versionnée), le socle
    est tiré avant, puis l'inventaire ``projets.tsv`` est mis à jour, commité
    et poussé après : le nouveau projet est connu de toutes les machines.
    """
    cwd = Path.cwd()
    project_name = name or cwd.name
    books_root = None if no_git else socle.find_socle(cwd)
    if books_root is not None:
        pulled = socle.pull_socle(books_root)
        if pulled is not None:
            mark = "[green]✓[/green]" if pulled.success else "[yellow]![/yellow]"
            console.print(f"{mark} socle {books_root} : {socle.pull_summary(pulled)}")

    book_toml = cwd / "book.toml"
    if book_toml.exists() and not force:
        console.print("[red]book.toml existe déjà. Utiliser --force.[/red]")
        console.print(f"[dim]{book_toml}[/dim]")
        raise typer.Exit(code=1)

    # Crée les sous-répertoires.
    for d in PROJECT_DIRS:
        (cwd / d).mkdir(parents=True, exist_ok=True)
        # .gitkeep pour que git suive les dirs vides.
        (cwd / d / ".gitkeep").touch(exist_ok=True)

    # book.toml
    book_toml.write_text(render_book_toml(project_name), encoding="utf-8")

    # README minimal
    readme = cwd / "README.md"
    if not readme.exists():
        readme.write_text(README_TEMPLATE.format(name=project_name), encoding="utf-8")

    # .gitignore
    gitignore = cwd / ".gitignore"
    if not gitignore.exists():
        gitignore.write_text(GITIGNORE_TEMPLATE, encoding="utf-8")

    # Squelette LaTeX
    main_tex = cwd / "sources" / "main.tex"
    if not main_tex.exists():
        main_tex.write_text(MAIN_TEX_TEMPLATE.replace("{name}", project_name), encoding="utf-8")

    # git init + premier commit : le dépôt peut être poussé tel quel
    if not no_git and not (cwd / ".git").exists():
        try:
            gitops.init_with_commit(cwd, f"Création du projet {project_name} (bookai)")
        except Exception as exc:
            console.print(f"[yellow]Attention : dépôt Git incomplet : {exc}[/yellow]")
            console.print("[yellow]Le projet est créé ; vérifier `git status`.[/yellow]")

    console.print(f"[green]Projet '{project_name}' créé dans {cwd}.[/green]")
    console.print(f"[dim]{len(PROJECT_DIRS)} répertoires + book.toml + README.md + .gitignore + sources/main.tex[/dim]")

    # Dépôt distant dès le début, puis inventaire du socle commité et poussé.
    rel = cwd.resolve().relative_to(books_root).as_posix() if books_root is not None else cwd.name
    if remote and not no_git and gitops.is_repo(cwd):
        try:
            created = create_project_remote(cwd, rel.replace("/", "~"))
        except gitops.GitOpsError as exc:
            created = gitops.GitResult(False, str(exc))
        if created.success:
            console.print(f"[green]✓[/green] dépôt distant créé et poussé : {gitops.status(cwd).remote_url}")
        else:
            why = created.output.strip().splitlines()[-1] if created.output.strip() else "échec"
            console.print(f"[yellow]![/yellow] dépôt distant non créé : {why}")
            console.print("[dim]  Réessayer depuis la page Git du projet, ou : gh auth login[/dim]")
    if books_root is not None:
        inv = socle.publish_inventory(books_root, f"inventaire : {rel}")
        if inv is not None:
            mark = "[green]✓[/green]" if inv.success else "[yellow]![/yellow]"
            console.print(f"{mark} socle : {inv.output}")

    console.print()
    console.print(
        Panel(
            "[bold]Prochaines étapes[/bold]\n\n"
            "  1. Éditer [cyan]sources/main.tex[/cyan]\n"
            "  2. Compiler le PDF : [cyan]bookai compile[/cyan]\n"
            "  3. Lancer la correction : [cyan]bookai correct sources/main.tex[/cyan]\n"
            "  4. Sauvegarder : page Git du projet, ou [cyan]git push[/cyan]",
            border_style="green",
            title="bookai",
        )
    )
    raise typer.Exit(code=0)
