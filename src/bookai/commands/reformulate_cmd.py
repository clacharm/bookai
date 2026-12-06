"""bookai reformulate : délègue à `latex-correct reformulate` via subprocess."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import typer
from rich.console import Console

from bookai.errors import LatexCorrectIntegrationError

console = Console()


def reformulate(
    target: Path = typer.Argument(..., exists=True, help="Fichier .tex"),
    paragraph: int = typer.Option(..., "--paragraph", "-p"),
    model: str = typer.Option("qwen2.5:7b", "--model"),
) -> None:
    """Reformule UN paragraphe (délègue à latex-correct reformulate)."""
    binary = shutil.which("latex-correct")
    if binary is None:
        msg = "latex-correct CLI non disponible. Installer : `uv tool install latex-correct`."
        console.print(f"[red]{msg}[/red]")
        raise typer.Exit(code=2) from LatexCorrectIntegrationError(msg)
    cmd = [
        binary,
        "reformulate",
        str(target),
        "--paragraph",
        str(paragraph),
        "--model",
        model,
        "--interactive",
    ]
    result = subprocess.run(cmd, check=False)  # noqa: S603
    raise typer.Exit(code=result.returncode)
