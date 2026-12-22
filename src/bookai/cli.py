"""Point d'entrée Typer pour bookai."""

from __future__ import annotations

import logging
from typing import Annotated

import typer

from bookai.commands.analyze_cmd import analyze_app
from bookai.commands.compile_all_cmd import compile_all_cmd
from bookai.commands.compile_cmd import compile_cmd
from bookai.commands.consignes_cmd import consignes_cmd
from bookai.commands.correct_cmd import correct
from bookai.commands.export_cmd import export_app
from bookai.commands.git_cmds import check_clean, snapshot
from bookai.commands.import_epub_cmd import import_epub_cmd
from bookai.commands.init_cmd import init
from bookai.commands.open_pdf_cmd import open_app
from bookai.commands.progress_cmd import avancement_app
from bookai.commands.reformulate_cmd import reformulate
from bookai.commands.series_cmd import series_app
from bookai.commands.serve_cmd import serve
from bookai.commands.socle_cmd import socle_app
from bookai.commands.status_cmd import status
from bookai.commands.sync_config_cmd import sync_config
from bookai.commands.translate_cmd import translate_app
from bookai.env import ensure_biber_cache

app = typer.Typer(
    name="bookai",
    help="Plateforme locale d'écriture de livres techniques (orchestrateur LaTeX + IA).",
    no_args_is_help=True,
)


@app.callback()
def main(
    verbose: Annotated[bool, typer.Option("--verbose", "-v")] = False,
    debug: Annotated[bool, typer.Option("--debug")] = False,
) -> None:
    """bookai : plateforme locale d'écriture de livres techniques."""
    level = logging.WARNING
    if verbose:
        level = logging.INFO
    if debug:
        level = logging.DEBUG
    logging.basicConfig(level=level, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    # Avant toute compilation, serveur compris : biber plante sur le cache partagé de $TMPDIR.
    ensure_biber_cache()


app.command()(init)
app.command()(status)
app.command("compile")(compile_cmd)
app.command("compile-all")(compile_all_cmd)
app.command()(correct)
app.command("check-clean")(check_clean)
app.command()(snapshot)
app.command("sync-config")(sync_config)
app.command()(reformulate)
app.command()(serve)
app.command("import-epub")(import_epub_cmd)
app.command("consignes")(consignes_cmd)
app.add_typer(avancement_app, name="avancement")
app.add_typer(open_app, name="open")
app.add_typer(analyze_app, name="analyze")
app.add_typer(export_app, name="export")
app.add_typer(socle_app, name="socle")
app.add_typer(series_app, name="series")
app.add_typer(translate_app, name="translate")


if __name__ == "__main__":
    app()
