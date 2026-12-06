"""Aperçu compilé d'une figure TikZ / circuitikz (I8d, v0.16).

Le code de l'environnement ``tikzpicture`` (ou ``circuitikz``) est compilé
seul, avec le **préambule du livre** (mêmes packages, mêmes couleurs, mêmes
bibliothèques TikZ) et le package ``preview`` en mode ``tightpage`` : le PDF
produit a exactement la taille de la figure. Il est converti en SVG
(``pdftocairo``), ou en PNG à défaut, et mis en cache dans
``build/preview/`` sous le dossier du main (clé : moteur + préambule + code).

Le moteur est déduit de la commande latexmk du ``book.toml`` (``-lualatex``,
``-xelatex``, sinon pdflatex) et lancé directement (une passe suffit pour une
figure), avec ``-output-directory`` pour ne rien écrire à la racine du livre.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import re
import shutil
import subprocess
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from bookai.chapter_compile import extract_preamble
from bookai.config import BookaiConfig
from bookai.errors import LatexCompileError

logger = logging.getLogger(__name__)

PREVIEW_DIRNAME = Path("build") / "preview"
MAX_CODE_CHARS = 60_000
_INCLUDEONLY_RE = re.compile(r"^[ \t]*\\includeonly\s*\{[^}]*\}[^\n]*$", re.MULTILINE)
_TIKZ_ENV_RE = re.compile(r"\\begin\{(tikzpicture|circuitikz)\}")
_lock = threading.Lock()


@dataclass(frozen=True)
class TikzPreview:
    success: bool
    svg: str | None
    png_base64: str | None
    cached: bool
    duration_ms: int
    log_tail: str
    key: str
    engine: str


def engine_for(command: str) -> str:
    """Moteur TeX d'après la commande latexmk du livre."""
    if "-lualatex" in command or "-pdflua" in command:
        return "lualatex"
    if "-xelatex" in command or "-pdfxe" in command:
        return "xelatex"
    return "pdflatex"


def main_for(project_dir: Path, cfg: BookaiConfig, file_rel: str) -> Path:
    """Main dont le préambule s'applique à ``file_rel`` (tome en multi-volume)."""
    main = project_dir / cfg.latex.main
    if cfg.structure.mode == "multi-volume":
        parts = Path(file_rel).parts
        if parts:
            candidate = project_dir / parts[0] / Path(cfg.latex.main).name
            if candidate.is_file():
                return candidate
    return main


def build_wrapper(preamble: str, code: str) -> str:
    """Document complet : préambule du livre + preview tightpage + la figure."""
    pre = _INCLUDEONLY_RE.sub("", preamble)
    return (
        pre
        + "\n% --- bookai : aperçu TikZ (auto-généré) ---\n"
        + "\\usepackage[active,tightpage]{preview}\n"
        + "\\PreviewEnvironment{tikzpicture}\n"
        + "\\PreviewEnvironment{circuitikz}\n"
        + "\\setlength\\PreviewBorder{4pt}\n"
        + "\\begin{document}\n"
        + "\\pagestyle{empty}\n"
        + code.strip()
        + "\n\\end{document}\n"
    )


def _log_tail(log_path: Path, fallback: str) -> str:
    """Lignes d'erreur du .log (``! …`` et leur contexte), sinon la fin de la sortie."""
    try:
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return fallback[-2000:]
    out: list[str] = []
    for i, line in enumerate(lines):
        if line.startswith("! "):
            out.extend(lines[i : i + 4])
            out.append("")
    if not out:
        out = lines[-25:]
    return "\n".join(out)[-3000:]


def _to_svg(pdf: Path, svg: Path) -> bool:
    if not shutil.which("pdftocairo"):
        return False
    r = subprocess.run(["pdftocairo", "-svg", str(pdf), str(svg)], capture_output=True, text=True, timeout=60)  # noqa: S603
    return r.returncode == 0 and svg.is_file()


