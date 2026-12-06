"""Compilation séquentielle de tous les livres de la bibliothèque."""

from __future__ import annotations

import re
from enum import StrEnum
from pathlib import Path

import typer
from rich.console import Console

from bookai.compile_lock import CompileBusy, compile_slot
from bookai.compile_runner import latexmk_available, run_latexmk_variant, run_prebuild, title_to_filename
from bookai.documents import project_env
from bookai.errors import BookaiError, LatexCompileError
from bookai.project import BookaiProject
from bookai.titles import compilation_title
from bookai.web.scanner import find_project_dirs

console = Console()


class PdfVariant(StrEnum):
    standard = "standard"
    ereader = "ereader"
    both = "both"


def _project_mains(project: BookaiProject) -> list[Path]:
    """Livre assemblé éventuel, puis principal de chaque tome, sans doublon."""
    cfg = project.config
    if cfg.structure.mode != "multi-volume" or not cfg.structure.volumes:
        return [project.main_tex]
    mains: list[Path] = []
    for volume in cfg.structure.volumes:
        directory = project.root / volume
        expected = directory / Path(cfg.latex.main).name
        candidates = [expected, directory / "livre.tex", directory / "main.tex"]
        main = next((p for p in candidates if p.is_file()), None)
        if main is None and directory.resolve().is_relative_to(project.root):
            standalone = [
                p
                for p in sorted(directory.glob("*.tex"))
                if not p.name.startswith("__")
                and p.is_file()
                and p.resolve().is_relative_to(project.root)
                and re.search(r"(?m)^\s*\\documentclass\b", p.read_text(encoding="utf-8", errors="replace"))
            ]
            if len(standalone) == 1:
                main = standalone[0]
        mains.append(main or expected)
    # Certaines collections ont aussi un livre complet à la racine.
    if project.main_tex.parent == project.root and project.main_tex not in mains:
        mains.insert(0, project.main_tex)
    return list(dict.fromkeys(mains))


def compile_all_cmd(
    books_root: Path = typer.Option(Path.home() / "Mes_Livres", "--root", help="Racine des projets bookai."),
    variant: PdfVariant = typer.Option(PdfVariant.standard, "--variant", help="PDF standard, liseuse, ou les deux."),
    force: bool = typer.Option(False, "--force", help="Forcer latexmk à recompiler même les sources inchangées."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Lister les livres et tomes sans compiler ni écrire."),
) -> None:
    """Compile tous les livres et tomes ; continue après une erreur et affiche un bilan.

    Même périmètre que la bibliothèque : projets imbriqués inclus, archives et
    recueils de documents autonomes exclus. Les dépendances sont compilées une
    seule fois par projet. Les PDF sont publiés sous le titre de chaque livre.
    """
    root = books_root.expanduser().resolve()
    if not root.is_dir():
        console.print(f"[red]Racine introuvable : {root}[/red]")
        raise typer.Exit(code=1)
    if not dry_run and not latexmk_available():
        console.print("[red]latexmk n'est pas installé.[/red]")
        raise typer.Exit(code=1)

    variants = ("standard", "ereader") if variant == PdfVariant.both else (variant.value,)
    succeeded = 0
    planned = 0
    skipped = 0
    failures: list[str] = []
    for project_dir in find_project_dirs(root):
        label = project_dir.relative_to(root).as_posix()
        try:
            project = BookaiProject.from_root(project_dir)
        except (BookaiError, OSError) as exc:
            failures.append(label)
            console.print(f"[red]✗ {label} : {exc}[/red]")
            continue
        cfg = project.config
        if cfg.documents is not None:
            skipped += 1
            continue

        try:
            mains = _project_mains(project)
        except OSError as exc:
            failures.append(label)
            console.print(f"[red]✗ {label} : {exc}[/red]")
            continue
        valid: list[Path] = []
        for main in mains:
            if not main.resolve().is_relative_to(project.root) or not main.is_file():
                relative = main.relative_to(project.root) if main.is_relative_to(project.root) else main
                failures.append(f"{label} : {relative} introuvable ou hors du projet")
                console.print(f"[red]✗ Fichier principal introuvable ou hors du projet : {main}[/red]")
                continue
            valid.append(main)
            planned += len(variants)
            if dry_run:
                title = compilation_title(project_dir, cfg, main) or main.stem
                for pdf_variant in variants:
                    console.print(f"{main.relative_to(root)} → {title} ({pdf_variant})", markup=False)
        if dry_run or not valid:
            continue

        command = cfg.latex.command + (" -g" if force else "")
        try:
            with compile_slot(project_dir):
                env = project_env(project_dir, cfg)
                prebuild = run_prebuild(project_dir, cfg.latex.prebuild, command, cfg.latex.timeout, env)
                if prebuild is not None:
                    failures.append(f"{label} : compilation préalable")
                    console.print(f"[red]✗ {label} : compilation préalable échouée[/red]")
                    console.print(prebuild.log_tail, markup=False)
                    continue
                for main in valid:
                    stem = title_to_filename(compilation_title(project_dir, cfg, main) or "") or None
                    for pdf_variant in variants:
                        target_label = f"{main.relative_to(root)} ({pdf_variant})"
                        console.print(f"Compilation : {target_label}", markup=False)
                        try:
                            result = run_latexmk_variant(
                                main,
                                command,
                                variant=pdf_variant,
                                timeout=cfg.latex.timeout,
                                env=env,
                                output_stem=stem,
                            )
                        except (LatexCompileError, OSError) as exc:
                            failures.append(target_label)
                            console.print(f"[red]✗ {target_label} : {exc}[/red]")
                            continue
                        if result.success:
                            succeeded += 1
                            console.print(f"[green]✓ {result.pdf_name or main.with_suffix('.pdf').name}[/green]")
                        else:
                            failures.append(target_label)
                            console.print(f"[red]✗ {target_label} (exit={result.return_code})[/red]")
                            console.print(result.log_tail, markup=False)
        except (CompileBusy, LatexCompileError, OSError) as exc:
            failures.append(label)
            console.print(f"[red]✗ {label} : {exc}[/red]")

    if dry_run:
        console.print(f"Simulation : {planned} compilation(s) prévue(s), {skipped} recueil(s) de documents exclus.")
    else:
        console.print(f"Bilan : {succeeded}/{planned} PDF compilés, {skipped} recueil(s) de documents exclus.")
    if failures:
        console.print(f"[red]{len(failures)} échec(s) :[/red]")
        for failure in failures:
            console.print(f"  - {failure}", markup=False)
        raise typer.Exit(code=2)
