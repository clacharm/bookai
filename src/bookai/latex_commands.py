"""Inventaire des commandes et environnements LaTeX définis par le style.

I8 (v0.16). Parcourt les ``.sty`` / ``.cls`` du livre et de ``_shared/``
(et les ``.tex`` de macros à la racine du livre) pour en extraire les
définitions destinées à l'auteur : ``\\newcommand``, ``\\newenvironment``,
``\\newtcolorbox``, ``\\lstnewenvironment``, ``\\NewDocumentCommand``…

Sert la palette de commandes et l'autocomplétion de l'éditeur LaTeX.
Analyse ligne à ligne, volontairement tolérante : un fichier de style
n'est pas du LaTeX « parsable », on cherche les lignes qui *commencent*
une définition. Les ``\\renew…`` sont ignorés (ils redéfinissent une
commande existante, en général interne : ``\\headrulewidth``,
``\\thechapter``…), de même que les noms contenant ``@``.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

__all__ = ["LatexCommand", "scan_file", "scan_paths", "project_definition_files"]

# ---------------------------------------------------------------------------
# Modèle
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class LatexCommand:
    """Une commande ou un environnement défini par un fichier de style."""

    name: str
    """Nom sans antislash (``motcle``, ``pointcle``)."""
    kind: str
    """``"command"`` ou ``"environment"``."""
    nargs: int
    """Nombre d'arguments obligatoires (``{…}``)."""
    optional: str | None
    """Valeur par défaut de l'argument optionnel ``[…]`` ; ``None`` s'il n'y en a pas."""
    file: str
    """Chemin d'affichage (``_shared/livre-commun.sty``, ``livre-couleur.sty``)."""
    line: int
    """Ligne (1-based) de la définition."""
    section: str
    """Titre de la section du fichier (commentaire encadré de ``% ----``), ou ``""``."""
    doc: str
    """Commentaire(s) placés juste au-dessus de la définition, ou ``""``."""
    definer: str
    """Macro de définition employée (``newcommand``, ``newtcolorbox``…)."""
    body: str | None = None
    """Corps d'une ``\\newcommand`` simple (``#1``… pour les arguments), pour
    l'aperçu KaTeX ; ``None`` pour les environnements et les définitions complexes."""

    @property
    def snippet(self) -> str:
        """Texte à insérer dans l'éditeur."""
        args = ("[]" if self.optional is not None else "") + "{}" * self.nargs
        if self.kind == "environment":
            return f"\\begin{{{self.name}}}{args}\n  \n\\end{{{self.name}}}"
        return f"\\{self.name}{args}"

    @property
    def usage(self) -> str:
        """Signature lisible : ``\\motcle{…}``, ``\\begin{pointcle}[…] … \\end{pointcle}``."""
        args = ("[…]" if self.optional is not None else "") + "{…}" * self.nargs
        if self.kind == "environment":
            return f"\\begin{{{self.name}}}{args} … \\end{{{self.name}}}"
        return f"\\{self.name}{args}"


# ---------------------------------------------------------------------------
# Reconnaissance des définitions
# ---------------------------------------------------------------------------

# Suite d'arguments optionnels « [n][défaut] » après le nom.
_BRACKETS = r"((?:\s*\[[^\]\n]*\])*)"
_BRACKET_RE = re.compile(r"\[([^\]\n]*)\]")

# \newcommand{\nom}[n][def] / \newcommand\nom[n]
_CMD_RE = re.compile(r"\\(newcommand|providecommand|DeclareRobustCommand)\*?\s*\{?\\([A-Za-z@]+)\}?" + _BRACKETS)
# \newenvironment{nom}[n][def]
_ENV_RE = re.compile(r"\\(newenvironment)\*?\s*\{([A-Za-z@*]+)\}" + _BRACKETS)
# \newtcolorbox[use counter=…]{nom}[n][def]  (tcolorbox) — l'optionnel initial
# est une liste d'options d'initialisation, pas un argument.
_TCB_RE = re.compile(
    r"\\(newtcolorbox|NewTColorBox|DeclareTColorBox|newtcbtheorem)\s*(?:\[[^\]\n]*\]\s*)?\{([A-Za-z@*]+)\}" + _BRACKETS
)
# \lstnewenvironment{nom}[n][def], \newtcblisting[options]{nom}[n][def] :
# environnements de code (contenu verbatim), reconnus par leur « definer ».
_LST_RE = re.compile(r"\\(lstnewenvironment|newtcblisting)\s*(?:\[[^\]\n]*\]\s*)?\{([A-Za-z@*]+)\}" + _BRACKETS)
# \newtheorem{nom}… : environnement à argument optionnel (nom du théorème)
_THM_RE = re.compile(r"\\(newtheorem)\*?\s*\{([A-Za-z@*]+)\}")
# xparse : \NewDocumentCommand{\nom}{spec} / \NewDocumentEnvironment{nom}{spec}
# La spec admet un niveau d'accolades : « m O{défaut} ».
_SPEC = r"(?:[^{}\n]|\{[^{}\n]*\})*"
_XCMD_RE = re.compile(
    r"\\(NewDocumentCommand|ProvideDocumentCommand|DeclareDocumentCommand)\s*\{?\\([A-Za-z@]+)\}?\s*\{("
    + _SPEC
    + r")\}"
)
_XENV_RE = re.compile(
    r"\\(NewDocumentEnvironment|DeclareDocumentEnvironment|NewTCBListing|DeclareTCBListing)\s*\{([A-Za-z@*]+)\}\s*\{("
    + _SPEC
    + r")\}"
)

