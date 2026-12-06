"""Fixtures globales."""

from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture
def project_root(tmp_path: Path) -> Path:
    """Crée un projet bookai factice (book.toml minimal + structure)."""
    book_toml = tmp_path / "book.toml"
    book_toml.write_text(
        """[project]
name = "testbook"
type = "single-book"
language = "fr"

[latex]
main = "sources/main.tex"
""",
        encoding="utf-8",
    )
    (tmp_path / "sources").mkdir()
    (tmp_path / "sources" / "main.tex").write_text(
        r"\documentclass{article}\begin{document}Hello.\end{document}",
        encoding="utf-8",
    )
    return tmp_path


@pytest.fixture(autouse=True)
def no_real_gh_or_glab(monkeypatch: pytest.MonkeyPatch) -> None:
    """Garde-fou : aucun test ne parle au vrai GitHub/GitLab.

    Toute invocation de `gh`/`glab` passe par `gitops._run_cli` ; ici elle échoue proprement (code 1), comme
    un outil non connecté. Un test qui veut simuler des réponses remplace lui-même `_run_cli`.
    (Le 2026-10-22, `test_e2e_init_status` sans `--no-remote` avait créé un vrai dépôt sur GitHub.)
    """
    import subprocess

    def blocked(cmd: list[str], **_: object) -> subprocess.CompletedProcess[str]:
        return subprocess.CompletedProcess(cmd, 1, "", "gh/glab bloqués dans les tests (tests/conftest.py)")

    monkeypatch.setattr("bookai.gitops._run_cli", blocked)
