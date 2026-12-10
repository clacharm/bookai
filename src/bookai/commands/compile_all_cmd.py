"""Compilation séquentielle de tous les livres de la bibliothèque."""

from __future__ import annotations

import re
import shutil
from enum import StrEnum
from pathlib import Path

import typer
from rich.console import Console

from bookai import epub
from bookai.compile_lock import CompileBusy, compile_slot
from bookai.compile_runner import latexmk_available, run_latexmk_variant, run_prebuild, title_to_filename
from bookai.config import BookaiConfig, TranslationConfig
from bookai.documents import project_env
from bookai.errors import BookaiError, LatexCompileError
from bookai.library import in_library
from bookai.project import BookaiProject
from bookai.series import prepare_series_file, student_version, volume_main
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
    mains = [volume_main(project.root, cfg, volume) for volume in cfg.structure.volume_dirs]
    # Certaines collections ont aussi un livre complet à la racine.
    if project.main_tex.parent == project.root and project.main_tex not in mains:
        mains.insert(0, project.main_tex)
    return list(dict.fromkeys(mains))


def _copy_to_output(produced: Path, output: Path, name: str, copied: set[str]) -> str | None:
    """Copie ``produced`` dans ``output`` sous ``name`` ; un nom déjà pris dans ce passage reçoit « (2) »."""
    stem, suffix = Path(name).stem, Path(name).suffix
    candidate, n = name, 2
    while candidate in copied:
        candidate, n = f"{stem} ({n}){suffix}", n + 1
    try:
        output.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(produced, output / candidate)
    except OSError as exc:
        console.print(f"[red]✗ copie vers {output} : {exc}[/red]")
        return None
    copied.add(candidate)
    return candidate


def _tome_of(project: BookaiProject, main: Path) -> str | None:
    """Dossier du tome pour un projet multi-volume ; None pour le livre entier."""
    if project.config.structure.mode != "multi-volume" or main.parent == project.root:
        return None
    return main.parent.name


_INCLUDEPDF = re.compile(r"(?m)^[^%\n]*\\includepdf\b")
_BOOK_CONTENT = re.compile(r"(?m)^[^%\n]*\\(?:input|include|chapter)\b")
_SECTION = re.compile(r"(?m)^[^%\n]*\\section\b")


def _is_pdf_assembly(main: Path) -> bool:
    """Fascicule qui assemble des PDF déjà compilés (\\includepdf) : pas de texte à convertir en EPUB.

    Plusieurs PDF inclus sans chapitre ni fichier inclus (une courte introduction est permise),
    ou un seul PDF sans aucune section.
    """
    try:
        text = main.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    pdfs = len(_INCLUDEPDF.findall(text))
    if pdfs == 0 or _BOOK_CONTENT.search(text):
        return False
    return pdfs >= 2 or not _SECTION.search(text)


def _export_one_epub(
    project: BookaiProject,
    main: Path,
    env: dict[str, str] | None,
    output_dir: Path | None,
    copied: set[str],
    failures: list[str],
    root: Path,
) -> int:
    """EPUB d'un livre ou d'un tome (et sa copie dans la sortie) ; 1 si réussi, sinon 0."""
    label = f"{main.relative_to(root)} (EPUB)"
    title = compilation_title(project.root, project.config, main) or main.stem
    console.print(f"Export EPUB : {label}", markup=False)
    try:
        result = epub.export_epub(
            project.root,
            epub.epub_source(project.root, project.config, main),
            tome=_tome_of(project, main),
            epubcheck_jar=epub.find_epubcheck_for_project(project.root),
            timeout=project.config.latex.timeout,
            base_env=env,
            title=title,
        )
    except (LatexCompileError, OSError) as exc:
        failures.append(label)
        console.print(f"[red]✗ {label} : {exc}[/red]")
        return 0
    if result.epub_path is None or not result.epub_path.is_file():
        failures.append(label)
        console.print(f"[red]✗ {label} (exit={result.return_code})[/red]")
        console.print(result.log_tail, markup=False)
        return 0
    console.print(f"[green]✓ {result.epub_path.name}[/green]")
    if output_dir is not None:
        _copy_to_output(result.epub_path, output_dir, f"{title_to_filename(title) or main.stem}.epub", copied)
    return 1


