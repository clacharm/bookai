"""Registre des templates de projet bookai.

Chaque template definit :
- son metadata (id, name, description)
- ses parametres configurables (nom, type, default)
- une fonction `generate(root, params)` qui cree le projet sur disque
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal

from bookai.templates.tree import PROJECT_DIRS

GITIGNORE = """\
# LaTeX
*.aux
*.log
*.toc
*.out
*.bbl
*.bcf
*.blg
*.fdb_latexmk
*.fls
*.run.xml
*.synctex.gz
*.synctex(busy)
*.bcf-SAVE-ERROR
*.listing
*.idx
*.ilg
*.ind

# Build / exports
build/
exports/
# EPUB générés par `bookai export epub`
/epub/
*.epub

# macOS / IDE
.DS_Store
.vscode/
.idea/
.texpadtmp/

# bookai / latex-correct
.latex-correct/
# dérivé de book.toml par `bookai sync-config`
latex-correct.toml
__chapter_preview_*
__ereader_*
__variant_*

# PDF compilés (reconstruits par latexmk) : titrés, liseuse, livre.pdf
*.pdf
"""

MAIN_TEX_SIMPLE = r"""\documentclass[a4paper,11pt]{article}

\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage[french]{babel}
\usepackage{lmodern}
\usepackage{microtype}

\title{{{name}}}
\author{}
\date{\today}

\begin{document}

\maketitle

\section{Introduction}

% TODO : ecrire l'introduction de votre livre ici.

\end{document}
"""

# Squelette plus riche pour un livre type cours
MAIN_TEX_BOOK = r"""\documentclass[a4paper,11pt,twoside,openright]{book}

\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage[french]{babel}
\usepackage{lmodern}
\usepackage{microtype}
\usepackage{graphicx}
\usepackage{amsmath,amssymb}
\usepackage{hyperref}

\title{{{name}}}
\author{}
\date{\today}

\begin{document}

\frontmatter
\maketitle
\tableofcontents

\mainmatter

\chapter{Introduction}
% TODO : votre premier chapitre.

\backmatter

\end{document}
"""

# Squelette pour tome d'une collection (utilise \input)
TOME_MAIN_TEX = r"""\documentclass[a4paper,11pt,twoside,openright]{book}

\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage[french]{babel}
\usepackage{lmodern}

\title{{{tome_name}}}
\author{}
\date{\today}

\begin{document}

\frontmatter
\maketitle
\tableofcontents

\mainmatter

\input{chapitres/chapitre-01}

\backmatter

\end{document}
"""

CHAPTER_SKELETON = r"""\chapter{Titre du chapitre}

% TODO
"""


@dataclass(frozen=True)
class TemplateParam:
    """Definition d'un parametre configurable d'un template."""

    name: str
    label: str
    type: Literal["string", "int", "bool", "select"]
    default: Any
    description: str = ""
    # Pour type=select : liste des choix
    choices: list[str] = field(default_factory=list)
    # Pour type=int : bornes
    min_value: int | None = None
    max_value: int | None = None


@dataclass(frozen=True)
class Template:
    """Un template de projet bookai."""

    id: str
    name: str
    description: str
    params: list[TemplateParam]
    generate: Callable[[Path, dict[str, Any]], None]


def _common_files(
    root: Path,
    name: str,
    type_: str,
    mode: str,
    language: str,
    main: str,
    volumes: list[str] | None = None,
) -> None:
    """Cree book.toml, .gitignore et README a la racine du projet."""
    volumes_toml = ""
    if volumes:
        vols = ", ".join(f'{{ dir = "{v}", volume = {i} }}' for i, v in enumerate(volumes, start=1))
        volumes_toml = f"volumes = [{vols}]\n"

    book_toml_content = f"""[project]
name = "{name}"
type = "{type_}"
language = "{language}"
author = ""

[structure]
mode = "{mode}"
{volumes_toml}
[formats]
primary = "latex"
exports = ["pdf"]

[latex]
main = "{main}"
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
"""
    (root / "book.toml").write_text(book_toml_content, encoding="utf-8")
    (root / ".gitignore").write_text(GITIGNORE, encoding="utf-8")
    (root / "README.md").write_text(f"# {name}\n\nProjet créé via bookai.\n", encoding="utf-8")


def _make_dirs(root: Path) -> None:
    """Cree les sous-repertoires standard d'un projet bookai."""
    for d in PROJECT_DIRS:
        (root / d).mkdir(parents=True, exist_ok=True)
        (root / d / ".gitkeep").touch(exist_ok=True)


def _git_init(root: Path) -> None:
    """Dépôt du projet : git init (branche main) + premier commit (silencieux si échec).

    Sans identité git configurée, le commit échoue : le dépôt reste initialisé, vide.
    """
    try:
        from bookai import gitops

        gitops.init_with_commit(root, f"Création du projet {root.name} (bookai)")
    except Exception:  # noqa: BLE001
        pass


def generate_mono_livre(root: Path, params: dict[str, Any]) -> None:
    """Template : livre simple, un fichier main.tex."""
    name = params.get("name", root.name)
    language = params.get("language", "fr")
    _make_dirs(root)
    _common_files(root, name, "single-book", "mono-volume", language, "sources/main.tex")
    main_tex = root / "sources" / "main.tex"
    main_tex.parent.mkdir(parents=True, exist_ok=True)
    main_tex.write_text(MAIN_TEX_SIMPLE.replace("{name}", name), encoding="utf-8")
    if params.get("git_init", True):
        _git_init(root)


