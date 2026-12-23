"""Template « Livre standard (convention Mes_Livres) ».

L4 (v0.13). Reproduit la structure réelle des livres de ``~/Mes_Livres``
(observée sur capteur_iot & co), différente de la structure « spec » des
autres templates :

- plate : ``livre.tex`` à la racine, ``chapitres/``, ``figures/``,
  ``annexes/``, ``frontmatter/``, ``backmatter/``, ``specs/`` ;
- styles : ``livre-commun.sty`` (canonique) en LIEN SYMBOLIQUE vers
  ``_shared`` quand il existe — les corrections du style se propagent à
  tous les livres d'un geste — et ``livre-couleur.sty`` (palette 9
  slots, personnalisable par livre) en copie (sinon fallback minimal
  embarqué) ;
- specs : noyau imposé pré-rempli depuis les modèles ``_shared``
  (suivi-redaction, journal-sessions, registre-coherence) ; la
  table des matières est un squelette ; **seule la spec du thème du
  livre (spec-livre.md) est laissée vide** — c'est à l'auteur de la
  remplir, c'est le point de départ du livre.
"""

from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

LIVRE_TEX = r"""\documentclass[a4paper,11pt,twoside,openright]{book}

\usepackage{livre-couleur}   % palette du livre (9 slots col*)
\usepackage{livre-commun}    % style commun
\setlength{\headheight}{33.1pt}
\addbibresource{references.bib}

\hypersetup{colorlinks=true}

% === Bibliographie générale ===
% livre-commun donne à chaque chapitre ses propres sources (refsection=chapter) : un
% \printbibliography final n'en verrait aucune. On retient donc chaque clé citée, puis
% \BibliographieGenerale les reprend toutes. Un style de série peut fournir la sienne.
\newcommand{\LivreClesCitees}{}
\AtEveryCitekey{%
  \xifinlistcs{\thefield{entrykey}}{LivreClesCitees}{}{\listxadd{\LivreClesCitees}{\thefield{entrykey}}}}
\AtBeginDocument{\providecommand{\BibliographieGenerale}{%
  \newrefsection
  \forlistloop{\nocite}{\LivreClesCitees}%
  \printbibliography[heading=bibintoc]}}

% === Compilation sélective ===
% \includeonly{chapitres/chapitre-01}

\title{{{name}}}
\author{}
\date{\today}

\begin{document}

\frontmatter
\maketitle
\tableofcontents

\mainmatter

\include{chapitres/chapitre-01}

\backmatter
\BibliographieGenerale

\end{document}
"""

CHAPITRE_01 = r"""\chapter{Introduction}
\label{ch:introduction}

% TODO : premier chapitre du livre.
"""

MAKEFILE = """\
LATEXMK=latexmk
TARGET=livre.tex

all:
\t$(LATEXMK) -pdf -interaction=nonstopmode -file-line-error $(TARGET)

clean:
\t$(LATEXMK) -c $(TARGET)

distclean:
\t$(LATEXMK) -C $(TARGET)
"""

# Spec du thème : volontairement quasi vide (juste les sections attendues).
SPEC_LIVRE_VIDE = """\
# Spécification du livre

> À remplir : c'est le document fondateur du livre (thème, cadrage, promesse).

## Thème et objet du livre

## Public visé et niveau

## Promesse / ce que le lecteur saura faire

## Limites (ce que le livre ne couvre pas)

## Ton et angle d'écriture
"""

TDM_SQUELETTE = """\
# Table des matières détaillée

> Une entrée par chapitre : titre, objectif, sections prévues.

## Partie 1

### Chapitre 1 — Introduction
Objectif :
Sections prévues :
"""

# Fallbacks si _shared est absent (versions minimales des modèles).
FALLBACK_SUIVI = "# Suivi de rédaction\n\n| Chapitre | État | Notes |\n|---|---|---|\n| 1 | à écrire | |\n"
FALLBACK_JOURNAL = "# Journal des sessions\n\n## {date}\n\n- Création du projet.\n"
FALLBACK_REGISTRE = "# Registre de cohérence\n\n- Notations :\n- Termes imposés :\n- Décisions :\n"

FALLBACK_COULEUR = r"""\NeedsTeXFormat{LaTeX2e}
\ProvidesPackage{livre-couleur}[bookai palette par defaut]
\PassOptionsToPackage{table,dvipsnames}{xcolor}
\RequirePackage{xcolor}

\definecolor{colPrincipal}{HTML}{1F4E79}
\definecolor{colClair}{HTML}{DCE9F5}
\definecolor{colMoyen}{HTML}{3D7AB5}
\definecolor{colGrisFonce}{HTML}{2C3E50}
\definecolor{colGrisClair}{HTML}{ECF0F1}
\definecolor{colAccent}{HTML}{D97706}
\definecolor{colRouge}{HTML}{C0392B}
\definecolor{colVert}{HTML}{16A34A}
\definecolor{colViolet}{HTML}{7C3AED}

\endinput
"""


def _copy_or_fallback(src: Path, dest: Path, fallback: str) -> str:
    """Copie ``src`` vers ``dest`` ; à défaut écrit le fallback. Retourne la source."""
    if src.is_file():
        shutil.copyfile(src, dest)
        return "shared"
    dest.write_text(fallback, encoding="utf-8")
    return "fallback"


