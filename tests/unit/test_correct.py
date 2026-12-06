"""Tests pour bookai correct (via API latex-correct)."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import MagicMock, patch

from typer.testing import CliRunner

from bookai.cli import app


def _make_stats(accepted: int = 0, rejected: int = 0, ignored: int = 0, auto_skipped: int = 0):
    from latex_correct import InteractiveStats

    return InteractiveStats(
        accepted=accepted,
        rejected=rejected,
        ignored=ignored,
        auto_skipped=auto_skipped,
    )


def test_correct_success_no_acceptances(tmp_path: Path) -> None:
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    runner = CliRunner()

    fake_session = MagicMock()
    fake_session.apply.return_value = 0

    with (
        patch("latex_correct.Project.from_path", return_value=MagicMock()),
        patch("latex_correct.CorrectionSession", return_value=fake_session),
        patch("latex_correct.run_interactive_fix_loop", return_value=_make_stats()),
        patch("latex_correct.git.require_clean"),
    ):
        result = runner.invoke(app, ["correct", str(f), "--allow-dirty"])
    assert result.exit_code == 0
    fake_session.apply.assert_not_called()
    fake_session.close.assert_called_once()


def test_correct_writes_when_accepted(tmp_path: Path) -> None:
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    runner = CliRunner()

    fake_session = MagicMock()
    fake_session.apply.return_value = 2

    with (
        patch("latex_correct.Project.from_path", return_value=MagicMock()),
        patch("latex_correct.CorrectionSession", return_value=fake_session),
        patch("latex_correct.run_interactive_fix_loop", return_value=_make_stats(accepted=2)),
        patch("latex_correct.git.require_clean"),
    ):
        result = runner.invoke(app, ["correct", str(f), "--allow-dirty"])
    assert result.exit_code == 0
    fake_session.apply.assert_called_once_with(backup=False)


def test_correct_dry_run_skips_apply(tmp_path: Path) -> None:
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    runner = CliRunner()

    fake_session = MagicMock()

    with (
        patch("latex_correct.Project.from_path", return_value=MagicMock()),
        patch("latex_correct.CorrectionSession", return_value=fake_session),
        patch("latex_correct.run_interactive_fix_loop", return_value=_make_stats(accepted=3)),
        patch("latex_correct.git.require_clean"),
    ):
        result = runner.invoke(app, ["correct", str(f), "--allow-dirty", "--dry-run"])
    assert result.exit_code == 0
    fake_session.apply.assert_not_called()


def test_correct_git_dirty_blocks(tmp_path: Path) -> None:
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    runner = CliRunner()

    from latex_correct.errors import GitDirtyError

    with (
        patch("latex_correct.require_clean", side_effect=GitDirtyError("dirty")),
    ):
        result = runner.invoke(app, ["correct", str(f)])
    assert result.exit_code == 4


def test_correct_target_does_not_exist(tmp_path: Path) -> None:
    runner = CliRunner()
    result = runner.invoke(app, ["correct", str(tmp_path / "nope.tex")])
    assert result.exit_code != 0


def test_correct_picky_propagated_to_session(tmp_path: Path) -> None:
    """--picky est propagé à CorrectionSession(picky=True)."""
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    runner = CliRunner()

    fake_session = MagicMock()
    fake_session.apply.return_value = 0
    session_factory = MagicMock(return_value=fake_session)

    with (
        patch("latex_correct.Project.from_path", return_value=MagicMock()),
        patch("latex_correct.CorrectionSession", session_factory),
        patch("latex_correct.run_interactive_fix_loop", return_value=_make_stats()),
        patch("latex_correct.git.require_clean"),
    ):
        result = runner.invoke(app, ["correct", str(f), "--allow-dirty", "--picky"])
    assert result.exit_code == 0
    # CorrectionSession a été appelée avec picky=True
    _, kwargs = session_factory.call_args
    assert kwargs.get("picky") is True


def test_correct_picky_default_false(tmp_path: Path) -> None:
    """Sans --picky, picky=False est passé à CorrectionSession."""
    f = tmp_path / "doc.tex"
    f.write_text("x", encoding="utf-8")
    runner = CliRunner()

    fake_session = MagicMock()
    fake_session.apply.return_value = 0
    session_factory = MagicMock(return_value=fake_session)

    with (
        patch("latex_correct.Project.from_path", return_value=MagicMock()),
        patch("latex_correct.CorrectionSession", session_factory),
        patch("latex_correct.run_interactive_fix_loop", return_value=_make_stats()),
        patch("latex_correct.git.require_clean"),
    ):
        result = runner.invoke(app, ["correct", str(f), "--allow-dirty"])
    assert result.exit_code == 0
    _, kwargs = session_factory.call_args
    assert kwargs.get("picky") is False
