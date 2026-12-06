"""bookai translate : traduire un projet en une copie traduite (estimation d'abord, envoi sur --yes)."""

from __future__ import annotations

from pathlib import Path

import typer
from rich.console import Console

from bookai import ai_settings
from bookai.errors import LatexCompileError
from bookai.translation import build as build_mod
from bookai.translation import engine
from bookai.translation.catalog import PROVIDERS, default_fallbacks, profile_for_model
from bookai.translation.units import units_of
from bookai.translation.workspace import TranslationError, Workspace

console = Console()
translate_app = typer.Typer(
    help="Traduire le livre (glossaire, style, estimation, copie traduite).", no_args_is_help=True
)

PROJECT = typer.Option(Path("."), "--project", "-p", help="Dossier du projet (défaut : dossier courant).")
LANG = typer.Option("fr", "--to", help="Langue cible (fr, en, de…).")
MODEL = typer.Option(None, "--model", help="Autre modèle que celui du profil (même clé), ex. claude-fable-5-2.")
FILES = typer.Option(
    None, "--files", "-f", help="Fichiers .tex à traduire (relatifs au projet) ; défaut : tout le livre."
)


def _workspace(project: Path, lang: str) -> Workspace:
    try:
        return Workspace(project.expanduser().resolve(), lang)
    except TranslationError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc


def _chosen(profile_id: str, model: str | None) -> tuple[ai_settings.AIProfile, str]:
    profile, key = _profile(profile_id)
    try:
        return profile_for_model(profile, model), key
    except TranslationError as exc:
        console.print(str(exc), style="red", markup=False)
        raise typer.Exit(code=1) from exc


def _profile(profile_id: str) -> tuple[ai_settings.AIProfile, str]:
    profiles = {p.id: p for p in ai_settings.load().profiles}
    profile = profiles.get(profile_id)
    if profile is None:
        console.print(f"[red]Profil IA inconnu : {profile_id} (disponibles : {', '.join(profiles)})[/red]")
        raise typer.Exit(code=1)
    if not profile.model:
        console.print(f"[red]Le profil {profile_id} n'a pas de modèle : Réglages → IA[/red]")
        raise typer.Exit(code=1)
    key = ai_settings.key_for(profile)
    if profile.provider in {"anthropic", "openai"} and not key:
        link = PROVIDERS.get(profile.provider, {}).get("keys", "")
        console.print(f"Aucune clé pour {profile.label} : {link}", style="red", markup=False)
        raise typer.Exit(code=1)
    return profile, key


@translate_app.command("status")
def status_cmd(project: Path = PROJECT, lang: str = LANG) -> None:
    """Avancement par fichier."""
    ws = _workspace(project, lang)
    total_done = total = 0
    for rel in ws.tex_files():
        units = units_of((ws.project / rel).read_text(encoding="utf-8"))
        done = ws.load_units(rel)
        n_done = sum(1 for u in units if u.key in done)
        total, total_done = total + len(units), total_done + n_done
        if units:
            console.print(f"{n_done:4d}/{len(units):<4d} {rel}")
    console.print(
        f"[bold]{total_done}/{total}[/bold] paragraphes traduits ; dépensé : {ws.journal()['spent_usd']:.4f} $"
    )


@translate_app.command("estimate")
def estimate_cmd(
    project: Path = PROJECT,
    lang: str = LANG,
    profile_id: str = typer.Option(..., "--profile", help="Profil IA (Réglages → IA)."),
    model: str = MODEL,
    files: list[str] = FILES,
) -> None:
    """Ce que coûterait la traduction des paragraphes restants."""
    ws = _workspace(project, lang)
    profile, _key = _chosen(profile_id, model)
    try:
        est = engine.estimate(ws, profile, files or None)
    except TranslationError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    cost = "gratuit (local)" if est.local else f"~{est.usd:.4f} $"
    console.print(
        f"{est.units} paragraphes ({est.words} mots) en {est.batches} lots ; "
        f"{est.input_tokens} tokens en entrée, ~{est.output_tokens} en sortie ; {cost}"
    )