def _publish_student(
    project_dir: Path,
    cfg: BookaiConfig,
    main: Path,
    output_dir: Path | None,
    copied: set[str],
    failures: list[str],
    root: Path,
) -> int:
    """Version étudiant du volume relié : tâche qui la produit, copie « … (version étudiant).pdf »."""
    from bookai import documents
    from bookai.compile_runner import publish_pdf_copy

    student = student_version(project_dir, cfg, main)
    if student is None:
        return 0
    label = f"{main.relative_to(root)} (version étudiant)"
    console.print(f"Compilation : {label}", markup=False)
    if student.task:
        try:
            done = documents.run_task(project_dir, cfg, student.task, timeout=cfg.latex.timeout * 4)
        except (documents.DocumentError, LatexCompileError, OSError) as exc:
            failures.append(label)
            console.print(f"[red]✗ {label} : {exc}[/red]")
            return 0
        if not done.success:
            failures.append(label)
            console.print(f"[red]✗ {label} (tâche {student.task}, exit={done.return_code})[/red]")
            console.print(done.log_tail, markup=False)
            return 0
    if not student.pdf.is_file():
        failures.append(label)
        console.print(f"[red]✗ {label} : {student.pdf.name} introuvable[/red]")
        return 0
    name = publish_pdf_copy(student.pdf, main.parent / f"{title_to_filename(student.title)}.pdf")
    console.print(f"[green]✓ {name}[/green]")
    if output_dir is not None:
        _copy_to_output(main.parent / name, output_dir, name, copied)
    return 1


def _generate_translation(project_dir: Path, t: TranslationConfig, failures: list[str]) -> bool:
    """Régénère ``livre-<langue>.tex`` depuis les unités traduites (titre, série) ; False si impossible."""
    from bookai.translation import build as translation_build
    from bookai.translation.workspace import TranslationError, Workspace

    try:
        translation_build.generate(Workspace(project_dir, t.lang))
    except (TranslationError, OSError) as exc:
        failures.append(f"{project_dir.name} : traduction {t.lang}")
        console.print(f"[red]✗ traduction {t.lang} : {exc}[/red]")
        return False
    return True


