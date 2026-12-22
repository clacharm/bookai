"""Tests pour bookai open pdf."""

from __future__ import annotations

import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from typer.testing import CliRunner

from bookai.cli import app
from bookai.errors import ViewerError
from bookai.viewer import open_folder, open_pdf


def _run(args: list[str], cwd: Path) -> object:
    runner = CliRunner()
    with patch("bookai.commands.open_pdf_cmd.Path.cwd", return_value=cwd):
        return runner.invoke(app, args)


def test_open_pdf_success(project_root: Path) -> None:
    pdf = project_root / "sources" / "main.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    with patch("bookai.commands.open_pdf_cmd.do_open") as mock_open:
        result = _run(["open", "pdf"], project_root)
    assert result.exit_code == 0
    mock_open.assert_called_once()


def test_open_pdf_missing(project_root: Path) -> None:
    result = _run(["open", "pdf"], project_root)
    assert result.exit_code == 1
    assert "introuvable" in result.output


def test_open_pdf_no_book_toml(tmp_path: Path) -> None:
    result = _run(["open", "pdf"], tmp_path)
    assert result.exit_code == 1


def test_open_pdf_function_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ViewerError, match="introuvable"):
        open_pdf(tmp_path / "nope.pdf")


def test_open_pdf_function_macos(tmp_path: Path) -> None:
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF")
    with patch.object(sys, "platform", "darwin"), patch("bookai.viewer.subprocess.run") as mock_run:
        open_pdf(pdf)
    assert mock_run.call_args[0][0][:3] == ["open", "-a", "Preview"]


def test_open_pdf_function_linux(tmp_path: Path) -> None:
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF")
    with (
        patch.object(sys, "platform", "linux"),
        patch("bookai.viewer.shutil.which", return_value="/usr/bin/xdg-open"),
        patch("bookai.viewer.subprocess.run") as mock_run,
    ):
        open_pdf(pdf)
    assert mock_run.call_args[0][0][0] == "xdg-open"


def test_open_pdf_function_linux_no_xdg(tmp_path: Path) -> None:
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF")
    with (
        patch.object(sys, "platform", "linux"),
        patch("bookai.viewer.shutil.which", return_value=None),
        pytest.raises(ViewerError, match="xdg-open"),
    ):
        open_pdf(pdf)


def test_open_pdf_function_unsupported_platform(tmp_path: Path) -> None:
    pdf = tmp_path / "x.pdf"
    pdf.write_bytes(b"%PDF")
    with patch.object(sys, "platform", "win32"), pytest.raises(ViewerError, match="non supportée"):
        open_pdf(pdf)


def test_open_folder_macos(tmp_path: Path) -> None:
    with patch.object(sys, "platform", "darwin"), patch("bookai.viewer.subprocess.run") as mock_run:
        open_folder(tmp_path)
    assert mock_run.call_args[0][0] == ["open", "-a", "Finder", str(tmp_path)]


def test_open_folder_missing(tmp_path: Path) -> None:
    with pytest.raises(ViewerError, match="introuvable"):
        open_folder(tmp_path / "nope")
