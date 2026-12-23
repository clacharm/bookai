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


def test_biber_cache_is_set_to_a_private_persistent_dir(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from bookai.env import ensure_biber_cache

    monkeypatch.delenv("PAR_GLOBAL_TEMP", raising=False)
    target = ensure_biber_cache(tmp_path / "caches")
    assert target == tmp_path / "caches" / "bookai" / "biber"
    assert target.is_dir()
    assert os.environ["PAR_GLOBAL_TEMP"] == str(target)


def test_biber_cache_keeps_a_value_set_by_the_user(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from bookai.env import ensure_biber_cache

    monkeypatch.setenv("PAR_GLOBAL_TEMP", "/ailleurs")
    assert ensure_biber_cache(tmp_path / "caches") == Path("/ailleurs")
    assert os.environ["PAR_GLOBAL_TEMP"] == "/ailleurs"
    assert not (tmp_path / "caches").exists()


def test_tex_memory_env_raises_the_limit_and_keeps_existing_values() -> None:
    from bookai.env import TEX_EXTRA_MEM, tex_memory_env

    base = {"PATH": "/usr/bin", "extra_mem_bot": "7000000"}
    assert tex_memory_env(base) == {"PATH": "/usr/bin", "extra_mem_bot": "7000000", "extra_mem_top": TEX_EXTRA_MEM}
    assert "extra_mem_top" not in base
