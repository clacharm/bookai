# -*- mode: python ; coding: utf-8 -*-
"""Spec PyInstaller du backend `bookai-server` (un dossier : dist/bookai-server/).

Un dossier plutôt qu'un seul fichier : rien à décompresser à chaque lancement de
l'app (4 à 10 s de gagnées). L'app l'embarque dans ses ressources.

Embarque bookai, latex-correct (et ses prompts), uvicorn/FastAPI et la GUI
compilée (src/bookai/web/static, produite par scripts/build-gui.sh).
Restent externes : LaTeX (latexmk, pdflatex…), hunspell, Java pour
LanguageTool (téléchargé au premier usage dans ~/.cache), git, Ollama.

Usage : uv run pyinstaller desktop/sidecar/bookai-server.spec
"""

import shutil
import struct
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata


def clear_execstack(src: str, dst: Path) -> Path:
    """Copie `src` dans `dst` en retirant le bit X du segment PT_GNU_STACK.

    Le libpython des Python « standalone » (uv) demande une pile exécutable ;
    la glibc ≥ 2.41 (Fedora 42+) refuse alors de le charger depuis le dossier
    temporaire de PyInstaller : « cannot enable executable stack as shared
    object requires ». Équivalent de `execstack -c` sans outil externe.
    """
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    data = bytearray(dst.read_bytes())
    assert data[:4] == b"\x7fELF" and data[4] == 2, "ELF64 attendu"
    e_phoff = struct.unpack_from("<Q", data, 0x20)[0]
    e_phentsize, e_phnum = struct.unpack_from("<HH", data, 0x36)
    PT_GNU_STACK, PF_X = 0x6474E551, 0x1
    for i in range(e_phnum):
        off = e_phoff + i * e_phentsize
        p_type, p_flags = struct.unpack_from("<II", data, off)
        if p_type == PT_GNU_STACK and p_flags & PF_X:
            struct.pack_into("<I", data, off + 4, p_flags & ~PF_X)
            dst.write_bytes(data)
            print(f"execstack retiré : {dst.name}")
            break
    return dst

repo = Path(SPECPATH).resolve().parents[1]
static = repo / "src" / "bookai" / "web" / "static"
if not (static / "index.html").is_file():
    raise SystemExit("GUI non compilée : lancer scripts/build-gui.sh d'abord")

datas, binaries, hiddenimports = [], [], []
for pkg in ("bookai", "latex_correct", "language_tool_python"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h
# Métadonnées des paquets : `bookai.__version__` (importlib.metadata) et /api/health.
for pkg in ("bookai", "latex-correct", "language_tool_python"):
    try:
        datas += copy_metadata(pkg)
    except Exception as exc:  # noqa: BLE001
        print(f"métadonnées absentes pour {pkg} : {exc}")
hiddenimports += collect_submodules("uvicorn") + collect_submodules("websockets") + collect_submodules("anyio")
hiddenimports += ["multiprocessing", "tomllib", "typer", "rich", "pydantic", "tomli_w", "tomlkit"]
# macOS : provider NSSpellChecker (extra `macos`, pyobjc) si installé dans le venv.
if sys.platform == "darwin":
    try:
        import AppKit  # noqa: F401

        hiddenimports += ["objc", "Foundation", "AppKit", "latex_correct.providers.macos"]
    except ImportError:
        print("pyobjc absent : sidecar sans provider macOS (uv sync --extra macos)")

a = Analysis(
    [str(repo / "desktop" / "sidecar" / "entry.py")],
    pathex=[str(repo / "src")],
    binaries=binaries,
    datas=datas,
    hiddenimports=sorted(set(hiddenimports)),
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "PyQt5", "PySide6", "matplotlib", "IPython", "pytest"],
    noarchive=False,
)
# libpython : copie patchée (pile non exécutable), voir clear_execstack(). Linux seulement
# (sous macOS libpython est un Mach-O et la glibc n'est pas concernée).
patched = []
for name, path, kind in a.binaries:
    if sys.platform.startswith("linux") and name.startswith("libpython") and kind == "BINARY":
        path = str(clear_execstack(path, Path(workpath) / "patched" / name))
    patched.append((name, path, kind))
a.binaries = patched

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="bookai-server",
    debug=False,
    strip=False,
    upx=False,
    console=True,
    disable_windowed_traceback=False,
)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="bookai-server")
