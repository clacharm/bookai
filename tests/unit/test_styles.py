"""Styles LaTeX en cascade : <collection>/styles/ lié dans chaque livre (specification_series.md § 14)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from bookai import consignes, series, series_bootstrap, series_layout, socle, styles


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _identity(d: Path) -> None:
    _git(d, "config", "user.email", "t@example.org")
    _git(d, "config", "user.name", "T")


@pytest.fixture
def root(tmp_path: Path) -> Path:
    r = tmp_path / "Mes_Livres"
    (r / "_shared").mkdir(parents=True)
    (r / "_shared" / "livre-commun.sty").write_text("% commun\n", encoding="utf-8")
    return r


@pytest.fixture
def langages(root: Path) -> Path:
    """langages/ : une collection de projets séparés, dont le dossier a un styles/."""
    (go,) = series_bootstrap.create_series(root, "Les langages informatiques", titles=["Go"], git=False)
    s = root / "les_langages_informatiques" / "styles"
    s.mkdir()
    (s / "langages-informatiques.sty").write_text("% collection\n", encoding="utf-8")
    (s / "README.md").write_text("Documentation, pas un style.\n", encoding="utf-8")
    return go


@pytest.fixture
def maths(root: Path) -> Path:
    """maths/ (collection mère, styles/) > algebre/ (sous-collection, styles/) > dépôt de 2 tomes."""
    (repo,) = series_bootstrap.create_series(
        root, "Algèbre", count=2, one_repo=True, parent="Mathématiques", parent_dir="maths", git=False
    )
    for folder, files in (
        (root / "maths" / "styles", {"maths.sty": "% mère\n", "notations.sty": "% mère\n"}),
        (root / "maths" / "algebre" / "styles", {"notations.sty": "% algèbre\n"}),
    ):
        folder.mkdir()
        for name, text in files.items():
            (folder / name).write_text(text, encoding="utf-8")
    return repo


# --- liens ----------------------------------------------------------------------------------


@pytest.mark.unit
def test_series_ajouter_links_collection_styles_next_to_the_main_file(root: Path, langages: Path) -> None:
    assert styles.ensure_links(root, langages) == ["langages-informatiques.sty"]
    erlang = series_bootstrap.add_volume(root, "Les langages informatiques", title="Erlang", git=False)
    link = erlang / "langages-informatiques.sty"
    assert os.readlink(link) == "../styles/langages-informatiques.sty"
    assert link.read_text(encoding="utf-8") == "% collection\n"
    assert not (erlang / "README.md").is_symlink()  # la documentation de styles/ n'est pas liée


@pytest.mark.unit
def test_series_new_links_styles_of_the_parent_collection(root: Path, maths: Path) -> None:
    (rep,) = series_bootstrap.create_series(
        root, "Analyse", count=1, parent="Mathématiques", parent_dir="maths", git=False
    )
    assert os.readlink(rep / "maths.sty") == "../../styles/maths.sty"


@pytest.mark.unit
def test_multi_volume_gets_links_in_each_tome_and_the_closest_level_wins(root: Path, maths: Path) -> None:
    changed = styles.ensure_links(root, maths)
    assert sorted(changed) == [f"tome-{i}/{n}" for i in (1, 2) for n in ("maths.sty", "notations.sty")]
    for tome in ("tome-1", "tome-2"):
        assert (maths / tome / "maths.sty").read_text(encoding="utf-8") == "% mère\n"
        assert (maths / tome / "notations.sty").read_text(encoding="utf-8") == "% algèbre\n"  # la plus proche
    assert styles.ensure_links(root, maths) == []  # idempotent
    tome3 = series_bootstrap.add_volume(root, "Algèbre", title="Anneaux", git=False)
    assert os.readlink(tome3 / "notations.sty") == "../../styles/notations.sty"


@pytest.mark.unit
def test_a_book_file_is_never_replaced_and_is_reported(root: Path, langages: Path) -> None:
    (langages / "langages-informatiques.sty").write_text("% propre au tome\n", encoding="utf-8")
    assert styles.ensure_links(root, langages) == []
    assert (langages / "langages-informatiques.sty").read_text(encoding="utf-8") == "% propre au tome\n"
    messages = [i.message for i in series.check_series(root)]
    assert any("fichier propre au livre" in m and "langages-informatiques.sty" in m for m in messages)


@pytest.mark.unit
def test_broken_link_is_redone_and_removed_style_unlinked(root: Path, langages: Path) -> None:
    (langages / "langages-informatiques.sty").symlink_to("../langages-informatiques.sty")  # ancien emplacement
    assert [i.state for i in styles.inspect(root, langages)] == [styles.STALE]
    assert styles.ensure_links(root, langages) == ["langages-informatiques.sty"]
    assert os.readlink(langages / "langages-informatiques.sty") == "../styles/langages-informatiques.sty"
    (root / "les_langages_informatiques" / "styles" / "langages-informatiques.sty").unlink()
    assert any("style retiré" in i.message for i in styles.check(root))
    assert styles.ensure_links(root, langages) == ["langages-informatiques.sty"]
    assert not (langages / "langages-informatiques.sty").is_symlink()


@pytest.mark.unit
def test_missing_link_is_reported_by_series_check(root: Path, langages: Path) -> None:
    (langages / "langages-informatiques.sty").unlink(missing_ok=True)
    (warning,) = [i for i in series.check_series(root) if "styles/" in i.message]
    assert warning.level == "avertissement" and "lien manquant" in warning.message


@pytest.mark.unit
def test_project_moved_into_a_collection_gets_and_commits_its_links(root: Path, langages: Path) -> None:
    stray = root / "c_tome"
    series_bootstrap._new_book(  # noqa: SLF001 — un tome créé hors de son dossier de série
        stray, "C", "Les langages informatiques", 2, "les_langages_informatiques", git=True
    )
    _identity(stray)
    (move,) = [m for m in series_layout.plan(root).moves if m.source == stray.resolve()]
    note = series_layout.move_project(move.source, move.target, move.series, busy=lambda _p: [])
    moved = move.target
    assert os.readlink(moved / "langages-informatiques.sty") == "../styles/langages-informatiques.sty"
    assert "commit" in note
    assert "langages-informatiques.sty" in _git(moved, "show", "--name-only", "--format=", "HEAD").splitlines()


# --- agents et socle ------------------------------------------------------------------------


@pytest.mark.unit
def test_agent_section_lists_inherited_styles(root: Path, maths: Path) -> None:
    section = consignes.agent_section(root, maths)
    assert section is not None and "## Styles hérités" in section
    assert "- `notations.sty` → `../styles/notations.sty` (sous-collection Algèbre)" in section
    assert "- `maths.sty` → `../../styles/maths.sty` (collection Mathématiques)" in section


@pytest.mark.unit
def test_socle_whitelists_and_commits_collection_styles(root: Path, maths: Path) -> None:
    old = "# >>> bookai : specs/ des dossiers de collection (généré, ne pas modifier)\n!/x/specs/\n# <<< bookai\n"
    (root / ".gitignore").write_text("/*\n!/.gitignore\n!/_shared/\n" + old, encoding="utf-8")
    _git(root, "init", "-q", "-b", "main")
    _identity(root)
    assert socle.write_collection_whitelist(root) is True
    text = (root / ".gitignore").read_text(encoding="utf-8")
    assert text.count("# >>> bookai") == 1 and "!/x/specs/" not in text  # l'ancien bloc est remplacé
    assert "!/maths/styles/" in text and "!/maths/algebre/styles/" in text
    result = socle.publish_collection_specs(root, "consignes et styles")
    assert result is not None and result.success, result
    committed = set(_git(root, "show", "--name-only", "--format=", "HEAD").splitlines())
    assert {"maths/styles/maths.sty", "maths/algebre/styles/notations.sty"} <= committed
    assert not any(p.startswith("maths/algebre/algebre/") for p in committed)


# --- palette de collection ------------------------------------------------------------------


@pytest.fixture
def palette(root: Path, langages: Path) -> Path:
    """langages/styles/livre-couleur.sty : la palette de la collection."""
    p = root / "les_langages_informatiques" / "styles" / "livre-couleur.sty"
    p.write_text("% palette de la collection\n", encoding="utf-8")
    return p


@pytest.mark.unit
def test_an_identical_copy_is_replaced_by_the_link(root: Path, langages: Path, palette: Path) -> None:
    (langages / "livre-couleur.sty").write_bytes(palette.read_bytes())
    assert any("copie identique" in i.message for i in styles.check(root))
    assert "livre-couleur.sty" in styles.ensure_links(root, langages)
    assert os.readlink(langages / "livre-couleur.sty") == "../styles/livre-couleur.sty"


@pytest.mark.unit
def test_a_different_palette_stays_and_is_reported(root: Path, langages: Path, palette: Path) -> None:
    own = (langages / "livre-couleur.sty").read_text(encoding="utf-8")  # copie du gabarit
    assert "livre-couleur.sty" not in styles.ensure_links(root, langages)
    assert (langages / "livre-couleur.sty").read_text(encoding="utf-8") == own
    assert any("fichier propre au livre" in i.message and "livre-couleur" in i.message for i in styles.check(root))


@pytest.mark.unit
def test_a_new_tome_takes_the_collection_palette(root: Path, langages: Path, palette: Path) -> None:
    erlang = series_bootstrap.add_volume(root, "Les langages informatiques", title="Erlang", git=False)
    assert os.readlink(erlang / "livre-couleur.sty") == "../styles/livre-couleur.sty"
    assert not (langages / "livre-couleur.sty").is_symlink()  # le tome existant garde la sienne


@pytest.mark.unit
def test_adding_a_tome_to_a_multi_volume_repo_keeps_other_palettes(root: Path, maths: Path) -> None:
    (root / "maths" / "styles" / "livre-couleur.sty").write_text("% palette mathématiques\n", encoding="utf-8")
    (maths / "tome-1" / "livre-couleur.sty").write_text("% palette propre au tome 1\n", encoding="utf-8")
    tome3 = series_bootstrap.add_volume(root, "Algèbre", title="Anneaux", git=False)
    assert os.readlink(tome3 / "livre-couleur.sty") == "../../../styles/livre-couleur.sty"  # collection mère
    assert (maths / "tome-1" / "livre-couleur.sty").read_text(encoding="utf-8") == "% palette propre au tome 1\n"