def compile_all_cmd(
    books_root: Path = typer.Option(Path.home() / "Mes_Livres", "--root", help="Racine des projets bookai."),
    variant: PdfVariant = typer.Option(PdfVariant.standard, "--variant", help="PDF standard, liseuse, ou les deux."),
    force: bool = typer.Option(False, "--force", help="Forcer latexmk à recompiler même les sources inchangées."),
    dry_run: bool = typer.Option(False, "--dry-run", help="Lister les livres et tomes sans compiler ni écrire."),
    with_epub: bool = typer.Option(
        False, "--epub", help="Exporter aussi l'EPUB de chaque livre et tome (tex4ebook : plusieurs minutes chacun)."
    ),
    output: Path | None = typer.Option(
        None,
        "--sortie",
        help="Copier tous les PDF et EPUB produits dans ce dossier, nommés d'après le titre de chaque livre.",
    ),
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
    if with_epub and not dry_run and not epub.tex4ebook_available():
        console.print("[red]tex4ebook n'est pas installé (TeX Live) : --epub impossible.[/red]")
        raise typer.Exit(code=1)
    output_dir = output.expanduser().resolve() if output is not None else None
    copied: set[str] = set()
    epub_planned = 0
    epub_ok = 0
    assemblies = 0  # fascicules qui assemblent des PDF : pas d'EPUB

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
        if not in_library(cfg):  # recueil sans tomes ; d'un recueil à tomes, seuls les tomes
            skipped += 1
            continue

        try:
            mains = _project_mains(project)
        except OSError as exc:
            failures.append(label)
            console.print(f"[red]✗ {label} : {exc}[/red]")
            continue
        # Traductions déclarées, après l'original : livre-<langue>.tex est régénéré avant compilation.
        translated = {project_dir / t.main: t for t in cfg.translations}
        mains = [*mains, *(m for m in translated if m not in mains)]
        valid: list[Path] = []
        for main in mains:
            t = translated.get(main)
            if t is not None and t.total and t.translated < t.total:
                console.print(f"Note : traduction {t.lang} incomplète ({t.translated}/{t.total})", markup=False)
            exists = main.is_file() or t is not None
            if not main.resolve().is_relative_to(project.root) or not exists:
                relative = main.relative_to(project.root) if main.is_relative_to(project.root) else main
                failures.append(f"{label} : {relative} introuvable ou hors du projet")
                console.print(f"[red]✗ Fichier principal introuvable ou hors du projet : {main}[/red]")
                continue
            valid.append(main)
            student = student_version(project_dir, cfg, main)
            planned += len(variants) + int(student is not None)
            assembly = with_epub and main.is_file() and _is_pdf_assembly(epub.epub_source(project_dir, cfg, main))
            epub_planned += int(with_epub and not assembly)
            assemblies += int(assembly)
            if dry_run:
                title = compilation_title(project_dir, cfg, main) or main.stem
                for pdf_variant in variants:
                    console.print(f"{main.relative_to(root)} → {title} ({pdf_variant})", markup=False)
                if student is not None:
                    console.print(f"{main.relative_to(root)} → {student.title} (pdf)", markup=False)
                if with_epub and not assembly:
                    console.print(f"{main.relative_to(root)} → {title} (EPUB)", markup=False)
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
                    if main in translated and not _generate_translation(project_dir, translated[main], failures):
                        continue
                    prepare_series_file(project_dir, cfg, main)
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
                            pdf_name = result.pdf_name or main.with_suffix(".pdf").name
                            console.print(f"[green]✓ {pdf_name}[/green]")
                            produced = main.parent / pdf_name
                            if output_dir is not None and produced.is_file():
                                _copy_to_output(produced, output_dir, pdf_name, copied)
                        else:
                            failures.append(target_label)
                            console.print(f"[red]✗ {target_label} (exit={result.return_code})[/red]")
                            console.print(result.log_tail, markup=False)
                    succeeded += _publish_student(project_dir, cfg, main, output_dir, copied, failures, root)
                    if with_epub and not _is_pdf_assembly(epub.epub_source(project_dir, cfg, main)):
                        epub_ok += _export_one_epub(project, main, env, output_dir, copied, failures, root)
        except (CompileBusy, LatexCompileError, OSError) as exc:
            failures.append(label)
            console.print(f"[red]✗ {label} : {exc}[/red]")

    if dry_run:
        console.print(f"Simulation : {planned} compilation(s) prévue(s), {skipped} recueil(s) de documents exclus.")
        if with_epub:
            console.print(f"Simulation : {epub_planned} EPUB prévu(s), {assemblies} assemblage(s) de PDF sans EPUB.")
    else:
        console.print(f"Bilan : {succeeded}/{planned} PDF compilés, {skipped} recueil(s) de documents exclus.")
        if with_epub:
            console.print(
                f"EPUB : {epub_ok}/{epub_planned} EPUB exportés, {assemblies} assemblage(s) de PDF sans EPUB."
            )
        if output_dir is not None:
            console.print(f"Sortie : {len(copied)} fichier(s) copié(s) dans {output_dir}")
    if failures:
        console.print(f"[red]{len(failures)} échec(s) :[/red]")
        for failure in failures:
            console.print(f"  - {failure}", markup=False)
        raise typer.Exit(code=2)