def generate_livre_complet(root: Path, params: dict[str, Any]) -> None:
    """Template : livre complet avec frontmatter / mainmatter / backmatter."""
    name = params.get("name", root.name)
    language = params.get("language", "fr")
    _make_dirs(root)
    _common_files(root, name, "single-book", "mono-volume", language, "sources/main.tex")
    main_tex = root / "sources" / "main.tex"
    main_tex.parent.mkdir(parents=True, exist_ok=True)
    main_tex.write_text(MAIN_TEX_BOOK.replace("{name}", name), encoding="utf-8")
    (root / "sources" / "chapitres").mkdir(parents=True, exist_ok=True)
    if params.get("git_init", True):
        _git_init(root)


def generate_collection(root: Path, params: dict[str, Any]) -> None:
    """Template : collection multi-tomes (n tomes)."""
    name = params.get("name", root.name)
    language = params.get("language", "fr")
    n_tomes = int(params.get("n_tomes", 3))
    n_tomes = max(2, min(20, n_tomes))

    volumes = [f"tome-{i + 1}" for i in range(n_tomes)]
    _make_dirs(root)
    _common_files(
        root,
        name,
        "collection",
        "multi-volume",
        language,
        main="tome-1/livre.tex",
        volumes=volumes,
    )
    for vol in volumes:
        vdir = root / vol
        for sub in ("chapitres", "figures", "frontmatter", "backmatter", "annexes"):
            (vdir / sub).mkdir(parents=True, exist_ok=True)
            (vdir / sub / ".gitkeep").touch(exist_ok=True)
        livre = vdir / "livre.tex"
        livre.write_text(TOME_MAIN_TEX.replace("{tome_name}", f"{name} — {vol}"), encoding="utf-8")
        ch1 = vdir / "chapitres" / "chapitre-01.tex"
        ch1.write_text(CHAPTER_SKELETON, encoding="utf-8")
    if params.get("git_init", True):
        _git_init(root)


def generate_fascicule_pedago(root: Path, params: dict[str, Any]) -> None:
    """Template : fascicule pedagogique (CM + TD + TP)."""
    name = params.get("name", root.name)
    language = params.get("language", "fr")
    _make_dirs(root)
    _common_files(root, name, "single-book", "mono-volume", language, "main.tex")
    for sub in ("cm", "td", "tp"):
        (root / sub).mkdir(parents=True, exist_ok=True)
        (root / sub / ".gitkeep").touch(exist_ok=True)
    main_tex = root / "main.tex"
    main_tex.write_text(MAIN_TEX_BOOK.replace("{name}", name), encoding="utf-8")
    if params.get("git_init", True):
        _git_init(root)


def generate_vide(root: Path, params: dict[str, Any]) -> None:
    """Template : minimal, juste book.toml et README."""
    name = params.get("name", root.name)
    language = params.get("language", "fr")
    _common_files(root, name, "single-book", "mono-volume", language, "main.tex")
    if params.get("git_init", True):
        _git_init(root)


_COMMON_PARAMS = [
    TemplateParam(
        name="name",
        label="Nom du projet",
        type="string",
        default="",
        description="Nom complet, affiche dans book.toml",
    ),
    TemplateParam(name="language", label="Langue", type="select", default="fr", choices=["fr", "en"]),
    TemplateParam(name="git_init", label="Initialiser Git", type="bool", default=True),
    TemplateParam(
        name="create_remote",
        label="Créer le dépôt distant",
        type="bool",
        default=True,
        description="selon les Réglages Git (ex. dépôt privé clacharm/livre-<slug> sur GitHub), puis pousser",
    ),
]


def _generate_livre_standard(root: Path, params: dict[str, Any]) -> None:
    """Indirection lazy pour eviter l'import circulaire avec livre_standard."""
    from bookai.templates.livre_standard import generate_livre_standard

    generate_livre_standard(root, params)


TEMPLATES: dict[str, Template] = {
    "livre-standard": Template(
        id="livre-standard",
        name="Livre standard (recommandé)",
        description=(
            "Convention Mes_Livres : livre.tex + chapitres/, styles livre-commun/"
            "livre-couleur copiés depuis _shared, specs/ pré-remplies (seule la "
            "spec du thème reste à écrire)."
        ),
        params=_COMMON_PARAMS,
        generate=_generate_livre_standard,
    ),
    "mono-livre": Template(
        id="mono-livre",
        name="Mono-livre",
        description="Un seul fichier main.tex avec un squelette LaTeX simple. Idéal pour démarrer rapidement.",
        params=_COMMON_PARAMS,
        generate=generate_mono_livre,
    ),
    "livre-complet": Template(
        id="livre-complet",
        name="Livre complet",
        description="Livre avec \\frontmatter, \\mainmatter, \\backmatter, table des matières, et préambule riche.",
        params=_COMMON_PARAMS,
        generate=generate_livre_complet,
    ),
    "collection": Template(
        id="collection",
        name="Collection multi-tomes",
        description="N tomes (tome-1, tome-2, ...) avec chacun chapitres/, figures/, frontmatter/, etc.",
        params=[
            *_COMMON_PARAMS,
            TemplateParam(
                name="n_tomes",
                label="Nombre de tomes",
                type="int",
                default=3,
                min_value=2,
                max_value=20,
            ),
        ],
        generate=generate_collection,
    ),
    "fascicule-pedago": Template(
        id="fascicule-pedago",
        name="Fascicule pédagogique",
        description="Livre + sous-dossiers cm/, td/, tp/ pour matériel de cours.",
        params=_COMMON_PARAMS,
        generate=generate_fascicule_pedago,
    ),
    "vide": Template(
        id="vide",
        name="Vide",
        description="Juste book.toml + README. Pour structurer manuellement.",
        params=_COMMON_PARAMS,
        generate=generate_vide,
    ),
}
