"""PATH complété au démarrage du serveur (gh dans ~/.local/bin, Homebrew, TeX Live)."""

from __future__ import annotations

import os
from pathlib import Path

from bookai.env import extend_path


def test_extend_path_adds_existing_dirs_once_after_the_user_path(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    here, missing = tmp_path / "bin", tmp_path / "absent"
    here.mkdir()
    monkeypatch.setenv("PATH", "/usr/bin")
    result = extend_path((str(here), str(missing), "/usr/bin"))
    assert result.split(os.pathsep) == ["/usr/bin", str(here)]
    assert extend_path((str(here),)).split(os.pathsep) == ["/usr/bin", str(here)]  # idempotent


def test_extend_path_makes_a_user_local_tool_visible(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import shutil

    local = tmp_path / ".local" / "bin"
    local.mkdir(parents=True)
    tool = local / "gh"
    tool.write_text("#!/bin/sh\n")
    tool.chmod(0o755)
    monkeypatch.setenv("PATH", "/usr/bin")
    assert shutil.which("gh") in (None, "/usr/bin/gh")
    extend_path((str(local),))
    assert shutil.which("gh") in (str(tool), "/usr/bin/gh")