def _symlink_or_fallback(src: Path, dest: Path, fallback: str) -> str:
    """Lien symbolique relatif ``dest -> src`` ; à défaut écrit le fallback.

    Utilisé pour les fichiers CANONIQUES partagés (livre-commun.sty) : tous
    les livres pointent vers la même source, une correction du style se
    propage d'un geste. Les fichiers destinés à être personnalisés par
    livre (livre-couleur.sty) restent des copies.
    """
    if src.is_file():
        rel = os.path.relpath(src, dest.parent)
        if dest.is_symlink() or dest.exists():
            dest.unlink()
        dest.symlink_to(rel)
        return "symlink"
    dest.write_text(fallback, encoding="utf-8")
    return "fallback"


def find_shared(root: Path) -> Path:
    """``_shared`` du premier dossier parent qui en a un (livre rangé dans un dossier de série,
    dans ``Pedagogie/<niveau>/<diplôme>``…) ; à défaut ``root.parent / "_shared"``."""
    for ancestor in root.absolute().parents:
        if (ancestor / "_shared").is_dir():
            return ancestor / "_shared"
    return root.parent / "_shared"


def generate_livre_standard(root: Path, params: dict[str, Any]) -> None:
    """Crée un livre conforme à la convention Mes_Livres."""
    from bookai.templates.registry import GITIGNORE, _git_init

    name = params.get("name") or root.name
    language = params.get("language", "fr")
    shared = find_shared(root)

    # --- Arborescence plate ---
    for d in ("chapitres", "figures", "annexes", "frontmatter", "backmatter", "specs", "build"):
        (root / d).mkdir(parents=True, exist_ok=True)
    (root / "figures" / ".gitkeep").touch(exist_ok=True)

    # --- book.toml (main = livre.tex, racine) ---
    (root / "book.toml").write_text(
        f"""[project]
name = "{name}"
type = "single-book"
language = "{language}"
author = ""

[structure]
mode = "mono-volume"

[formats]
primary = "latex"
exports = ["pdf"]

[latex]
main = "livre.tex"
compiler = "latexmk"
command = "latexmk -pdf -interaction=nonstopmode"

[git]
require_clean_before_ai_changes = true
main_branch = "main"

[ai.llm]
default = "local"
local_backend = "ollama"
local_model = "qwen2.5:7b"
remote_enabled = false

[correction]
default_providers = ["languagetool"]
mode = "orthographe"
interactive = true
""",
        encoding="utf-8",
    )
    (root / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    (root / "README.md").write_text(f"# {name}\n\nLivre créé via bookai (convention Mes_Livres).\n", encoding="utf-8")
    (root / "Makefile").write_text(MAKEFILE, encoding="utf-8")

    # --- Sources LaTeX ---
    (root / "livre.tex").write_text(LIVRE_TEX.replace("{name}", name), encoding="utf-8")
    (root / "chapitres" / "chapitre-01.tex").write_text(CHAPITRE_01, encoding="utf-8")
    (root / "references.bib").write_text(f"% Bibliographie de « {name} »\n", encoding="utf-8")

    # --- Styles : canonique (symlink) + palette (copie, depuis _shared) ---
    src_commun = _symlink_or_fallback(
        shared / "livre-commun.sty",
        root / "livre-commun.sty",
        "% fallback minimal : recuperer le livre-commun.sty canonique depuis _shared\n"
        "\\NeedsTeXFormat{LaTeX2e}\n\\ProvidesPackage{livre-commun}[bookai fallback]\n"
        "\\PackageWarningNoLine{livre-commun}{FALLBACK minimal : le livre n'a pas le style commun. "
        "Remplacer ce fichier par un lien vers _shared/livre-commun.sty}\n"
        "\\RequirePackage[utf8]{inputenc}\\RequirePackage[T1]{fontenc}\n"
        "\\RequirePackage[french]{babel}\\RequirePackage{graphicx}\n"
        "\\RequirePackage[backend=biber]{biblatex}\\RequirePackage{hyperref}\n"
        "\\newcommand{\\LivreSetupPDF}[1]{}\n\\endinput\n",
    )
    src_couleur = _copy_or_fallback(
        shared / "livre-couleur-template.sty",
        root / "livre-couleur.sty",
        FALLBACK_COULEUR,
    )
    if src_commun == "fallback":
        logger.warning(
            "livre-commun.sty : %s introuvable, fallback minimal ecrit dans %s "
            "(le livre n'aura pas le style commun ; creer le livre dans Mes_Livres/ "
            "ou remplacer par un lien vers _shared)",
            shared / "livre-commun.sty",
            root,
        )
    logger.info("Styles copies : commun=%s, couleur=%s", src_commun, src_couleur)

    # --- Specs : noyau impose ---
    specs = root / "specs"
    # Seule la spec du theme reste a remplir (squelette quasi vide voulu).
    (specs / "spec-livre.md").write_text(SPEC_LIVRE_VIDE, encoding="utf-8")
    (specs / "table-des-matieres-detaillee.md").write_text(TDM_SQUELETTE, encoding="utf-8")
    _copy_or_fallback(shared / "modele_suivi_redaction.md", specs / "suivi-redaction.md", FALLBACK_SUIVI)
    _copy_or_fallback(shared / "modele_journal_sessions.md", specs / "journal-sessions.md", FALLBACK_JOURNAL)
    _copy_or_fallback(shared / "modele_registre_coherence.md", specs / "registre-coherence.md", FALLBACK_REGISTRE)

    if params.get("git_init", True):
        _git_init(root)