def _to_png(pdf: Path, png_base: Path) -> Path | None:
    if not shutil.which("pdftoppm"):
        return None
    r = subprocess.run(  # noqa: S603
        ["pdftoppm", "-png", "-r", "160", "-singlefile", str(pdf), str(png_base)],
        capture_output=True,
        text=True,
        timeout=60,
    )
    out = png_base.with_suffix(".png")
    return out if r.returncode == 0 and out.is_file() else None


def render_tikz(
    project_dir: Path,
    cfg: BookaiConfig,
    file_rel: str,
    code: str,
    *,
    env: Mapping[str, str] | None = None,
    timeout: int = 90,
) -> TikzPreview:
    """Compile ``code`` (un environnement tikzpicture/circuitikz complet)."""
    if len(code) > MAX_CODE_CHARS:
        raise LatexCompileError(f"Figure trop longue ({len(code)} caractères, max {MAX_CODE_CHARS})")
    if not _TIKZ_ENV_RE.search(code):
        raise LatexCompileError("Le code doit contenir un environnement tikzpicture ou circuitikz")
    main = main_for(project_dir, cfg, file_rel)
    if not main.is_file():
        raise LatexCompileError(f"Main introuvable : {main}")
    engine = engine_for(cfg.latex.command)
    if not shutil.which(engine):
        raise LatexCompileError(f"{engine} n'est pas installé")

    preamble = extract_preamble(main.read_text(encoding="utf-8", errors="replace"))
    wrapper_src = build_wrapper(preamble, code)
    key = hashlib.sha1(f"{engine}\n{wrapper_src}".encode()).hexdigest()[:16]  # noqa: S324
    workdir = main.parent
    outdir = workdir / PREVIEW_DIRNAME
    outdir.mkdir(parents=True, exist_ok=True)
    svg_path = outdir / f"tikz_{key}.svg"
    png_path = outdir / f"tikz_{key}.png"

    t0 = time.monotonic()
    if svg_path.is_file():
        return TikzPreview(True, svg_path.read_text(encoding="utf-8"), None, True, 0, "", key, engine)
    if png_path.is_file():
        return TikzPreview(True, None, base64.b64encode(png_path.read_bytes()).decode(), True, 0, "", key, engine)

    with _lock:
        tex_path = outdir / f"tikz_{key}.tex"
        tex_path.write_text(wrapper_src, encoding="utf-8")
        cmd = [
            engine,
            "-interaction=nonstopmode",
            "-halt-on-error",
            f"-output-directory={PREVIEW_DIRNAME.as_posix()}",
            tex_path.relative_to(workdir).as_posix(),
        ]
        try:
            proc = subprocess.run(  # noqa: S603
                cmd, cwd=workdir, env=dict(env) if env else None, capture_output=True, text=True, timeout=timeout
            )
        except subprocess.TimeoutExpired as exc:
            raise LatexCompileError(f"Compilation interrompue après {timeout} s") from exc
        pdf_path = outdir / f"tikz_{key}.pdf"
        log_path = outdir / f"tikz_{key}.log"
        if proc.returncode != 0 or not pdf_path.is_file():
            tail = _log_tail(log_path, proc.stdout)
            return TikzPreview(False, None, None, False, int((time.monotonic() - t0) * 1000), tail, key, engine)
        svg: str | None = None
        png: str | None = None
        if _to_svg(pdf_path, svg_path):
            svg = svg_path.read_text(encoding="utf-8")
        else:
            out = _to_png(pdf_path, outdir / f"tikz_{key}")
            if out is None:
                raise LatexCompileError("Conversion du PDF impossible (pdftocairo / pdftoppm absents)")
            png = base64.b64encode(out.read_bytes()).decode()
        # Ménage : on garde svg/png + log, pas les auxiliaires.
        for ext in (".aux", ".out", ".fls", ".fdb_latexmk", ".bcf", ".run.xml", ".toc", ".idx"):
            p = outdir / f"tikz_{key}{ext}"
            if p.exists():
                p.unlink()
        return TikzPreview(True, svg, png, False, int((time.monotonic() - t0) * 1000), "", key, engine)
