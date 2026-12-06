"""Une seule version : celle de pyproject.toml, recopiée dans les fichiers de l'interface et de l'application."""

from __future__ import annotations

import json
import subprocess
import sys
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
COPIES = [
    "frontend/package.json",
    "desktop/package.json",
    "desktop/src-tauri/tauri.conf.json",
    "desktop/src-tauri/Cargo.toml",
]


def _version(path: Path) -> str:
    if path.suffix == ".json":
        return str(json.loads(path.read_text(encoding="utf-8"))["version"])
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return str((data.get("project") or data.get("package"))["version"])


def test_every_copy_carries_the_pyproject_version() -> None:
    source = _version(REPO / "pyproject.toml")
    assert {rel: _version(REPO / rel) for rel in COPIES} == dict.fromkeys(COPIES, source), (
        "versions différentes : lancer `uv run python scripts/sync_version.py`"
    )


def test_sync_rewrites_only_the_version_lines(tmp_path: Path) -> None:
    for rel in ["pyproject.toml", *COPIES]:
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    (tmp_path / "pyproject.toml").write_text('[project]\nname = "x"\nversion = "9.8.7"\n', encoding="utf-8")
    for rel in COPIES:
        if rel.endswith(".json"):
            (tmp_path / rel).write_text('{\n  "name": "x",\n  "version": "1.0.0",\n  "dep": {"version": "5"}\n}\n')
        else:
            cargo = '[package]\nname = "x"\nversion = "1.0.0"\n\n[dependencies]\nserde = { version = "1" }\n'
            (tmp_path / rel).write_text(cargo)
    done = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "sync_version.py"), "--root", str(tmp_path)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    for rel in COPIES:
        assert _version(tmp_path / rel) == "9.8.7"
    assert '"dep": {"version": "5"}' in (tmp_path / "frontend/package.json").read_text()
    assert 'serde = { version = "1" }' in (tmp_path / "desktop/src-tauri/Cargo.toml").read_text()
