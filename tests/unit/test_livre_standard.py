"""Tests L4 (v0.13) : template « livre standard » conforme a Mes_Livres."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest

from bookai.templates.livre_standard import generate_livre_standard

pytestmark = pytest.mark.unit


@pytest.fixture
def books_root(tmp_path: Path) -> Path:
    """Racine livres avec un _shared simulé (styles + modèles)."""
    shared = tmp_path / "_shared"
    shared.mkdir()
    (shared / "livre-commun.sty").write_text("% canonique partage\n", encoding="utf-8")
    (shared / "livre-couleur-template.sty").write_text("\\definecolor{colPrincipal}{HTML}{0F5C5C}\n", encoding="utf-8")
    (shared / "modele_suivi_redaction.md").write_text("# Suivi (modele partage)\n", encoding="utf-8")
    (shared / "modele_journal_sessions.md").write_text("# Journal (modele partage)\n", encoding="utf-8")
    (shared / "modele_registre_coherence.md").write_text("# Registre (modele partage)\n", encoding="utf-8")
    return tmp_path


def _create(books_root: Path, slug: str = "mon-livre") -> Path:
    root = books_root / slug
    root.mkdir()
    generate_livre_standard(root, {"name": "Mon Livre", "git_init": False})
    return root


def test_arborescence_complete(books_root: Path) -> None:
    root = _create(books_root)
    for d in ("chapitres", "figures", "annexes", "frontmatter", "backmatter", "specs", "build"):
        assert (root / d).is_dir(), f"dossier manquant : {d}"
    for f in ("book.toml", "livre.tex", "references.bib", "Makefile", ".gitignore", "README.md"):
        assert (root / f).is_file(), f"fichier manquant : {f}"


def test_styles_copies_depuis_shared(books_root: Path) -> None:
    root = _create(books_root)
    assert (root / "livre-commun.sty").read_text(encoding="utf-8") == "% canonique partage\n"
    # le template couleur est copie sous le nom livre-couleur.sty
    assert "colPrincipal" in (root / "livre-couleur.sty").read_text(encoding="utf-8")


def test_livre_tex_charge_les_styles_dans_le_bon_ordre(books_root: Path) -> None:
    root = _create(books_root)
    tex = (root / "livre.tex").read_text(encoding="utf-8")
    assert tex.index("livre-couleur") < tex.index("livre-commun")  # palette EN PREMIER
    assert "Mon Livre" in tex


def test_specs_noyau_complet_et_preremplies(books_root: Path) -> None:
    root = _create(books_root)
    specs = root / "specs"
    for f in (
        "spec-livre.md",
        "table-des-matieres-detaillee.md",
        "suivi-redaction.md",
        "journal-sessions.md",
        "registre-coherence.md",
    ):
        assert (specs / f).is_file(), f"spec manquante : {f}"
    # les modeles partages ont ete copies (pre-remplis)
    assert "modele partage" in (specs / "suivi-redaction.md").read_text(encoding="utf-8")
    assert "modele partage" in (specs / "journal-sessions.md").read_text(encoding="utf-8")
    assert "modele partage" in (specs / "registre-coherence.md").read_text(encoding="utf-8")


def test_spec_theme_est_vide(books_root: Path) -> None:
    """Exigence utilisateur : SEULE la spec du theme du livre est « vide »."""
    root = _create(books_root)
    theme = (root / "specs" / "spec-livre.md").read_text(encoding="utf-8")
    # squelette de sections sans contenu : aucune ligne de texte hors titres/citation
    body_lines = [
        line for line in theme.splitlines() if line.strip() and not line.startswith("#") and not line.startswith(">")
    ]
    assert body_lines == [], f"spec theme non vide : {body_lines}"
    assert "Thème" in theme  # mais les sections attendues sont la


def test_fallback_sans_shared(tmp_path: Path) -> None:
    """Sans _shared, le projet reste utilisable (fallbacks embarques)."""
    root = tmp_path / "seul"
    root.mkdir()
    generate_livre_standard(root, {"name": "Seul", "git_init": False})
    assert (root / "livre-commun.sty").is_file()
    assert "colPrincipal" in (root / "livre-couleur.sty").read_text(encoding="utf-8")
    assert (root / "specs" / "suivi-redaction.md").is_file()


def test_book_toml_main_racine(books_root: Path) -> None:
    root = _create(books_root)
    toml = (root / "book.toml").read_text(encoding="utf-8")
    assert 'main = "livre.tex"' in toml
    assert 'local_model = "qwen2.5:7b"' in toml


def test_gitignore_excludes_compiled_outputs(tmp_path: Path) -> None:
    """PDF (titrés, liseuse, livre.pdf) et EPUB ne doivent jamais être suivis par Git."""
    root = tmp_path / "Nouveau"
    generate_livre_standard(root, {"name": "Nouveau", "git_init": False})
    lines = (root / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "*.pdf" in lines
    assert "*.epub" in lines
    assert "/epub/" in lines


def test_gitignore_excludes_editor_and_tool_temporaries(tmp_path: Path) -> None:
    """Temporaires de synctex, biber, tcolorbox, Texpad, et latex-correct.toml (dérivé de book.toml)."""
    root = tmp_path / "Nouveau"
    generate_livre_standard(root, {"name": "Nouveau", "git_init": False})
    lines = (root / ".gitignore").read_text(encoding="utf-8").splitlines()
    for pattern in ("latex-correct.toml", "*.synctex(busy)", "*.bcf-SAVE-ERROR", "*.listing", ".texpadtmp/"):
        assert pattern in lines, pattern


def test_livre_tex_definit_la_bibliographie_generale(books_root: Path) -> None:
    """La commande est définie dans le livre : rien n'est demandé à livre-commun.sty."""
    tex = (_create(books_root) / "livre.tex").read_text(encoding="utf-8")
    definition = tex.index(r"\providecommand{\BibliographieGenerale}")
    assert definition < tex.index(r"\begin{document}") < tex.index("\\backmatter\n\\BibliographieGenerale\n")


