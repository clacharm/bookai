"""Wrapper latexmk pour bookai."""

from __future__ import annotations

import logging
import re
import shutil
import subprocess
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from bookai.env import tex_memory_env
from bookai.errors import LatexCompileError

if TYPE_CHECKING:
    from bookai.config import VariantConfig

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CompileResult:
    success: bool
    duration_seconds: float
    return_code: int
    log_tail: str
    # L1 (v0.13) : nom du PDF produit, relatif au dossier de compilation
    # (renseigne pour les variantes ; None = PDF standard <stem>.pdf).
    pdf_name: str | None = None


_UNSAFE_FILENAME = re.compile(r'[\\/:*?"<>|\x00-\x1f]+')


def title_to_filename(title: str) -> str:
    """Titre d'un livre -> nom de fichier sûr (accents conservés, séparateurs retirés)."""
    cleaned = _UNSAFE_FILENAME.sub(" ", title)
    return re.sub(r"\s+", " ", cleaned).strip(" .")


def publish_pdf_copy(produced: Path, target: Path) -> str:
    """Remplace le PDF titré existant ; ignore une cible désignant déjà le même fichier."""
    try:
        # APFS insensible à la casse : integra.pdf et INTEGRA.pdf sont le même
        # fichier, déjà mis à jour par LaTeX. Ne jamais le recopier sur lui-même.
        if target.exists() and produced.samefile(target):
            return target.name
        shutil.copyfile(produced, target)
    except OSError as exc:
        logger.warning("Copie PDF %s echouee : %s", target.name, exc)
        return produced.name
    for suffix in (".synctex.gz", ".synctex"):
        sync = produced.with_suffix(suffix)
        if sync.is_file() and sync.stat().st_mtime >= produced.stat().st_mtime - 2:
            try:
                shutil.copyfile(sync, target.with_suffix(suffix))
            except OSError as exc:
                logger.warning("Copie SyncTeX %s echouee : %s", sync.name, exc)
    return target.name


def latexmk_available() -> bool:
    return shutil.which("latexmk") is not None


def build_ereader_wrapper(main_file: Path) -> Path:
    """Genere le wrapper de compilation « liseuse » a cote du main.

    Le style partage ``livre-commun.sty`` expose une option ``ereader``
    (palette noir/gris, polices epaisses, couleur neutralisee). On l'active
    SANS modifier les sources via ``\\PassOptionsToPackage`` place avant le
    ``\\documentclass`` (le wrapper inclut ensuite le main tel quel). Les
    fichiers auxiliaires restent separes de la compilation standard.
    """
    wrapper = main_file.parent / f"__ereader_{main_file.stem}.tex"
    wrapper.write_text(
        "% --- bookai ereader wrapper (auto-genere, ne pas editer) ---\n"
        "\\PassOptionsToPackage{ereader}{livre-commun}\n"
        f"\\input{{{main_file.stem}}}\n",
        encoding="utf-8",
    )
    return wrapper


def build_version_wrapper(main_file: Path, name: str, preamble: str) -> Path:
    """Wrapper d'une version du main ([[latex.versions]]) : préambule, puis \\input du main.

    Comme le wrapper liseuse, il active la version SANS modifier les sources
    (ex. ``\\PassOptionsToPackage{corrections}{livre-fascicule}``) ; ses fichiers
    auxiliaires restent séparés de ceux de la compilation standard.
    """
    wrapper = main_file.parent / f"__{name}_{main_file.stem}.tex"
    wrapper.write_text(
        f"% --- bookai : version « {name} » (auto-généré, ne pas éditer) ---\n"
        f"{preamble}\n\\input{{{main_file.stem}}}\n",
        encoding="utf-8",
    )
    return wrapper


def run_latexmk_variant(
    main_file: Path,
    command: str,
    variant: str = "standard",
    timeout: int = 300,
    env: Mapping[str, str] | None = None,
    output_stem: str | None = None,
    versions: Sequence[VariantConfig] = (),
) -> CompileResult:
    """Compile le livre en variante ``standard`` ou ``ereader`` (liseuse).

    ``output_stem`` (titre du livre) : le PDF livré s'appelle ``<output_stem>.pdf``
    (``<output_stem> (liseuse).pdf`` en liseuse), copie du PDF de latexmk, qui reste
    en place pour les compilations incrémentales. Sans lui : ``<stem>.pdf`` et
    ``<stem>-ereader.pdf``.
    """
    # NB : latexmk en nonstopmode produit souvent un PDF exploitable meme
    # avec un code de sortie non nul (refs non resolues, etc.). On expose
    # donc le PDF des qu'il existe, sans masquer l'echec.
    if variant == "standard":
        result = run_latexmk(main_file, command, timeout=timeout, env=env)
        produced = main_file.with_suffix(".pdf")
        std_name: str | None = None
        if produced.is_file():
            std_name = produced.name
            if output_stem:
                std_name = publish_pdf_copy(produced, produced.with_name(f"{output_stem}.pdf"))
        return CompileResult(
            success=result.success,
            duration_seconds=result.duration_seconds,
            return_code=result.return_code,
            log_tail=result.log_tail,
            pdf_name=std_name,
        )
    version = next((v for v in versions if v.name == variant), None)
    if version is not None:
        wrapper = build_version_wrapper(main_file, version.name, version.preamble)
        result = run_latexmk(wrapper, command, timeout=timeout, env=env)
        produced = wrapper.with_suffix(".pdf")
        vname: str | None = None
        if produced.is_file():
            label = version.label or version.name
            name = f"{output_stem} ({label}).pdf" if output_stem else f"{main_file.stem}-{version.name}.pdf"
            vname = publish_pdf_copy(produced, main_file.parent / name)
        return CompileResult(
            success=result.success,
            duration_seconds=result.duration_seconds,
            return_code=result.return_code,
            log_tail=result.log_tail,
            pdf_name=vname,
        )
    if variant != "ereader":
        raise LatexCompileError(f"Variante de compilation inconnue : {variant}")

    wrapper = build_ereader_wrapper(main_file)
    result = run_latexmk(wrapper, command, timeout=timeout, env=env)
    pdf_name: str | None = None
    produced = wrapper.with_suffix(".pdf")
    if produced.is_file():
        name = f"{output_stem} (liseuse).pdf" if output_stem else f"{main_file.stem}-ereader.pdf"
        pdf_name = publish_pdf_copy(produced, main_file.parent / name)  # sinon le pdf du wrapper reste utilisable
    return CompileResult(
        success=result.success,
        duration_seconds=result.duration_seconds,
        return_code=result.return_code,
        log_tail=result.log_tail,
        pdf_name=pdf_name,
    )


