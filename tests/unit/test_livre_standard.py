"""Tests L4 (v0.13) : template « livre standard » conforme a Mes_Livres."""

from __future__ import annotations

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
