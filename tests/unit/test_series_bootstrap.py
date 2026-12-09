"""Création d'une série et ajout d'un tome (bookai series new / ajouter)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from bookai import series, series_bootstrap, series_layout
from bookai.config import load_book_toml
from bookai.errors import BookaiError


@pytest.fixture
def root(tmp_path: Path) -> Path:
    r = tmp_path / "Mes_Livres"
    shared = r / "_shared"
    shared.mkdir(parents=True)
    (shared / "livre-commun.sty").write_text("% commun\n", encoding="utf-8")
    (shared / "livre-couleur-template.sty").write_text("% couleur\n", encoding="utf-8")
    return r


def _log(d: Path) -> str:
    return subprocess.run(["git", "log", "--oneline"], cwd=d, capture_output=True, text=True, check=False).stdout


@pytest.mark.unit
def test_new_series_creates_one_repo_per_volume(root: Path) -> None:
    created = series_bootstrap.create_series(
        root, "Fondements de l'informatique", titles=["Complétude", "Typage"], series_dir="fondements"
    )
    assert [p.relative_to(root).as_posix() for p in created] == ["fondements/completude", "fondements/typage"]
    for rank, d in enumerate(created, start=1):
        cfg = load_book_toml(d / "book.toml")
        assert (cfg.library.collection, cfg.library.volume, cfg.library.series_dir) == (
            "Fondements de l'informatique",
            rank,
            "fondements",
        )
        assert os.readlink(d / "livre-commun.sty") == "../../_shared/livre-commun.sty"
        assert (d / "livre-commun.sty").read_text(encoding="utf-8") == "% commun\n"
        assert (d / ".git").is_dir()
    assert "\\title{{Typage}}" in (created[1] / "livre.tex").read_text(encoding="utf-8")
    assert (root / "fondements" / series_layout.MARKER).is_file()
    assert series_layout.plan(root).moves == []
    assert series.check_series(root) == []


@pytest.mark.unit
def test_new_series_without_titles_numbers_the_folders(root: Path) -> None:
    created = series_bootstrap.create_series(root, "Penser l'IA en matériel", count=2, git=False)
    assert [p.relative_to(root).as_posix() for p in created] == [
        "penser_l_ia_en_materiel/penser_l_ia_en_materiel_tome1",
        "penser_l_ia_en_materiel/penser_l_ia_en_materiel_tome2",
    ]
    assert not (created[0] / ".git").exists()


@pytest.mark.unit
def test_new_series_in_a_group_folder(root: Path) -> None:
    created = series_bootstrap.create_series(root, "Robotique", titles=["Bases"], group="Pedagogie/BUT/GEII", git=False)
    assert created[0].relative_to(root).as_posix() == "Pedagogie/BUT/GEII/robotique/bases"
    assert os.readlink(created[0] / "livre-commun.sty") == "../../../../../_shared/livre-commun.sty"


@pytest.mark.unit
def test_new_series_in_one_multi_volume_repo(root: Path) -> None:
    created = series_bootstrap.create_series(
        root, "Transmission numérique", titles=["Les fondamentaux", "Approfondissement"], one_repo=True
    )
    assert [p.relative_to(root).as_posix() for p in created] == ["transmission_numerique/transmission_numerique"]
    repo = created[0]
    cfg = load_book_toml(repo / "book.toml")
    assert cfg.structure.mode == "multi-volume"
    assert [(v.dir, v.volume) for v in cfg.structure.volumes] == [("tome-1", 1), ("tome-2", 2)]
    assert cfg.library.collection == "Transmission numérique"
    assert cfg.latex.main == "tome-1/livre.tex"
    assert not (repo / "tome-1" / "book.toml").exists()
    assert os.readlink(repo / "tome-2" / "livre-commun.sty") == "../../../_shared/livre-commun.sty"
    assert "\\title{{Approfondissement}}" in (repo / "tome-2" / "livre.tex").read_text(encoding="utf-8")
    assert _log(repo).strip()
    assert series_layout.plan(root).moves == []


@pytest.mark.unit
def test_one_repo_needs_two_volumes(root: Path) -> None:
    with pytest.raises(BookaiError, match="2 tomes"):
        series_bootstrap.create_series(root, "Solo", titles=["Un"], one_repo=True, git=False)


@pytest.mark.unit
def test_new_series_refuses_an_existing_series(root: Path) -> None:
    series_bootstrap.create_series(root, "Sécurité", titles=["Cyber"], git=False)
    with pytest.raises(BookaiError, match="existe déjà"):
        series_bootstrap.create_series(root, "Sécurité", titles=["Autre"], git=False)


@pytest.mark.unit
def test_add_volume_takes_the_next_rank_and_the_series_folder(root: Path) -> None:
    series_bootstrap.create_series(root, "Fondements", titles=["Un", "Deux"], series_dir="fond", git=False)
    added = series_bootstrap.add_volume(root, "Fondements", title="Trois", git=False)
    assert added.relative_to(root).as_posix() == "fond/trois"
    cfg = load_book_toml(added / "book.toml")
    assert (cfg.library.volume, cfg.library.series_dir) == (3, "fond")


@pytest.mark.unit
def test_add_volume_to_an_unknown_series_fails(root: Path) -> None:
    with pytest.raises(BookaiError, match="inconnue"):
        series_bootstrap.add_volume(root, "Nulle part", git=False)


@pytest.mark.unit
def test_add_volume_to_a_one_repo_series_adds_a_tome_folder(root: Path) -> None:
    (repo,) = series_bootstrap.create_series(
        root, "Linux et les systèmes libres", titles=["Origines", "Noyau"], one_repo=True
    )
    toml = repo / "book.toml"
    toml.write_text("# Un tome est ajouté ici quand son répertoire est créé.\n" + toml.read_text(encoding="utf-8"))
    head = _log(repo)
    added = series_bootstrap.add_volume(root, "Linux et les systèmes libres", title="Distributions")
    assert added == repo / "tome-3-distributions"
    cfg = load_book_toml(toml)
    assert [(v.dir, v.volume) for v in cfg.structure.volumes][-1] == ("tome-3-distributions", 3)
    assert toml.read_text(encoding="utf-8").startswith("# Un tome est ajouté ici")
    assert not (added / "book.toml").exists() and (added / "livre.tex").is_file()
    assert os.readlink(added / "livre-commun.sty") == "../../../_shared/livre-commun.sty"
    assert _log(repo) == head  # rien n'est commité dans un dépôt existant


@pytest.mark.unit
def test_new_sub_collection_goes_under_its_parent(root: Path) -> None:
    (repo,) = series_bootstrap.create_series(
        root, "Algèbre", count=12, one_repo=True, parent="Mathématiques", parent_dir="maths", git=False
    )
    assert repo.relative_to(root).as_posix() == "maths/algebre/algebre"
    cfg = load_book_toml(repo / "book.toml")
    assert (cfg.library.parent_collection, cfg.library.parent_dir) == ("Mathématiques", "maths")
    assert [v.dir for v in cfg.structure.volumes][:2] == ["tome-01", "tome-02"]
    assert os.readlink(repo / "tome-12" / "livre-commun.sty") == "../../../../_shared/livre-commun.sty"
    (other,) = series_bootstrap.create_series(root, "Analyse", titles=["Suites"], parent="Mathématiques", git=False)
    assert other.relative_to(root).as_posix() == "maths/analyse/suites"  # parent_dir repris de la collection
    assert series_layout.plan(root).moves == []
    assert series.check_series(root) == []


@pytest.mark.unit
def test_collection_rank_written_and_kept_by_ajouter(root: Path) -> None:
    [repo] = series_bootstrap.create_series(
        root, "Algèbre", count=2, one_repo=True, parent="Mathématiques", collection_rank=3, git=False
    )
    assert load_book_toml(repo / "book.toml").library.collection_rank == 3
    [single] = series_bootstrap.create_series(
        root, "Analyse", count=1, parent="Mathématiques", collection_rank=1, git=False
    )
    added = series_bootstrap.add_volume(root, "Analyse", git=False)
    assert load_book_toml(added / "book.toml").library.collection_rank == 1
    assert load_book_toml(single / "book.toml").library.collection_rank == 1
