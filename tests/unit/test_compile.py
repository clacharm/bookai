"""Tests pour bookai compile."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from typer.testing import CliRunner

from bookai.cli import app
from bookai.compile_runner import CompileResult


def _run(args: list[str], cwd: Path) -> object:
    runner = CliRunner()
    with patch("bookai.commands.compile_cmd.Path.cwd", return_value=cwd):
        return runner.invoke(app, args)


def test_compile_success(project_root: Path) -> None:
    fake_result = CompileResult(success=True, duration_seconds=1.2, return_code=0, log_tail="")
    with (
        patch("bookai.commands.compile_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_cmd.run_latexmk_variant", return_value=fake_result),
    ):
        result = _run(["compile"], project_root)
    assert result.exit_code == 0
    assert "OK" in result.output


def test_compile_failure(project_root: Path) -> None:
    fake_result = CompileResult(success=False, duration_seconds=0.5, return_code=2, log_tail="error xyz")
    with (
        patch("bookai.commands.compile_cmd.latexmk_available", return_value=True),
        patch("bookai.commands.compile_cmd.run_latexmk_variant", return_value=fake_result),
    ):
        result = _run(["compile"], project_root)
    assert result.exit_code == 2
    assert "échouée" in result.output
    assert "error xyz" in result.output


def test_compile_no_book_toml(tmp_path: Path) -> None:
    result = _run(["compile"], tmp_path)
    assert result.exit_code == 1
    assert "introuvable" in result.output


def test_compile_main_tex_missing(project_root: Path) -> None:
    (project_root / "sources" / "main.tex").unlink()
    with patch("bookai.commands.compile_cmd.latexmk_available", return_value=True):
        result = _run(["compile"], project_root)
    assert result.exit_code == 1
    assert "introuvable" in result.output


def test_compile_latexmk_unavailable(project_root: Path) -> None:
    with patch("bookai.commands.compile_cmd.latexmk_available", return_value=False):
        result = _run(["compile"], project_root)
    assert result.exit_code == 1
    assert "latexmk" in result.output


def _fake_latexmk(tmp_path: Path) -> str:
    script = tmp_path / "fake-latexmk.sh"
    script.write_text('echo "mem=$extra_mem_bot/$extra_mem_top"\n', encoding="utf-8")
    return f"sh {script}"


def test_run_latexmk_gives_tex_more_memory(tmp_path: Path) -> None:
    from bookai.compile_runner import run_latexmk
    from bookai.env import TEX_EXTRA_MEM

    command = _fake_latexmk(tmp_path)
    with patch("bookai.compile_runner.latexmk_available", return_value=True):
        for env in (None, {"PATH": "/usr/bin:/bin"}):
            result = run_latexmk(tmp_path / "livre.tex", command, env=env)
            assert f"mem={TEX_EXTRA_MEM}/{TEX_EXTRA_MEM}" in result.log_tail


def test_compile_stream_gives_tex_more_memory(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from bookai.env import TEX_EXTRA_MEM
    from bookai.web.server import create_app
    from bookai.web.settings import WebSettings

    book = tmp_path / "livre-a"
    book.mkdir()
    (book / "livre.tex").write_text("x", encoding="utf-8")
    (book / "book.toml").write_text(
        f'[project]\nname = "A"\n[latex]\nmain = "livre.tex"\ncommand = "{_fake_latexmk(tmp_path)}"\n', encoding="utf-8"
    )
    client = TestClient(create_app(WebSettings(books_root=tmp_path)))
    lines: list[str] = []
    with client.websocket_connect("/api/projects/livre-a/compile/stream") as ws:
        while (message := ws.receive_json())["type"] in ("started", "line"):
            lines.append(message.get("text", ""))
    assert f"mem={TEX_EXTRA_MEM}/{TEX_EXTRA_MEM}" in lines
