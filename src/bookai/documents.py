"""Projets « recueil de documents » : supports de cours autonomes, en plusieurs versions.

Un projet de ce type (ex. les supports de la LP MVE) n'a pas un document principal
mais des dizaines de documents autonomes (``\\documentclass`` chacun), répartis
dans des sous-dossiers, avec un style commun à la racine et souvent deux versions
d'un même source (étudiant / enseignant). Tout est décrit dans ``book.toml`` :

- ``[latex] texinputs`` : dossiers ajoutés à TEXINPUTS (style à la racine) ;
- ``[documents]`` : motifs d'inclusion/exclusion, versions (suffixe du PDF et
  préambule TeX), motifs de noms auxquels s'appliquent les versions ;
- ``[tasks]`` : commandes du projet lancées à la racine (assemblage de fascicules...).

Les PDF portent les mêmes noms que ceux produits par un Makefile du type
``-jobname=<nom>_prof "\\PassOptionsToPackage{corrige}{lpmve}\\input{<nom>}"`` :
bookai et le Makefile du projet restent interchangeables.
"""

from __future__ import annotations

import fnmatch
import os
import re
import shlex
import shutil
import subprocess
import time
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from bookai.compile_runner import CompileResult, run_latexmk
from bookai.config import BookaiConfig, DocumentsConfig, VariantConfig
from bookai.errors import BookaiError, LatexCompileError

_DOCUMENTCLASS = re.compile(r"^[^%\n]*\\documentclass", re.M)
_SKIPPED_DIRS = {".git", "build", "epub", "bak", ".latex-correct", "node_modules", "__pycache__"}


class DocumentError(BookaiError):
    """Document, version ou tâche inconnu(e) ou interdit(e)."""


@dataclass(frozen=True)
class DocumentOutput:
    name: str | None  # version (None : document sans version)
    label: str | None
    pdf_path: str  # relatif au projet
    exists: bool
    up_to_date: bool


@dataclass(frozen=True)
class DocumentInfo:
    path: str  # relatif au projet, séparateurs « / »
    group: str  # dossier relatif (« . » à la racine)
    outputs: list[DocumentOutput]


@dataclass(frozen=True)
class TaskResult:
    success: bool
    duration_seconds: float
    return_code: int
    log_tail: str


def texinputs_env(project_dir: Path, texinputs: list[str], base: Mapping[str, str] | None = None) -> dict[str, str]:
    """Environnement avec TEXINPUTS = dossier courant + dossiers du projet (récursifs) + défauts.

    « . » en tête : un fichier du dossier compilé l'emporte sur ses homonymes trouvés par la
    recherche récursive (deux tomes ont chacun leur livre.tex ; tex4ebook, qui n'utilise pas
    latexmk, lisait sinon celui de l'autre tome).
    """
    env = dict(os.environ if base is None else base)
    if texinputs:
        dirs = [f"{(project_dir / d).resolve()}//" for d in texinputs]
        # le séparateur final conserve les chemins TeX par défaut
        env["TEXINPUTS"] = ".:" + ":".join(dirs) + ":"
    return env


def project_env(project_dir: Path, cfg: BookaiConfig) -> dict[str, str] | None:
    """Environnement de compilation du projet, ou None s'il n'a rien de particulier."""
    return texinputs_env(project_dir, cfg.latex.texinputs) if cfg.latex.texinputs else None


def _is_standalone(path: Path) -> bool:
    try:
        head = path.read_text(encoding="utf-8", errors="replace")[:20000]
    except OSError:
        return False
    return _DOCUMENTCLASS.search(head) is not None


def _matches(relpath: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatch(relpath, p) or fnmatch.fnmatch(relpath, p.replace("**/", "")) for p in patterns)


def variants_for(filename: str, docs: DocumentsConfig) -> list[VariantConfig]:
    if docs.variants and any(fnmatch.fnmatch(filename, p) for p in docs.variants_apply):
        return docs.variants
    return []


def _output(project_dir: Path, tex: Path, variant: VariantConfig | None) -> DocumentOutput:
    pdf = tex.with_name(f"{tex.stem}{variant.suffix if variant else ''}.pdf")
    exists = pdf.is_file()
    return DocumentOutput(
        name=variant.name if variant else None,
        label=(variant.label or variant.name) if variant else None,
        pdf_path=pdf.relative_to(project_dir).as_posix(),
        exists=exists,
        up_to_date=exists and pdf.stat().st_mtime >= tex.stat().st_mtime,
    )