@pytest.mark.slow
@pytest.mark.skipif(
    any(shutil.which(tool) is None for tool in ("latexmk", "biber", "pdftotext")), reason="LaTeX ou pdftotext absent"
)
@pytest.mark.parametrize("cited", [True, False])
def test_bibliographie_generale_reunit_les_sources_des_chapitres(tmp_path: Path, cited: bool) -> None:
    from bookai.compile_runner import run_latexmk

    shared = tmp_path / "_shared"
    shared.mkdir()
    (shared / "livre-commun.sty").write_text(
        "\\ProvidesPackage{livre-commun}\n\\RequirePackage[T1]{fontenc}\n\\RequirePackage[french]{babel}\n"
        "\\RequirePackage[backend=biber,refsection=chapter]{biblatex}\n\\RequirePackage{hyperref}\n",
        encoding="utf-8",
    )
    root = _create(tmp_path)
    if cited:
        (root / "references.bib").write_text(
            "".join(f"@book{{s{i},author={{Nom, A.}},title={{Ouvrage{i}}},date={{2001}}}}\n" for i in (1, 2, 3)),
            encoding="utf-8",
        )
        (root / "chapitres" / "chapitre-01.tex").write_text(
            "\\chapter{Un}\nTexte \\cite{s1}.\n\\chapter{Deux}\nTexte \\cite{s2}, \\cite{s1}.\n", encoding="utf-8"
        )
    result = run_latexmk(root / "livre.tex", "latexmk -pdf -interaction=nonstopmode")
    assert result.success, result.log_tail
    pdf = str(root / "livre.pdf")
    text = subprocess.run(["pdftotext", pdf, "-"], capture_output=True, text=True, check=True).stdout
    # Aucune liste par chapitre dans ce livre : chaque titre ne peut venir que de la liste finale.
    assert [text.count(f"Ouvrage{i}") for i in (1, 2, 3)] == ([1, 1, 0] if cited else [0, 0, 0])
