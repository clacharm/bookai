"""Compilation d'un chapitre isole en preview.

v0.9 : on cree un wrapper LaTeX qui reprend le preambule du main.tex
et n'inclut que le chapitre demande, puis on compile ce wrapper avec
latexmk. Permet une preview rapide d'un seul chapitre sans recompiler
tout le livre.

Approche dite "A" (wrapper) :
    - lit le main.tex et extrait tout ce qui precede `\\begin{document}`
    - genere un fichier `__chapter_preview_<hash>.tex` au meme niveau
      que main.tex (preserve les chemins relatifs pour `\\input`)
    - construit un mini document qui n'inclut que le chapitre demande
    - lance latexmk via run_latexmk()
    - retourne un ChapterCompileResult avec le chemin du PDF genere

Choix volontairement simple :
    - on ne touche pas a `\\include` (toujours `\\input`) car
      `\\include` provoque un saut de page et un .aux par chapitre,
      pas adapte a une preview
    - le wrapper n'est PAS supprime apres compilation : latexmk
      reutilise ses .aux/.toc/.fls aux passes suivantes, ce qui
      accelere les recompiles repetes du meme chapitre
"""

from __future__ import annotations

import hashlib
import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from bookai.compile_runner import run_latexmk, run_latexmk_variant
from bookai.errors import LatexCompileError

logger = logging.getLogger(__name__)

_BEGIN_DOC_RE = re.compile(r"\\begin\{document\}")
_END_DOC_RE = re.compile(r"\\end\{document\}")


@dataclass(frozen=True)
class ChapterCompileResult:
    success: bool
    duration_seconds: float
    return_code: int
    log_tail: str
    pdf_path: Path | None
    wrapper_path: Path


def extract_preamble(main_source: str) -> str:
    """Retourne tout ce qui precede `\\begin{document}` (preambule inclus).

    Si `\\begin{document}` est absent, leve LatexCompileError.
    """
    m = _BEGIN_DOC_RE.search(main_source)
    if not m:
        raise LatexCompileError(r"main.tex sans \begin{document} : impossible de generer un wrapper de chapitre")
    return main_source[: m.start()]


def _input_path_for_wrapper(chapter: Path, workdir: Path) -> str:
    """Chemin a passer a \\input{} depuis le wrapper.

    `chapter` est un chemin (absolu ou relatif au workdir). `workdir`
    est le dossier qui contient main.tex (et donc le wrapper).
    \\input prefere les chemins sans extension .tex, on la retire.
    """
    chapter_abs = chapter if chapter.is_absolute() else (workdir / chapter).resolve()
    rel = chapter_abs.relative_to(workdir.resolve())
    s = rel.as_posix()
    if s.endswith(".tex"):
        s = s[:-4]
    return s


def compile_chapter(
    main_tex: Path,
    chapter_relpath: Path,
    command: str,
    timeout: int = 180,
    variant: str = "standard",
    env: Mapping[str, str] | None = None,
) -> ChapterCompileResult:
    """Compile le chapitre `chapter_relpath` via un wrapper genere.

    Parameters
    ----------
    main_tex
        Chemin du main.tex du livre/tome (pour recuperer le preambule).
    chapter_relpath
        Chemin du .tex du chapitre (absolu ou relatif au dossier de main_tex).
    command
        Commande latexmk a utiliser (typiquement `cfg.latex.command`).
    timeout
        Timeout latexmk en secondes (180s par defaut, plus court qu'un
        livre complet).
    """
    if not main_tex.is_file():
        raise LatexCompileError(f"main.tex introuvable : {main_tex}")
    workdir = main_tex.parent

    chapter_abs = (chapter_relpath if chapter_relpath.is_absolute() else workdir / chapter_relpath).resolve()
    if not chapter_abs.is_file():
        raise LatexCompileError(f"chapitre introuvable : {chapter_abs}")

    # Un main ou un document autonome se compile directement, sans imbriquer
    # deux environnements document dans un wrapper.
    if _BEGIN_DOC_RE.search(chapter_abs.read_text(encoding="utf-8")):
        result = run_latexmk_variant(chapter_abs, command, variant=variant, timeout=timeout, env=env)
        pdf = chapter_abs.parent / (result.pdf_name or chapter_abs.with_suffix(".pdf").name)
        return ChapterCompileResult(
            result.success,
            result.duration_seconds,
            result.return_code,
            result.log_tail,
            pdf if pdf.is_file() else None,
            chapter_abs,
        )

    preamble = extract_preamble(main_tex.read_text(encoding="utf-8"))
    input_path = _input_path_for_wrapper(chapter_abs, workdir)

    # nom stable par chapitre : reutilise les .aux/.toc latexmk
    # L1 (v0.13) : la variante fait partie du hash pour que les .aux/.toc de
    # la version liseuse ne polluent pas ceux de la version standard.
    h = hashlib.sha1(f"{input_path}|{variant}".encode()).hexdigest()[:8]  # noqa: S324
    wrapper = workdir / f"__chapter_preview_{h}.tex"

    # Variante liseuse : active l'option ereader de livre-commun.sty AVANT le
    # preambule (PassOptionsToPackage doit preceder le chargement du package).
    ereader_prefix = "\\PassOptionsToPackage{ereader}{livre-commun}\n" if variant == "ereader" else ""

    wrapper_content = (
        ereader_prefix
        + preamble
        + "\n"
        + "% --- bookai chapter preview wrapper (auto-genere, ne pas editer) ---\n"
        + "\\begin{document}\n"
        + f"\\input{{{input_path}}}\n"
        + "\\end{document}\n"
    )
    # garde-fou : ne devrait jamais arriver mais le preambule pourrait
    # contenir un \end{document} commente dans une chaine bizarre
    if _END_DOC_RE.search(preamble):
        logger.warning("preambule contient \\end{document} : compilation incertaine")

    wrapper.write_text(wrapper_content, encoding="utf-8")
    logger.info("wrapper preview ecrit : %s", wrapper)

    result = run_latexmk(wrapper, command, timeout=timeout, env=env)

    pdf = wrapper.with_suffix(".pdf")
    return ChapterCompileResult(
        success=result.success,
        duration_seconds=result.duration_seconds,
        return_code=result.return_code,
        log_tail=result.log_tail,
        pdf_path=pdf if pdf.is_file() else None,
        wrapper_path=wrapper,
    )