def run_prebuild(
    project_dir: Path,
    files: Sequence[str],
    command: str,
    timeout: int = 300,
    env: Mapping[str, str] | None = None,
) -> CompileResult | None:
    """Compile les dépendances du main ([latex].prebuild) ; retourne le 1er échec, sinon None."""
    root = project_dir.resolve()
    for rel in files:
        target = (project_dir / rel).resolve()
        if not target.is_relative_to(root) or not target.is_file():
            return CompileResult(False, 0.0, 1, f"prebuild : fichier introuvable ou hors du projet : {rel}")
        result = run_latexmk(target, command, timeout=timeout, env=env)
        if not result.success:
            return CompileResult(
                False, result.duration_seconds, result.return_code, f"prebuild {rel} :\n{result.log_tail}"
            )
    return None


def run_latexmk(
    main_file: Path,
    command: str,
    timeout: int = 300,
    env: Mapping[str, str] | None = None,
    extra_args: Sequence[str] = (),
) -> CompileResult:
    """Lance latexmk sur main_file avec la commande spécifiée dans book.toml.

    ``env`` : environnement complet du processus (ex. avec TEXINPUTS) ;
    ``extra_args`` : options insérées avant le fichier (ex. ``-jobname=...``).
    """
    if not latexmk_available():
        raise LatexCompileError("latexmk n'est pas installé")
    parts = command.split() + list(extra_args) + ["-synctex=1", main_file.name]
    result = _exec_latexmk(parts, main_file.parent, timeout, env)
    if _stale_previous_error(result) and "-g" not in parts:
        # latexmk ne relance pas un fichier inchangé dont la compilation précédente a échoué,
        # même si la cause a disparu (ex. PDF \includepdf produit depuis par le prebuild).
        logger.info("latexmk : erreur précédente figée pour %s, relance forcée (-g)", main_file.name)
        result = _exec_latexmk(parts[:-1] + ["-g", parts[-1]], main_file.parent, timeout, env)
    return result


def _stale_previous_error(result: CompileResult) -> bool:
    """latexmk n'a rien recompilé et rapporte seulement l'échec de son invocation précédente."""
    return (
        not result.success
        and "gave an error in previous invocation" in result.log_tail
        and "Nothing to do for" in result.log_tail
    )


LATEXMK_OUTPUT_DIR = "build"


def _save_full_output(workdir: Path, main_name: str, stdout: str, stderr: str) -> str | None:
    """Écrit stdout+stderr de latexmk dans ``build/latexmk-<stem>.log`` ; chemin relatif ou None."""
    target = workdir / LATEXMK_OUTPUT_DIR / f"latexmk-{Path(main_name).stem}.log"
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(stdout + ("\n--- stderr ---\n" + stderr if stderr.strip() else ""), encoding="utf-8")
    except OSError as exc:
        logger.warning("Sortie latexmk non sauvegardée (%s) : %s", target, exc)
        return None
    return target.relative_to(workdir).as_posix()


def _exec_latexmk(parts: list[str], workdir: Path, timeout: int, env: Mapping[str, str] | None) -> CompileResult:
    start = time.monotonic()
    try:
        # encoding="utf-8" + errors="replace" :
        # latexmk peut emettre du latin-1 selon les packages, sans cela on a
        # un UnicodeDecodeError au moment de decoder stdout/stderr.
        result = subprocess.run(  # noqa: S603
            parts,
            cwd=workdir,
            capture_output=True,
            check=False,
            timeout=timeout,
            encoding="utf-8",
            errors="replace",
            env=tex_memory_env(env),
        )
    except subprocess.TimeoutExpired as exc:
        raise LatexCompileError(f"latexmk timeout {timeout}s") from exc
    duration = time.monotonic() - start
    stdout = result.stdout or ""
    stderr = result.stderr or ""
    log_tail = "\n".join((stdout + "\n" + stderr).splitlines()[-30:])
    saved = _save_full_output(workdir, parts[-1], stdout, stderr)
    if saved is not None and result.returncode != 0:
        # Le .log de pdflatex est réécrit à chaque passe : seule la sortie
        # complète de latexmk permet de diagnostiquer un échec a posteriori.
        log_tail += f"\n[bookai] Sortie complète de latexmk : {saved}"
    return CompileResult(
        success=(result.returncode == 0),
        duration_seconds=duration,
        return_code=result.returncode,
        log_tail=log_tail,
    )