def discover_documents(project_dir: Path, cfg: BookaiConfig) -> list[DocumentInfo]:
    """Documents autonomes du projet (avec ``\\documentclass``), triés par chemin."""
    docs = cfg.documents
    if docs is None:
        return []
    found: list[DocumentInfo] = []
    for root, dirs, files in os.walk(project_dir):
        dirs[:] = sorted(d for d in dirs if d not in _SKIPPED_DIRS and not d.startswith("."))
        for name in sorted(files):
            if not name.endswith(".tex") or name.startswith("__"):
                continue
            tex = Path(root) / name
            rel = tex.relative_to(project_dir).as_posix()
            if not _matches(rel, docs.include) or _matches(rel, docs.exclude) or not _is_standalone(tex):
                continue
            variants: list[VariantConfig | None] = list(variants_for(name, docs)) or [None]
            group = tex.parent.relative_to(project_dir).as_posix()
            found.append(DocumentInfo(rel, group, [_output(project_dir, tex, v) for v in variants]))
    return sorted(found, key=lambda d: d.path)


def _wrapper(tex: Path, variant: VariantConfig) -> Path:
    """Fichier ``__variant_<version>_<nom>.tex`` : préambule de la version puis \\input du document."""
    wrapper = tex.with_name(f"__variant_{variant.name}_{tex.stem}.tex")
    wrapper.write_text(
        f"% --- bookai : version « {variant.name} » (auto-généré, ne pas éditer) ---\n"
        f"{variant.preamble}\n\\input{{{tex.stem}}}\n",
        encoding="utf-8",
    )
    return wrapper


def compile_document(
    project_dir: Path,
    cfg: BookaiConfig,
    relpath: str,
    variant: str | None,
    *,
    timeout: int | None = None,
) -> CompileResult:
    """Compile un document du projet dans la version demandée.

    Raises:
        DocumentError : document absent de la liste du projet, ou version inconnue.
        LatexCompileError : dépassement du délai.
    """
    known = {d.path: d for d in discover_documents(project_dir, cfg)}
    doc = known.get(relpath)
    if doc is None:
        raise DocumentError(f"Document inconnu dans ce projet : {relpath}")
    tex = project_dir / relpath
    names = [o.name for o in doc.outputs]
    if variant not in names:
        raise DocumentError(f"Version {variant!r} indisponible pour {relpath} (possibles : {names})")

    target: Path = tex
    jobname = tex.stem
    if variant is not None:
        assert cfg.documents is not None
        v = next(x for x in cfg.documents.variants if x.name == variant)
        jobname = f"{tex.stem}{v.suffix}"
        if v.preamble.strip():
            target = _wrapper(tex, v)
    result = run_latexmk(
        target,
        cfg.latex.command,
        timeout=timeout or cfg.latex.timeout,
        env=project_env(project_dir, cfg),
        extra_args=[f"-jobname={jobname}"],
    )
    pdf = tex.with_name(f"{jobname}.pdf")
    return CompileResult(
        success=result.success,
        duration_seconds=result.duration_seconds,
        return_code=result.return_code,
        log_tail=result.log_tail,
        pdf_name=pdf.name if pdf.is_file() else None,
    )


def run_task(project_dir: Path, cfg: BookaiConfig, name: str, *, timeout: int = 3600) -> TaskResult:
    """Lance la commande ``[tasks].<name>`` du projet, à sa racine (sans shell)."""
    if name not in cfg.tasks:
        raise DocumentError(f"Tâche inconnue : {name}")
    start = time.monotonic()
    try:
        proc = subprocess.run(  # noqa: S603 - commande déclarée par l'auteur dans son book.toml
            shlex.split(cfg.tasks[name]),
            cwd=project_dir,
            env=texinputs_env(project_dir, cfg.latex.texinputs),
            capture_output=True,
            timeout=timeout,
            check=False,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired as exc:
        raise LatexCompileError(f"tâche {name} : délai de {timeout}s dépassé") from exc
    except FileNotFoundError as exc:
        return TaskResult(False, time.monotonic() - start, 127, str(exc))
    tail = "\n".join((proc.stdout + "\n" + proc.stderr).strip().splitlines()[-40:])
    return TaskResult(proc.returncode == 0, time.monotonic() - start, proc.returncode, tail)


def pdf_text(pdf: Path) -> str | None:
    """Texte d'un PDF via pdftotext (None si l'outil est absent)."""
    if shutil.which("pdftotext") is None:
        return None
    out = subprocess.run(["pdftotext", str(pdf), "-"], capture_output=True, text=True, check=False)  # noqa: S603,S607
    return out.stdout
