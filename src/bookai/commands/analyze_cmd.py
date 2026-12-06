"""bookai analyze : commandes d'analyse heuristique."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console
from rich.table import Table

from bookai.analyze import (
    TerminologyReport,
    analyze_terminology,
    collect_text_from_project,
)

console = Console()

analyze_app = typer.Typer(
    help="Analyses heuristiques du projet.",
    no_args_is_help=True,
)


@analyze_app.command("terminology")
def terminology(
    tome: str | None = typer.Option(
        None,
        "--tome",
        help="Analyse uniquement un tome (sous-répertoire de sources/).",
    ),
    min_count: int = typer.Option(
        2,
        "--min-count",
        help="Seuil minimum d'occurrences pour signaler une variation de casse.",
    ),
    top: int = typer.Option(
        20,
        "--top",
        help="Nombre de termes les plus fréquents à afficher.",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Génère un rapport Markdown au chemin indiqué (sinon : table Rich).",
    ),
) -> None:
    """Analyse la cohérence terminologique du projet (heuristique, sans LLM)."""
    cwd = Path.cwd()
    root = cwd if tome is None else cwd / "sources" / tome
    if not root.is_dir():
        console.print(f"[red]Répertoire introuvable : {root}[/red]")
        raise typer.Exit(code=1)

    console.print(f"[dim]Scan : {root}[/dim]")
    text = collect_text_from_project(root)
    if not text.strip():
        console.print("[yellow]Aucun texte trouvé.[/yellow]")
        raise typer.Exit(code=0)

    report = analyze_terminology(text, min_count=min_count)

    if output is not None:
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_text(_render_markdown(report, top=top), encoding="utf-8")
        console.print(f"[green]Rapport écrit : {output}[/green]")
    else:
        _render_console(console, report, top=top)

    raise typer.Exit(code=0)


def _render_console(console: Console, report: TerminologyReport, top: int) -> None:
    console.print(
        f"[dim]Total mots significatifs : {report.total_words}, "
        f"termes uniques : {len(report.term_counts)}, "
        f"acronymes : {len(report.acronym_counts)}[/dim]"
    )

    if report.term_counts:
        table = Table(title=f"Top {top} termes", show_header=True)
        table.add_column("Terme", style="cyan")
        table.add_column("Occurrences", justify="right", style="yellow")
        for term, count in report.term_counts.most_common(top):
            table.add_row(term, str(count))
        console.print(table)

    if report.case_variants:
        table = Table(title="Variations de casse (incohérence probable)", show_header=True)
        table.add_column("Forme normalisée", style="cyan")
        table.add_column("Formes utilisées", style="yellow")
        for lower, forms in sorted(report.case_variants.items()):
            forms_str = ", ".join(f"{f} ({c})" for f, c in forms)
            table.add_row(lower, forms_str)
        console.print(table)
    else:
        console.print("[green]Aucune variation de casse détectée.[/green]")

    if report.undefined_acronyms:
        console.print(f"[yellow]Acronymes potentiellement non définis ({len(report.undefined_acronyms)}) :[/yellow]")
        console.print(", ".join(report.undefined_acronyms[:30]))
        if len(report.undefined_acronyms) > 30:
            console.print(f"[dim]... et {len(report.undefined_acronyms) - 30} autres.[/dim]")
    else:
        console.print("[green]Tous les acronymes semblent avoir une expansion.[/green]")


def _render_markdown(report: TerminologyReport, top: int) -> str:
    lines = ["# Rapport de cohérence terminologique", ""]
    lines.append(f"- Total mots significatifs : **{report.total_words}**")
    lines.append(f"- Termes uniques : **{len(report.term_counts)}**")
    lines.append(f"- Acronymes uniques : **{len(report.acronym_counts)}**")
    lines.append("")

    lines.append(f"## Top {top} termes")
    lines.append("")
    lines.append("| Terme | Occurrences |")
    lines.append("|---|---:|")
    for term, count in report.term_counts.most_common(top):
        lines.append(f"| `{term}` | {count} |")
    lines.append("")

    if report.case_variants:
        lines.append("## Variations de casse (incohérence probable)")
        lines.append("")
        lines.append("| Forme normalisée | Formes utilisées |")
        lines.append("|---|---|")
        for lower, forms in sorted(report.case_variants.items()):
            forms_str = ", ".join(f"`{f}` ({c})" for f, c in forms)
            lines.append(f"| `{lower}` | {forms_str} |")
        lines.append("")

    if report.undefined_acronyms:
        lines.append(f"## Acronymes potentiellement non définis ({len(report.undefined_acronyms)})")
        lines.append("")
        for a in report.undefined_acronyms:
            lines.append(f"- `{a}`")
        lines.append("")

    return "\n".join(lines)