# Commentaires : ligne « règle » (% ------) et ligne de texte.
_RULE_RE = re.compile(r"^\s*%+\s*[-=*_]{4,}\s*$")
_COMMENT_RE = re.compile(r"^\s*%+\s?(.*?)\s*$")


def _classic_args(brackets: str) -> tuple[int, str | None]:
    """``[2][def]`` → (nargs obligatoires, défaut optionnel)."""
    found = _BRACKET_RE.findall(brackets)
    if not found:
        return 0, None
    try:
        total = int(found[0].strip() or "0")
    except ValueError:
        total = 0
    if len(found) >= 2:
        # Le premier argument est optionnel : il ne compte pas parmi les {…}.
        return max(0, total - 1), found[1]
    return total, None


def _xparse_args(spec: str) -> tuple[int, str | None]:
    """Spec xparse (``m o O{def} s``) → (nargs obligatoires, défaut optionnel)."""
    nargs = spec.count("m") + spec.count("r") + spec.count("v")
    if "o" in spec or "O" in spec or "d" in spec or "D" in spec:
        m = re.search(r"O\{([^}]*)\}", spec)
        return nargs, (m.group(1) if m else "")
    return nargs, None


def _match_definition(line: str) -> tuple[str, str, str, int, str | None] | None:
    """Retourne (definer, kind, name, nargs, optional) si la ligne ouvre une définition."""
    stripped = line.lstrip()
    if not stripped.startswith("\\") or stripped.startswith("%"):
        return None
    m = _CMD_RE.match(stripped)
    if m:
        nargs, opt = _classic_args(m.group(3))
        return m.group(1), "command", m.group(2), nargs, opt
    for rx in (_ENV_RE, _TCB_RE, _LST_RE):
        m = rx.match(stripped)
        if m:
            nargs, opt = _classic_args(m.group(3))
            return m.group(1), "environment", m.group(2), nargs, opt
    m = _THM_RE.match(stripped)
    if m:
        return m.group(1), "environment", m.group(2), 0, ""
    m = _XCMD_RE.match(stripped)
    if m:
        nargs, opt = _xparse_args(m.group(3))
        return m.group(1), "command", m.group(2), nargs, opt
    m = _XENV_RE.match(stripped)
    if m:
        nargs, opt = _xparse_args(m.group(3))
        return m.group(1), "environment", m.group(2), nargs, opt
    return None


# ---------------------------------------------------------------------------
# Parcours d'un fichier
# ---------------------------------------------------------------------------


def _balanced_body(lines: list[str], idx: int, col: int, max_chars: int = 1500) -> str | None:
    """Corps ``{…}`` équilibré commençant à ``lines[idx][col:]`` (sur plusieurs lignes au besoin)."""
    buf: list[str] = []
    depth = 0
    started = False
    n = 0
    i, j = idx, col
    while i < len(lines) and i < idx + 12:
        line = lines[i]
        while j < len(line):
            ch = line[j]
            if ch == "%" and (j == 0 or line[j - 1] != "\\"):
                break  # commentaire : fin de ligne
            if not started:
                if ch == "{":
                    started = True
                    depth = 1
                elif not ch.isspace():
                    return None
            else:
                if ch == "{" and line[j - 1 : j] != "\\":
                    depth += 1
                elif ch == "}" and line[j - 1 : j] != "\\":
                    depth -= 1
                    if depth == 0:
                        return "".join(buf).strip()
                buf.append(ch)
                n += 1
                if n > max_chars:
                    return None
            j += 1
        if started:
            buf.append("\n")
        i, j = i + 1, 0
    return None


def scan_text(text: str, display_path: str) -> list[LatexCommand]:
    """Extrait les définitions d'un contenu de style."""
    out: list[LatexCommand] = []
    all_lines = text.splitlines()
    section = ""
    expect_title = False  # une règle vient d'être lue : le commentaire suivant est un titre
    just_titled = False  # un titre vient d'être lu : la règle suivante le ferme
    doc_lines: list[str] = []

    for lineno, raw in enumerate(text.splitlines(), start=1):
        if not raw.strip():
            doc_lines = []
            expect_title = just_titled = False
            continue
        if _RULE_RE.match(raw):
            # Règle « % ----- » : ouvre un titre de section, ou ferme celui qui précède.
            expect_title = not just_titled
            just_titled = False
            doc_lines = []
            continue
        cm = _COMMENT_RE.match(raw)
        if cm:
            comment = cm.group(1)
            if expect_title:
                section = comment
                expect_title = False
                just_titled = True
                doc_lines = []
            elif comment:
                just_titled = False
                doc_lines.append(comment)
            continue
        expect_title = just_titled = False

        found = _match_definition(raw)
        if found is not None:
            definer, kind, name, nargs, optional = found
            body: str | None = None
            if kind == "command" and definer in ("newcommand", "providecommand", "DeclareRobustCommand"):
                cm2 = _CMD_RE.search(raw)
                if cm2 is not None:
                    body = _balanced_body(all_lines, lineno - 1, cm2.end())
            if "@" not in name:
                out.append(
                    LatexCommand(
                        name=name.rstrip("*"),
                        kind=kind,
                        nargs=nargs,
                        optional=optional,
                        file=display_path,
                        line=lineno,
                        section=section,
                        doc=" ".join(doc_lines[-3:]),
                        definer=definer,
                        body=body,
                    )
                )
        doc_lines = []
    return out


