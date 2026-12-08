"""bookai compile : recompile via latexmk."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from bookai.compile_runner import CompileResult, latexmk_available, run_latexmk_variant, run_prebuild, title_to_filename
from bookai.documents import project_env
from bookai.errors import BookaiError, LatexCompileError
from bookai.project import BookaiProject
from bookai.series import prepare_series_file
from bookai.titles import compilation_title

console = Console()


def compile_cmd(
    tome: str = typer.Argument(None, help="Nom du tome (collection multi-volume). Sinon : projet entier."),
    clean: bool = typer.Option(False, "--clean", help="Nettoyer les fichiers temporaires avant."),
    version: str = typer.Option(
        "standard",
        "--version",
        "-V",
        help="Version à compiler : standard, le nom d'une [[latex.versions]] du book.toml (ex. enseignant), "
        "ou « toutes » (standard puis chaque version).",
    ),
    translations: bool = typer.Option(
        False, "--translations", "-t", help="Compiler aussi chaque traduction du book.toml (livre-<langue>.pdf)."
    ),
) -> None:
    """Compile le projet via latexmk (commande définie dans book.toml)."""
    _ = clean  # réservé pour v0.2
    cwd = Path.cwd()
    try:
        project = BookaiProject.from_root(cwd)
    except BookaiError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc

    if not latexmk_available():
        console.print("[red]latexmk n'est pas installé.[/red]")
        raise typer.Exit(code=1)

    main = project.main_tex
    if tome and project.config.structure.mode == "multi-volume":
        main = project.root / tome / Path(project.config.latex.main).name

    if not main.is_file():
        console.print(f"[red]Fichier principal introuvable : {main}[/red]")
        raise typer.Exit(code=1)

    console.print(f"[dim]Compilation : {main}[/dim]")
    try:
        env = project_env(project.root, project.config)
        failed = run_prebuild(
            project.root,
            project.config.latex.prebuild,
            project.config.latex.command,
            project.config.latex.timeout,
            env,
        )
        if failed is not None:
            console.print(f"[red]Compilation préalable échouée.[/red]\n{failed.log_tail}")
            raise typer.Exit(code=2)
        prepare_series_file(project.root, project.config, main)
        stem = title_to_filename(compilation_title(project.root, project.config, main) or "")
        known = [v.name for v in project.config.latex.versions]
        if version == "toutes":
            targets = ["standard", *known]
        elif version == "standard" or version in known:
            targets = [version]
        else:
            console.print(
                f"[red]Version inconnue : {version} (connues : standard, {', '.join(known) or 'aucune autre'}).[/red]"
            )
            raise typer.Exit(code=1)
        results = []
        for target in targets:
            if len(targets) > 1:
                console.print(f"[dim]Version : {target}[/dim]")
            results.append(
                (
                    target,
                    run_latexmk_variant(
                        main,
                        project.config.latex.command,
                        variant=target,
                        output_stem=stem or None,
                        timeout=project.config.latex.timeout,
                        env=env,
                        versions=project.config.latex.versions,
                    ),
                )
            )
    except LatexCompileError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=2) from exc

    if translations and project.config.translations:
        from bookai.translation import build as translation_build
        from bookai.translation.workspace import TranslationError, Workspace

        for t in project.config.translations:
            console.print(f"[dim]Traduction : {t.lang} ({t.main})[/dim]")
            try:
                built = translation_build.build(Workspace(project.root, t.lang))
            except (TranslationError, LatexCompileError) as exc:
                console.print(str(exc), style="red", markup=False)
                raise typer.Exit(code=2) from exc
            results.append(
                (
                    t.lang,
                    CompileResult(
                        success=bool(built.compiled),
                        duration_seconds=built.duration_seconds,
                        return_code=0 if built.compiled else 1,
                        log_tail=built.log_tail,
                        pdf_name=built.pdf,
                    ),
                )
            )

    failed_any = False
    for target, result in results:
        tag = "" if len(results) == 1 else f" ({target})"
        if result.success:
            done = f"Compilation OK{tag} ({result.duration_seconds:.1f}s) : {result.pdf_name}"
            console.print(f"[green]{done}[/green]")
            continue
        failed_any = True
        console.print(
            f"[red]Compilation échouée{tag} (exit={result.return_code}, {result.duration_seconds:.1f}s).[/red]"
        )
        console.print("[dim]Dernières lignes du log :[/dim]")
        console.print(result.log_tail)
    raise typer.Exit(code=2 if failed_any else 0)
