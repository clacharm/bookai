"""Export EPUB 3 : tex4ebook, post-correction et validation EPUBCheck.

Chaîne validée sur les livres de ~/Mes_Livres (TeX Live 2026, tex4ht ≥ r80383) :

1. le dossier du fichier principal est copié dans ``<projet>/build/epub/<nom>/``
   (liens symboliques résolus, PDF et fichiers auxiliaires exclus) : tex4ebook y
   écrit ses nombreux fichiers intermédiaires sans toucher aux sources. L'option
   ``-B`` de tex4ebook n'est pas utilisée : elle supprime la navigation de l'EPUB ;
2. ``tex4ebook -f epub3`` avec la configuration :data:`TEX4EBOOK_CFG` et une
   mémoire pdfTeX augmentée (les gros livres dépassent la mémoire par défaut en
   construisant la navigation) ;
3. post-correction (:mod:`bookai.epub_postfix`) ;
4. validation EPUBCheck (W3C) si le JAR et Java sont disponibles.

Le résultat est déposé dans ``<projet>/epub/<tome ou nom du main>.epub``.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path

from bookai.compile_runner import title_to_filename
from bookai.config import BookaiConfig
from bookai.epub_postfix import postfix_epub
from bookai.errors import LatexCompileError

logger = logging.getLogger(__name__)

CFG_NAME = "bookai-epub.cfg"
EXTRA_MEM = "20000000"
EPUBCHECK_ENV = "BOOKAI_EPUBCHECK_JAR"
# Durée minimale accordée à tex4ebook (un livre de 800 pages prend ~4 min).
MIN_TIMEOUT = 1800

TEX4EBOOK_CFG = r"""\Preamble{xhtml,mathml,mathmlxmlns}
% Configuration bookai pour tex4ebook (EPUB 3).
% - mathmlxmlns : en mode HTML5, tex4ht omet l'espace de noms MathML ; il est
%   obligatoire en XHTML (EPUB).
% - babel-french rend « : » actif. Dans une cellule de tableau, tex4ht développe le
%   contenu avant que \hyperref ne le lise : l'étiquette arrive sous la forme
%   « cpr\protect :x ». On la ramène à une chaîne (« cpr:x », le nom enregistré
%   par \label) avant de construire \csname r@<étiquette>.
\ExplSyntaxOn
\str_new:N \l__bookai_label_str
\cs_new_protected:Npn \__bookai_clean_label:n #1
  {
    \str_set:Nx \l__bookai_label_str { \tl_to_str:n {#1} }
    \exp_args:NNx \str_remove_all:Nn \l__bookai_label_str { \tl_to_str:n { \protect } }
    \str_remove_all:Nn \l__bookai_label_str { ~ }
  }
\makeatletter
\def\label@hyperref[#1]
  {
    \__bookai_clean_label:n {#1}
    \exp_args:Nc \label@@hyperref { r@ \l__bookai_label_str } \l__bookai_label_str
  }
\makeatother
\ExplSyntaxOff
% - xcolor[table] (colortbl) + « \\ » dans un nœud TikZ (align=center) : tex4ht boucle
%   sur \everycr (TeX capacity exceeded). Un nœud TikZ n'est pas un tableau : on le vide,
%   dans tout dessin TikZ (environnement tikzpicture, \tikz, circuitikz…).
\AddToHook{env/tikzpicture/begin}{\everycr{}}
\AtBeginDocument{\ifdefined\tikzset\tikzset{every picture/.append style={execute at begin picture={\everycr{}}}}\fi}
%   Même boucle dans les alignements d'amsmath (aligned, align*, cases, pmatrix…).
\ExplSyntaxOn
\clist_map_inline:nn
  {
    aligned, alignedat, gathered, split, align, align*, alignat, alignat*, gather, gather*,
    flalign, flalign*, multline, multline*, cases, matrix, pmatrix, bmatrix, Bmatrix,
    vmatrix, Vmatrix, smallmatrix
  }
  { \AddToHook{env/#1/begin}{\everycr{}} }
\ExplSyntaxOff
% - tex4ht redéfinit \underline par un \def (non robuste) : dans une légende, hyperref le
%   développe et le \label qui suit échoue (« Undefined control sequence », \cur:lbl).
\AddToHook{begindocument/end}{\let\bookaiUnderline\underline\protected\def\underline{\bookaiUnderline}}
% - pgfsys-dvisvgm enveloppe \set@color et \reset@color dans des groupes SVG <g fill="black">
%   à chaque dessin. Dans un \tikz imbriqué, l'« original » devient la version enveloppée,
%   qui s'appelle elle-même (TeX capacity exceeded dès qu'un \color y figure) ; ailleurs, un
%   \reset@color sauté laisse un <g> ouvert et dvisvgm refuse la figure (« missing closing
%   tag(s): </g> », image absente de l'EPUB). Sans cette enveloppe, le texte des nœuds garde
%   ses couleurs (vérifié sur les figures des fascicules) : on la désactive.
\makeatletter
\AtBeginDocument{\ifdefined\pgfsys@text@to@black@hook\def\pgfsys@text@to@black@hook{}\fi}
% - Pour \nameref, tex4ht recopie la légende en la développant (\protected@xdef), puis
%   l'écrit avec l'étiquette : ses macros mathématiques (V_{\max}…) n'y survivent pas
%   (« Undefined control sequence »). Son crochet CaptionCommandsFix (configuré après
%   \begin{document}, une fois chargés les .4ht) donne aux légendes un titre vide pour
%   \nameref ; l'étiquette et \ref restent intacts. Défini ici : après \begin{document},
%   babel-french rend « : » actif et le nom « a:newlabel » serait faussé.
\def\bookai@empty@caption@title#1#2{%
  \expandafter\gdef\expandafter#1\expandafter{\csname a:newlabel\endcsname{}}}
\makeatother
% - Dans un longtable, les filets de booktabs (\toprule, \midrule, \bottomrule) placés autour
%   de \endfirsthead, \endhead ou \endfoot donnent « Misplaced \noalign » : les lignes
%   suivantes perdent leur numéro de table (id « TBL--17- ») et ces identifiants se
%   répètent d'une table à l'autre (EPUBCheck : Duplicate ID). \hline y fonctionne.
%   Même panne quand \addlinespace précède un \multicolumn : on le vide. (Une ligne vide
%   avant un \multicolumn la cause aussi, mais vider \par fait boucler tex4ht : à retirer
%   de la source.)
\AddToHook{env/longtable/begin}{%
  \let\toprule\hline\let\midrule\hline\let\bottomrule\hline\def\addlinespace{}}
% - braket : \bra, \ket et \braket passent par \mathinner, où tex4ht ne sait pas accrocher
%   un indice (\bra{k}_B) : <msub> vide, formule laissée ouverte, et le XHTML de tout le
%   chapitre devient invalide (des « /mo> » apparaissent même plus haut). Groupes ordinaires
%   à la place, même rendu.
\IfPackageLoadedTF{braket}{%
  \renewcommand\bra[1]{{\langle #1|}}%
  \renewcommand\ket[1]{{|#1\rangle}}%
  \renewcommand\braket[1]{{\langle #1\rangle}}}{}
% Réglages EPUB propres au livre (macros dessinées en TikZ rendues en texte, CSS…).
\InputIfFileExists{livre-epub.cfg}{}{}
\begin{document}
\makeatletter
\Configure{CaptionCommandsFix}{\let\protected@xdef\bookai@empty@caption@title}
\makeatother
\EndPreamble
"""

_IGNORED = (
    "*.pdf",
    "*.aux",
    "*.log",
    "*.toc",
    "*.out",
    "*.bbl",
    "*.bcf",
    "*.blg",
    "*.fls",
    "*.fdb_latexmk",
    "*.run.xml",
    "*.synctex.gz",
    "*.idx",
    "*.ilg",
    "*.ind",
    "*.lof",
    "*.lot",
    "*.listing",
    "*.epub",
    "build",
    "epub",
    "bak",
    ".git",
    ".latex-correct",
    "__pycache__",
)


@dataclass(frozen=True)
class EpubCheckMessage:
    severity: str  # FATAL | ERROR | WARNING
    id: str
    message: str
    location: str | None = None


@dataclass(frozen=True)
class EpubCheckReport:
    fatals: int
    errors: int
    warnings: int
    messages: list[EpubCheckMessage] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return self.fatals == 0 and self.errors == 0


@dataclass(frozen=True)
class EpubResult:
    success: bool
    duration_seconds: float
    return_code: int
    log_tail: str
    epub_path: Path | None
    postfix_stats: dict[str, int]
    report: EpubCheckReport | None


def tex4ebook_available() -> bool:
    return shutil.which("tex4ebook") is not None


def find_epubcheck(books_root: Path | None) -> Path | None:
    """JAR EPUBCheck : variable BOOKAI_EPUBCHECK_JAR, sinon _shared/epub/epubcheck/."""
    candidates = []
    if os.environ.get(EPUBCHECK_ENV):
        candidates.append(Path(os.environ[EPUBCHECK_ENV]).expanduser())
    if books_root is not None:
        candidates.append(books_root / "_shared" / "epub" / "epubcheck" / "epubcheck.jar")
    return next((c for c in candidates if c.is_file()), None)


def find_epubcheck_for_project(project_dir: Path) -> Path | None:
    """Comme :func:`find_epubcheck`, en remontant jusqu'au dossier qui contient ``_shared``."""
    for ancestor in (project_dir, *project_dir.parents):
        if (ancestor / "_shared").is_dir():
            return find_epubcheck(ancestor)
    return find_epubcheck(None)


# make4ht cherche les erreurs du journal avec le motif « [^:]+%:%d+%:.+ » sur tout le texte :
# coût quadratique, plus de 30 min par passe sur un journal de 2 Mo sans erreur (gros tome).
# Ce fichier de construction remplace Make.testlogfile par la même vérification, ligne par ligne.
FAST_LOGCHECK_MK4 = r"""
-- bookai : vérification du journal LaTeX en temps linéaire (voir epub.py).
local bookai_log = logging.new("htlatex")
Make.testlogfile = function(par)
  local mkutils = require("mkutils")
  local logfile = mkutils.file_in_builddir(par.input .. ".log", par)
  local f = io.open(logfile, "r")
  if not f then
    bookai_log:warning("Make4ht: cannot open log file " .. logfile)
    return 1
  end
  local content = f:read("*a")
  f:close()
  local tail = content:sub(-1256)
  if par.interaction ~= "errorstopmode" then
    local has_error = content:find("\n!", 1, true) ~= nil
    if not has_error then
      for line in content:gmatch("[^\n]+") do
        if line:match("^[^:]+:%d+:.") then
          has_error = true
          break
        end
      end
    end
    if has_error then
      local errors = require("make4ht-errorlogparser").parse(content)
      if #errors > 0 then
        bookai_log:error("Compilation errors in the htlatex run")
        bookai_log:error("Filename", "Line", "Message")
        for _, err in ipairs(errors) do
          bookai_log:error(err.filename or "?", err.line or "?", err.error)
          bookai_log:status(err.context)
        end
      end
    end
  end
  if tail:match("No pages of output") or tail:match("TeX capacity exceeded, sorry")
    or tail:match("That makes 100 errors") or tail:match("Emergency stop") then
    return 1
  end
  return 0
end
"""


def install_build_file(build_dir: Path, main_stem: str) -> Path:
    """Pose (ou complète) ``<main>.mk4``, que tex4ebook charge de lui-même : journal lu en temps linéaire."""
    target = build_dir / f"{main_stem}.mk4"
    existing = target.read_text(encoding="utf-8") if target.is_file() else ""
    target.write_text(existing.rstrip("\n") + ("\n" if existing else "") + FAST_LOGCHECK_MK4, encoding="utf-8")
    return target


def epub_source(project_dir: Path, cfg: BookaiConfig, main: Path) -> Path:
    """Fichier à convertir, s'il existe : ``epub_main`` du tome (relatif à son dossier) pour un
    tome, ``[latex] epub_main`` pour le livre principal ; sinon ``main``."""
    source: Path | None = None
    if cfg.structure.mode == "multi-volume" and main.parent != project_dir:
        try:
            entry = cfg.structure.volume(main.parent.relative_to(project_dir).as_posix())
        except ValueError:
            entry = None
        if entry is not None and entry.epub_main:
            source = main.parent / entry.epub_main
    if source is None and cfg.latex.epub_main and main == project_dir / cfg.latex.main:
        source = project_dir / cfg.latex.epub_main
    return source if source is not None and source.is_file() else main


def book_metadata(project_dir: Path, main: Path, title: str | None) -> tuple[str | None, tuple[str, str] | None]:
    """Titre complet et (série, rang) du livre pour l'OPF ; (title, None) si le book.toml est illisible."""
    from bookai.config import load_book_toml
    from bookai.titles import compilation_title, volume_series

    try:
        cfg = load_book_toml(project_dir / "book.toml")
    except Exception:  # noqa: BLE001 - métadonnées facultatives : l'EPUB reste produit
        return title, None
    return title or compilation_title(project_dir, cfg, main), volume_series(project_dir, cfg, main)


def parent_collection(project_dir: Path) -> str | None:
    """Collection mère d'une sous-collection (``[library] parent_collection``), pour l'OPF."""
    from bookai.config import load_book_toml

    try:
        return load_book_toml(project_dir / "book.toml").library.parent_collection or None
    except Exception:  # noqa: BLE001 - métadonnées facultatives
        return None


def translation_metadata(project_dir: Path, main: Path) -> tuple[str, str, list[str]] | None:
    """(langue, titre publié de l'original, modèles) si ``main`` est une traduction déclarée."""
    from bookai.config import load_book_toml
    from bookai.titles import compilation_title, translation_of

    try:
        cfg = load_book_toml(project_dir / "book.toml")
    except Exception:  # noqa: BLE001 - métadonnées facultatives
        return None
    t = translation_of(project_dir, cfg, main)
    if t is None:
        return None
    source = compilation_title(project_dir, cfg, project_dir / cfg.latex.main) or ""
    return t.lang, source, list(t.models)


def epub_output_path(project_dir: Path, main: Path, tome: str | None = None, title: str | None = None) -> Path:
    name = title_to_filename(title) if title else ""
    return project_dir / "epub" / f"{name or tome or main.stem}.epub"


def prepare_build_tree(main: Path, build_dir: Path, *, link_siblings: bool = False) -> Path:
    """Copie le dossier du main dans ``build_dir`` (vidé) ; retourne le main copié.

    ``link_siblings`` (tome d'une collection) : les dossiers voisins du tome (``latex_styles``,
    autres tomes…) sont liés à côté de ``build_dir``, pour que ``../latex_styles/x.sty`` se
    résolve depuis la copie de travail comme depuis le tome.
    """
    if build_dir.is_symlink():
        build_dir.unlink()  # lien posé par un tome précédent : ce tome prend sa place
    elif build_dir.exists():
        shutil.rmtree(build_dir)
    patterns = shutil.ignore_patterns(*_IGNORED)

    def ignore(directory: str, names: list[str]) -> set[str]:
        # Liens cassés : évalués depuis le dossier du lien. (L'option
        # ignore_dangling_symlinks de copytree résout les cibles relatives
        # depuis le dossier courant et écarte à tort ../_shared/livre-commun.sty.)
        dangling = {n for n in names if (Path(directory) / n).is_symlink() and not (Path(directory) / n).exists()}
        return set(patterns(directory, names)) | dangling

    shutil.copytree(main.parent, build_dir, symlinks=False, ignore=ignore)
    if link_siblings:
        _link_siblings(main.parent, build_dir)
    return build_dir / main.name


def _link_siblings(source_dir: Path, build_dir: Path) -> None:
    for sibling in source_dir.parent.iterdir():
        name = sibling.name
        if sibling == source_dir or name.startswith(".") or name in {"build", "epub"} or not sibling.is_dir():
            continue
        link = build_dir.parent / name
        if link.exists() or link.is_symlink():
            continue  # copie de travail d'un autre tome, ou lien déjà posé
        try:
            link.symlink_to(sibling.resolve(), target_is_directory=True)
        except OSError:
            continue


def tex4ebook_command(main_name: str, out_dir: str = "out") -> list[str]:
    return ["tex4ebook", "-f", "epub3", "-d", out_dir, "-c", CFG_NAME, main_name]


def tex4ebook_env(base: Mapping[str, str] | None = None) -> dict[str, str]:
    env = dict(os.environ if base is None else base)
    env["extra_mem_bot"] = EXTRA_MEM
    env["extra_mem_top"] = EXTRA_MEM
    return env


def parse_epubcheck_json(data: Mapping[str, object]) -> EpubCheckReport:
    checker = data.get("checker", {})
    assert isinstance(checker, dict)
    messages: list[EpubCheckMessage] = []
    raw_messages = data.get("messages", [])
    assert isinstance(raw_messages, list)
    for msg in raw_messages:
        severity = str(msg.get("severity", ""))
        if severity not in ("FATAL", "ERROR", "WARNING"):
            continue
        location = None
        locations = msg.get("locations") or []
        if locations:
            loc = locations[0]
            location = ":".join(str(loc[k]) for k in ("path", "line", "column") if loc.get(k) not in (None, -1))
        messages.append(EpubCheckMessage(severity, str(msg.get("ID", "")), str(msg.get("message", "")), location))
    return EpubCheckReport(
        fatals=int(checker.get("nFatal", 0)),
        errors=int(checker.get("nError", 0)),
        warnings=int(checker.get("nWarning", 0)),
        messages=messages,
    )


def run_epubcheck(epub_file: Path, jar: Path, timeout: int = 600) -> EpubCheckReport | None:
    """Valide ``epub_file`` ; None si Java est absent ou si EPUBCheck échoue."""
    if shutil.which("java") is None:
        logger.warning("Java introuvable : validation EPUBCheck ignorée")
        return None
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "report.json"
        try:
            subprocess.run(  # noqa: S603
                ["java", "-jar", str(jar), str(epub_file), "--json", str(out)],  # noqa: S607
                capture_output=True,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired:
            logger.warning("EPUBCheck interrompu après %ss", timeout)
            return None
        if not out.is_file():
            return None
        return parse_epubcheck_json(json.loads(out.read_text(encoding="utf-8")))


def export_epub(
    project_dir: Path,
    main: Path,
    *,
    tome: str | None = None,
    epubcheck_jar: Path | None = None,
    timeout: int = MIN_TIMEOUT,
    base_env: Mapping[str, str] | None = None,
    title: str | None = None,
) -> EpubResult:
    """Produit ``<projet>/epub/<nom>.epub`` à partir de ``main``.

    Raises:
        LatexCompileError : tex4ebook a dépassé ``timeout``.
    """
    name = tome or main.stem
    build_dir = project_dir / "build" / "epub" / name
    main_copy = prepare_build_tree(main, build_dir, link_siblings=tome is not None and main.parent != project_dir)
    (build_dir / CFG_NAME).write_text(TEX4EBOOK_CFG, encoding="utf-8")
    install_build_file(build_dir, main_copy.stem)

    start = time.monotonic()
    try:
        proc = subprocess.run(  # noqa: S603
            tex4ebook_command(main_copy.name),
            cwd=build_dir,
            env=tex4ebook_env(base_env),
            capture_output=True,
            timeout=max(timeout, MIN_TIMEOUT),
            check=False,
            encoding="utf-8",
            errors="replace",
        )
    except subprocess.TimeoutExpired as exc:
        raise LatexCompileError(f"tex4ebook a dépassé {max(timeout, MIN_TIMEOUT)}s") from exc
    duration = time.monotonic() - start
    log_tail = "\n".join((proc.stdout + proc.stderr).splitlines()[-40:])

    produced = build_dir / "out" / f"{main_copy.stem}.epub"
    if not produced.is_file():
        return EpubResult(False, duration, proc.returncode, log_tail, None, {}, None)

    target = epub_output_path(project_dir, main, tome, title)
    target.parent.mkdir(parents=True, exist_ok=True)
    book_title, series = book_metadata(project_dir, main, title)
    stats = postfix_epub(
        produced,
        target,
        title=book_title,
        series=series,
        translation=translation_metadata(project_dir, main),
        collection=parent_collection(project_dir) if series is not None else None,
    )
    report = run_epubcheck(target, epubcheck_jar) if epubcheck_jar is not None else None
    # tex4ebook sort en code 1 dès qu'une erreur TeX non bloquante survient : l'EPUB
    # existe quand même. Le succès est donc jugé sur la validation quand elle a lieu.
    success = report.valid if report is not None else proc.returncode == 0
    return EpubResult(success, duration, proc.returncode, log_tail, target, stats, report)