def scan_file(path: Path, display_path: str) -> list[LatexCommand]:
    """Extrait les définitions d'un fichier (UTF-8 tolérant)."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    return scan_text(text, display_path)


# ---------------------------------------------------------------------------
# Sélection des fichiers
# ---------------------------------------------------------------------------

_MACRO_TEX_RE = re.compile(r"(macro|preambule|preamble|commandes?)", re.IGNORECASE)
_SKIP_DIRS = {"build", "epub", ".git", "node_modules", "__pycache__"}
_USEPACKAGE_RE = re.compile(r"\\(?:usepackage|RequirePackage|documentclass)\s*(?:\[[^\]]*\]\s*)?\{([^}]*)\}")


def _used_packages(files: list[Path]) -> set[str]:
    """Noms des paquets / classes chargés par ces fichiers (``\\usepackage{a,b}``)."""
    names: set[str] = set()
    for f in files:
        try:
            text = f.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for m in _USEPACKAGE_RE.finditer(text):
            names.update(n.strip() for n in m.group(1).split(",") if n.strip())
    return names


def project_definition_files(project_dir: Path, books_root: Path | None) -> list[tuple[Path, str]]:
    """Fichiers à analyser pour un livre : (chemin, chemin d'affichage).

    Ordre : styles du livre, ``.tex`` de macros du livre (racine et un
    niveau), puis les styles de ``_shared/`` **réellement chargés** par le
    livre (``\\usepackage`` dans ses ``.tex`` / ``.sty`` racine, ou lien
    symbolique). Si aucun n'est identifié, tous les ``_shared/*.sty`` sont
    pris. Les doublons par chemin résolu (ex. ``livre-commun.sty`` en lien
    symbolique vers ``_shared``) sont éliminés, le premier rencontré gagne ;
    un fichier qui se résout dans ``_shared`` est affiché comme tel.
    """
    shared_dir = (books_root / "_shared").resolve() if books_root is not None else None
    candidates: list[Path] = []
    project_styles = sorted(project_dir.glob("*.sty")) + sorted(project_dir.glob("*.cls"))
    candidates += project_styles
    tex_root = sorted(project_dir.glob("*.tex"))
    tex_sub = [
        p
        for p in sorted(project_dir.glob("*/*.tex"))
        if p.parent.name not in _SKIP_DIRS and _MACRO_TEX_RE.search(p.name)
    ]
    candidates += tex_root + tex_sub
    if shared_dir is not None and shared_dir.is_dir():
        shared_all = sorted(shared_dir.glob("*.sty")) + sorted(shared_dir.glob("*.cls"))
        used = _used_packages(project_styles + tex_root + tex_sub)
        shared_used = [p for p in shared_all if p.stem in used]
        candidates += shared_used or shared_all

    seen: set[Path] = set()
    out: list[tuple[Path, str]] = []
    for p in candidates:
        if not p.is_file():
            continue
        real = p.resolve()
        if real in seen:
            continue
        seen.add(real)
        if shared_dir is not None and real.is_relative_to(shared_dir):
            display = f"_shared/{real.relative_to(shared_dir).as_posix()}"
        else:
            try:
                display = p.relative_to(project_dir).as_posix()
            except ValueError:
                display = p.name
        out.append((p, display))
    return out


def shared_definition_files(books_root: Path) -> list[tuple[Path, str]]:
    """Fichiers de ``_shared/`` à analyser (styles et classes)."""
    shared_dir = books_root / "_shared"
    if not shared_dir.is_dir():
        return []
    files = sorted(shared_dir.glob("*.sty")) + sorted(shared_dir.glob("*.cls"))
    return [(p, f"_shared/{p.name}") for p in files if p.is_file()]


def scan_paths(files: list[tuple[Path, str]]) -> list[LatexCommand]:
    """Analyse une liste de fichiers ; une définition par (kind, name), la première gagne."""
    out: list[LatexCommand] = []
    seen: set[tuple[str, str]] = set()
    for path, display in files:
        for cmd in scan_file(path, display):
            key = (cmd.kind, cmd.name)
            if key in seen:
                continue
            seen.add(key)
            out.append(cmd)
    return out