@translate_app.command("run")
def run_cmd(
    project: Path = PROJECT,
    lang: str = LANG,
    profile_id: str = typer.Option(..., "--profile", help="Profil IA (Réglages → IA)."),
    model: str = MODEL,
    fallback: list[str] = typer.Option(None, "--fallback", help="Profil(s) essayé(s) si le modèle refuse un lot."),
    files: list[str] = FILES,
    max_usd: float = typer.Option(1.0, "--max-usd", help="Plafond de dépense de cette exécution, en dollars."),
    yes: bool = typer.Option(False, "--yes", help="Envoyer vraiment (sans : estimation seule)."),
) -> None:
    """Traduit les paragraphes restants ; sauvegarde après chaque lot (reprise possible)."""
    ws = _workspace(project, lang)
    chosen, key = _chosen(profile_id, model)
    # repli : modèles Claude du catalogue avec la même clé, puis les profils demandés
    chain = [(chosen, key), *(_chosen(profile_id, m) for m in default_fallbacks(chosen.model))]
    chain += [_profile(f) for f in fallback or []]
    try:
        est = engine.estimate(ws, chain[0][0], files or None)
        console.print(f"Estimation : {est.units} paragraphes, {est.batches} lots, ~{est.usd:.4f} $")
        if not yes:
            console.print("[yellow]Rien n'est envoyé sans --yes.[/yellow]")
            return
        result = engine.run(
            ws, chain, files=files or None, max_usd=max_usd, log=lambda m: console.print(f"[dim]{m}[/dim]")
        )
    except TranslationError as exc:
        console.print(f"[red]{exc}[/red]")
        raise typer.Exit(code=1) from exc
    console.print(
        f"[green]{result.translated} traduits[/green], {result.invalid} à revoir (LaTeX rejeté), "
        f"{result.missing} sans réponse ; {result.usd:.4f} $"
        + (f" — arrêt : {result.stopped}" if result.stopped else "")
    )
    if result.tally:
        console.print("Par modèle : " + ", ".join(f"{m} : {n}" for m, n in result.tally.items()), markup=False)
    for event in result.events:
        if event["refused_by"]:
            console.print(event["text"], style="yellow", markup=False)
    for problem in result.problems[:10]:
        console.print(f"⚠ {problem}", style="yellow", markup=False)


@translate_app.command("build")
def build_cmd(
    project: Path = PROJECT,
    lang: str = LANG,
    compile_pdf: bool = typer.Option(True, "--compile/--no-compile", help="Compiler livre-<langue>.pdf ensuite."),
    marque: str = typer.Option(
        None, "--marque", help="Paragraphes non traduits : couleur, marge ou aucun (défaut : réglage du book.toml)."
    ),
) -> None:
    """Régénère la traduction dans le projet (traduction/<langue>/, livre-<langue>.tex) et compile son PDF."""
    ws = _workspace(project, lang)
    try:
        result = build_mod.build(ws, compile_pdf=compile_pdf, untranslated=marque)
    except (TranslationError, LatexCompileError) as exc:
        console.print(str(exc), style="red", markup=False)
        raise typer.Exit(code=1) from exc
    console.print(
        f"[green]{result.main}[/green] : {result.translated} paragraphes traduits, {result.missing} encore "
        f"dans la langue d'origine ({result.files} fichiers)"
    )
    for warning in result.warnings:
        console.print(f"⚠ {warning}", style="yellow", markup=False)
    if result.compiled is None:
        return
    if not result.compiled:
        console.print(result.log_tail, markup=False)
        console.print(f"Compilation de {result.main} échouée", style="red")
        raise typer.Exit(code=2)
    console.print(f"[green]Compilation OK[/green] ({result.duration_seconds:.0f} s) : {result.pdf}")
