"""Les tomes sont publiés sous leur titre propre, en API, CLI et streaming."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from bookai.cli import app
from bookai.compile_runner import CompileResult
from bookai.config import load_book_toml
from bookai.library import describe_all
from bookai.titles import compilation_title, volume_series
from bookai.web.server import create_app
from bookai.web.settings import WebSettings

pytestmark = pytest.mark.unit


@pytest.fixture
def collection(tmp_path: Path) -> Path:
    root = tmp_path / "transnum"
    root.mkdir()
    (root / "book.toml").write_text(
        '[project]\nname = "Transmission numérique"\n'
        '[structure]\nmode = "multi-volume"\nvolumes = ["tome-1", "tome-2"]\n'
        '[latex]\nmain = "tome-1/livre.tex"\n'
        '[library]\ntitle = "Titre global"\n',
        encoding="utf-8",
    )
    for number in (1, 2):
        volume = root / f"tome-{number}"
        volume.mkdir()
        (volume / "livre.tex").write_text(f"\\title{{Transmission numérique -- Tome {number}}}", encoding="utf-8")
        (volume / "livre.pdf").write_bytes(b"%PDF original")
    return root


def test_compilation_uses_volume_title_without_mutating_config(collection: Path) -> None:
    cfg = load_book_toml(collection / "book.toml")
    assert compilation_title(collection, cfg, collection / "tome-2/livre.tex") == "Transmission numérique – Tome 2"
    assert cfg.latex.main == "tome-1/livre.tex"
    assert cfg.library.title == "Titre global"


def test_volume_number_from_subtitle_added_to_shared_title(collection: Path) -> None:
    """Deux tomes au même titre de couverture (« Langage algorithmique ») : le numéro vient du sous-titre."""
    for number in (1, 2):
        (collection / f"tome-{number}" / "livre.tex").write_text(
            f"\\LivreMakeTitle\n  {{Langage algorithmique}}\n  {{Tome {number} --- Fondements : preuve}}{{a}}{{b}}",
            encoding="utf-8",
        )
    cfg = load_book_toml(collection / "book.toml")
    cfg.project.name = "Langage algorithmique"  # série = titre : pas répétée
    assert compilation_title(collection, cfg, collection / "tome-1/livre.tex") == "Langage algorithmique – Tome 1"
    assert compilation_title(collection, cfg, collection / "tome-2/livre.tex") == "Langage algorithmique – Tome 2"


def test_every_volume_title_gets_its_number(collection: Path) -> None:
    """Titres distincts aussi : « La machine mise à nu – Tome 2 »."""
    for number, title in ((1, "Des origines"), (2, "La machine mise à nu")):
        (collection / f"tome-{number}" / "livre.tex").write_text(
            f"\\LivreMakeTitle{{{title}}}{{Tome {number} --- sous-titre}}{{a}}{{b}}", encoding="utf-8"
        )
    cfg = load_book_toml(collection / "book.toml")
    assert (
        compilation_title(collection, cfg, collection / "tome-2/livre.tex")
        == "La machine mise à nu – Transmission numérique – Tome 2"
    )


def test_volume_number_from_folder_name(collection: Path) -> None:
    (collection / "tome-2" / "livre.tex").write_text(
        "\\LivreMakeTitle{Radio numérique}{Des bits sur les ondes}{a}{b}", encoding="utf-8"
    )
    cfg = load_book_toml(collection / "book.toml")
    assert (
        compilation_title(collection, cfg, collection / "tome-2/livre.tex")
        == "Radio numérique – Transmission numérique – Tome 2"
    )


def test_series_from_library_collection_and_identifier_names(collection: Path) -> None:
    toml = (collection / "book.toml").read_text(encoding="utf-8")
    (collection / "book.toml").write_text(
        toml.replace('name = "Transmission numérique"', 'name = "radio"'), encoding="utf-8"
    )
    (collection / "tome-2" / "livre.tex").write_text("\\LivreMakeTitle{Radio numérique}{x}{a}{b}", encoding="utf-8")
    cfg = load_book_toml(collection / "book.toml")
    assert compilation_title(collection, cfg, collection / "tome-2/livre.tex") == "Radio numérique – Tome 2"
    cfg.library.collection = "Radio et transmission"
    assert (
        compilation_title(collection, cfg, collection / "tome-2/livre.tex")
        == "Radio numérique – Radio et transmission – Tome 2"
    )


def test_title_with_number_unchanged(collection: Path) -> None:
    (collection / "tome-1" / "livre.tex").write_text(
        "\\LivreMakeTitle{Livre 1 : Le temps des machines}{Avant l'ADSL}{a}{b}", encoding="utf-8"
    )
    cfg = load_book_toml(collection / "book.toml")
    assert compilation_title(collection, cfg, collection / "tome-1/livre.tex") == "Livre 1 : Le temps des machines"


@pytest.mark.parametrize("variant", ["standard", "ereader"])
@pytest.mark.parametrize("tome", [None, "tome-2"])
def test_api_publishes_titled_volume(collection: Path, variant: str, tome: str | None) -> None:
    from bookai.compile_runner import run_latexmk_variant

    chosen = tome or "tome-1"
    number = 2 if tome else 1
    (collection / chosen / "__ereader_livre.pdf").write_bytes(b"%PDF liseuse")
    ok = CompileResult(True, 0.1, 0, "")
    client = TestClient(create_app(WebSettings(books_root=collection.parent)))
    with (
        patch("bookai.web.routes.compile.latexmk_available", return_value=True),
        patch("bookai.compile_runner.run_latexmk", return_value=ok),
        patch("bookai.web.routes.compile.run_latexmk_variant", wraps=run_latexmk_variant),
    ):
        response = client.post("/api/projects/transnum/compile", json={"tome": tome, "variant": variant})
    assert response.status_code == 200, response.text
    suffix = " (liseuse)" if variant == "ereader" else ""
    expected = f"{chosen}/Transmission numérique – Tome {number}{suffix}.pdf"
    assert response.json()["pdf_path"] == expected
    assert (collection / expected).read_bytes() == (b"%PDF liseuse" if suffix else b"%PDF original")
    card = next(book for book in describe_all(collection) if book.volume_dir == chosen)
    assert getattr(card.deliverables, "liseuse" if suffix else "pdf") == expected


def test_cli_uses_actual_collection_layout_and_tome_title(collection: Path) -> None:
    ok = CompileResult(True, 0.1, 0, "")
    with (
        patch("bookai.commands.compile_cmd.Path.cwd", return_value=collection),
        patch("bookai.commands.compile_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_cmd.run_latexmk_variant", return_value=ok) as compile_pdf,
    ):
        result = CliRunner().invoke(app, ["compile", "tome-2"])
    assert result.exit_code == 0, result.output
    assert compile_pdf.call_args.args[0] == collection / "tome-2/livre.tex"
    assert compile_pdf.call_args.kwargs["output_stem"] == "Transmission numérique – Tome 2"


def test_stream_publishes_titled_volume(collection: Path) -> None:
    from bookai.web.routes.compile_ws import compile_stream_ws

    proc = AsyncMock()
    proc.stdout.readline.side_effect = [b"ok\n", b""]
    proc.wait.return_value = 0
    websocket = AsyncMock()
    with patch("bookai.web.routes.compile_ws.asyncio.create_subprocess_exec", return_value=proc):
        asyncio.run(compile_stream_ws(websocket, "transnum", "tome-2", WebSettings(books_root=collection.parent)))
    assert (collection / "tome-2/Transmission numérique – Tome 2.pdf").read_bytes() == b"%PDF original"
    assert websocket.send_json.call_args.args[0]["success"] is True


def test_documents_keep_original_names_except_tomes(collection: Path) -> None:
    """Les documents d'un recueil gardent leur nom ; le document principal d'un tome a son titre publié."""
    from bookai.config import DocumentsConfig

    (collection / "tome-2" / "kit.tex").write_text("\\documentclass{article}", encoding="utf-8")
    cfg = load_book_toml(collection / "book.toml")
    cfg.documents = DocumentsConfig()
    assert compilation_title(collection, cfg, collection / "tome-2/kit.tex") is None
    assert compilation_title(collection, cfg, collection / "tome-2/livre.tex") == "Transmission numérique – Tome 2"
    cfg.structure.mode = "mono-volume"
    assert compilation_title(collection, cfg, collection / "tome-2/livre.tex") is None


def test_volume_series_for_epub_metadata(collection: Path) -> None:
    (collection / "tome-2" / "livre.tex").write_text(
        "\\LivreMakeTitle{Radio numérique}{Tome 2 --- x}{a}{b}", encoding="utf-8"
    )
    cfg = load_book_toml(collection / "book.toml")
    assert volume_series(collection, cfg, collection / "tome-2/livre.tex") == ("Transmission numérique", "2")
    cfg.structure.mode = "mono-volume"
    assert volume_series(collection, cfg, collection / "tome-2/livre.tex") is None
