"""Tests de l'inventaire des commandes LaTeX du style (I8) et de ses routes."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from bookai.latex_commands import (
    project_definition_files,
    scan_paths,
    scan_text,
    shared_definition_files,
)
from bookai.web.server import create_app
from bookai.web.settings import WebSettings

STYLE = r"""
\ProvidesPackage{livre-commun}
\providecommand{\LivreAuteur}{Elias VOSS}
\renewcommand{\headrulewidth}{0.4pt}
\newcommand{\interne@truc}{x}

% ---------------------------------------------------------------------------
% Encadres pedagogiques
% ---------------------------------------------------------------------------
% Encadre bleu : point cle du chapitre.
\newtcolorbox{pointcle}[1][]{%
  colback=colClair!45,
}
\newtcolorbox[use counter=definitionctr,number within=chapter]{definition}[1]{%
  title={#1}
}
  \lstnewenvironment{pythoncode}[1][]{\lstset{style=python}}{}
\newtcblisting{shellcode}[1][]{listing only, #1}
\DeclareTCBListing{sortiecode}{ O{} }{listing only, #1}
\newtheorem{theoreme}{Théorème}

% ---------------------------------------------------------------------------
% Commandes utilitaires de mise en forme
% ---------------------------------------------------------------------------
\newcommand{\motcle}[1]{\textbf{#1}}
\newcommand\sigle[1]{\textsc{#1}}
% Titre de partie : numero puis texte.
% (deux arguments)
\newcommand{\LivrePartIntro}[2]{%
}
\newcommand{\note}[2][info]{\marginpar{#1 : #2}}
\NewDocumentCommand{\figref}{o m}{Fig.~\ref{#2}}
\NewDocumentEnvironment{exo}{m O{facile}}{}{}
\newenvironment{dialogue}{\begin{quote}}{\end{quote}}
"""


def _by_name(cmds, name):  # type: ignore[no-untyped-def]
    return next(c for c in cmds if c.name == name)


def test_scan_text_extracts_commands_and_environments() -> None:
    cmds = scan_text(STYLE, "_shared/livre-commun.sty")
    names = {(c.kind, c.name) for c in cmds}
    assert ("command", "motcle") in names
    assert ("command", "sigle") in names  # forme sans accolades
    assert ("environment", "pointcle") in names
    assert ("environment", "definition") in names  # optionnel tcolorbox initial ignoré
    assert ("environment", "pythoncode") in names
    # Environnements de code (contenu verbatim) : l'éditeur n'y contrôle pas les accolades.
    assert _by_name(cmds, "shellcode").definer == "newtcblisting"
    assert _by_name(cmds, "sortiecode").definer == "DeclareTCBListing"
    assert _by_name(cmds, "pythoncode").definer == "lstnewenvironment"
    assert ("environment", "theoreme") in names
    assert ("environment", "dialogue") in names
    assert ("command", "LivreAuteur") in names
    # Exclusions : \renewcommand et noms internes avec @
    assert "headrulewidth" not in {c.name for c in cmds}
    assert "interne@truc" not in {c.name for c in cmds}


def test_scan_text_arguments_and_snippets() -> None:
    cmds = scan_text(STYLE, "f.sty")
    motcle = _by_name(cmds, "motcle")
    assert (motcle.nargs, motcle.optional) == (1, None)
    assert motcle.snippet == "\\motcle{}"
    assert motcle.usage == "\\motcle{…}"

    pointcle = _by_name(cmds, "pointcle")
    assert (pointcle.nargs, pointcle.optional) == (0, "")
    assert pointcle.snippet == "\\begin{pointcle}[]\n  \n\\end{pointcle}"

    definition = _by_name(cmds, "definition")
    assert (definition.nargs, definition.optional) == (1, None)

    note = _by_name(cmds, "note")
    assert (note.nargs, note.optional) == (1, "info")
    assert note.snippet == "\\note[]{}"

    part = _by_name(cmds, "LivrePartIntro")
    assert part.nargs == 2
    assert part.snippet == "\\LivrePartIntro{}{}"

    # xparse
    figref = _by_name(cmds, "figref")
    assert (figref.nargs, figref.optional) == (1, "")
    exo = _by_name(cmds, "exo")
    assert (exo.nargs, exo.optional) == (1, "facile")

    theoreme = _by_name(cmds, "theoreme")
    assert theoreme.optional == ""


def test_scan_text_sections_doc_and_lines() -> None:
    cmds = scan_text(STYLE, "f.sty")
    pointcle = _by_name(cmds, "pointcle")
    assert pointcle.section == "Encadres pedagogiques"
    assert pointcle.doc == "Encadre bleu : point cle du chapitre."
    assert pointcle.line == 11

    motcle = _by_name(cmds, "motcle")
    assert motcle.section == "Commandes utilitaires de mise en forme"
    assert motcle.doc == ""  # pas de commentaire juste au-dessus

    part = _by_name(cmds, "LivrePartIntro")
    assert part.doc == "Titre de partie : numero puis texte. (deux arguments)"

    auteur = _by_name(cmds, "LivreAuteur")
    assert auteur.section == ""
    assert auteur.definer == "providecommand"


def _books(tmp_path: Path) -> tuple[Path, Path]:
    shared = tmp_path / "_shared"
    shared.mkdir()
    (shared / "livre-commun.sty").write_text(STYLE, encoding="utf-8")
    (shared / "livre-autre.sty").write_text("\\newcommand{\\autre}[1]{#1}\n", encoding="utf-8")
    proj = tmp_path / "monlivre"
    proj.mkdir()
    (proj / "book.toml").write_text(
        '[project]\nname = "monlivre"\ntype = "single-book"\n\n[latex]\nmain = "livre.tex"\n',
        encoding="utf-8",
    )
    (proj / "livre.tex").write_text(
        "\\documentclass{book}\n\\usepackage{livre-commun}\n"
        "% Monnaie\n\\newcommand{\\euro}{\\texteuro}\n\\begin{document}\\end{document}\n",
        encoding="utf-8",
    )
    (proj / "livre-couleur.sty").write_text(
        "\\definecolor{colPrincipal}{HTML}{112233}\n\\newcommand{\\motcle}[1]{\\emph{#1}}\n",
        encoding="utf-8",
    )
    # Lien symbolique vers le style partagé, comme dans Mes_Livres
    (proj / "livre-commun.sty").symlink_to(Path("..") / "_shared" / "livre-commun.sty")
    return tmp_path, proj


def test_project_definition_files_dedupes_symlink_and_filters_shared(tmp_path: Path) -> None:
    root, proj = _books(tmp_path)
    files = project_definition_files(proj, root)
    displays = [d for _, d in files]
    # Le lien symbolique est affiché comme le fichier _shared, une seule fois ;
    # livre-autre.sty n'est pas chargé par le livre → absent.
    assert displays == ["_shared/livre-commun.sty", "livre-couleur.sty", "livre.tex"]


def test_project_definition_files_falls_back_to_all_shared(tmp_path: Path) -> None:
    root, proj = _books(tmp_path)
    (proj / "livre-commun.sty").unlink()
    (proj / "livre.tex").write_text("\\documentclass{book}\n", encoding="utf-8")
    displays = [d for _, d in project_definition_files(proj, root)]
    assert "_shared/livre-autre.sty" in displays
    assert "_shared/livre-commun.sty" in displays


def test_scan_paths_first_definition_wins(tmp_path: Path) -> None:
    root, proj = _books(tmp_path)
    cmds = scan_paths(project_definition_files(proj, root))
    motcle = [c for c in cmds if c.name == "motcle"]
    assert len(motcle) == 1
    assert motcle[0].file == "_shared/livre-commun.sty"
    euro = _by_name(cmds, "euro")
    assert euro.file == "livre.tex"
    assert euro.doc == "Monnaie"


def test_shared_definition_files(tmp_path: Path) -> None:
    root, _ = _books(tmp_path)
    assert [d for _, d in shared_definition_files(root)] == [
        "_shared/livre-autre.sty",
        "_shared/livre-commun.sty",
    ]
    assert shared_definition_files(tmp_path / "nulle-part") == []


def test_api_project_latex_commands(tmp_path: Path) -> None:
    root, _ = _books(tmp_path)
    client = TestClient(create_app(WebSettings(books_root=root)))
    r = client.get("/api/projects/monlivre/latex-commands")
    assert r.status_code == 200
    body = r.json()
    assert body["files"] == ["_shared/livre-commun.sty", "livre-couleur.sty", "livre.tex"]
    by_name = {c["name"]: c for c in body["commands"]}
    assert by_name["motcle"]["snippet"] == "\\motcle{}"
    assert by_name["pointcle"]["kind"] == "environment"
    assert by_name["pointcle"]["usage"] == "\\begin{pointcle}[…] … \\end{pointcle}"
    assert by_name["euro"]["file"] == "livre.tex"

    assert client.get("/api/projects/inconnu/latex-commands").status_code == 404


def test_api_shared_latex_commands(tmp_path: Path) -> None:
    root, _ = _books(tmp_path)
    client = TestClient(create_app(WebSettings(books_root=root)))
    r = client.get("/api/shared/latex-commands")
    assert r.status_code == 200
    names = {c["name"] for c in r.json()["commands"]}
    assert {"autre", "motcle", "pointcle"} <= names

    empty = TestClient(create_app(WebSettings(books_root=tmp_path / "vide")))
    assert empty.get("/api/shared/latex-commands").json() == {"files": [], "commands": []}
