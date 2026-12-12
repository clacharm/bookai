"""Tests du scan récursif des projets (projets imbriqués dans des sous-dossiers)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai.web.scanner import get_project_detail, list_projects, resolve_project_dir, slug_for
from bookai.web.server import create_app
from bookai.web.settings import WebSettings

BOOK_TOML = """[project]
name = "{name}"
type = "single-book"
language = "fr"

[latex]
main = "main.tex"
"""


def _make_project(root: Path, rel: str) -> Path:
    d = root / rel
    d.mkdir(parents=True)
    (d / "book.toml").write_text(BOOK_TOML.format(name=d.name), encoding="utf-8")
    (d / "main.tex").write_text(r"\documentclass{article}\begin{document}x\end{document}", encoding="utf-8")
    return d


@pytest.fixture
def nested_root(tmp_path: Path) -> Path:
    """Arborescence type Mes_Livres : projets à la racine et regroupés dans des dossiers."""
    _make_project(tmp_path, "radio")
    _make_project(tmp_path, "Pedagogie/robotique_but2")
    _make_project(tmp_path, "Pedagogie/robotique_but3")
    _make_project(tmp_path, "Pedagogie/Cours/filtrage_but1")
    # Rangement pédagogique : niveau / diplôme / projet (profondeur 4)
    _make_project(tmp_path, "Pedagogie/BUT/GEII/cyber_but2_api")
    (tmp_path / "Pedagogie" / "README.md").write_text("fascicules", encoding="utf-8")
    # Un book.toml dans un projet (tome, brouillon...) ne crée pas de projet distinct
    _make_project(tmp_path, "radio/tome1")
    # Dossiers ignorés à tous les niveaux
    _make_project(tmp_path, "_ressources/vieux_livre")
    _make_project(tmp_path, "Pedagogie/_archives/ancien")
    _make_project(tmp_path, ".cache/x")
    # Trop profond (au-delà de la profondeur maximale)
    _make_project(tmp_path, "a/b/c/d/e/f/trop_profond")
    return tmp_path


# --- list_projects -------------------------------------------------------------


@pytest.mark.unit
def test_list_projects_finds_nested_projects(nested_root: Path) -> None:
    slugs = {p.slug for p in list_projects(nested_root)}
    assert slugs == {
        "radio",
        "Pedagogie~robotique_but2",
        "Pedagogie~robotique_but3",
        "Pedagogie~Cours~filtrage_but1",
        "Pedagogie~BUT~GEII~cyber_but2_api",
    }


@pytest.mark.unit
def test_list_projects_sets_group(nested_root: Path) -> None:
    groups = {p.slug: p.group for p in list_projects(nested_root)}
    assert groups["radio"] is None
    assert groups["Pedagogie~robotique_but2"] == "Pedagogie"
    assert groups["Pedagogie~Cours~filtrage_but1"] == "Pedagogie/Cours"
    assert groups["Pedagogie~BUT~GEII~cyber_but2_api"] == "Pedagogie/BUT/GEII"


@pytest.mark.unit
def test_list_projects_sets_series(tmp_path: Path) -> None:
    """La vue Projets regroupe par collection et sous-collection : le résumé porte la série."""
    d = _make_project(tmp_path, "maths/algebre/algebre")
    with (d / "book.toml").open("a", encoding="utf-8") as f:
        f.write(
            '\n[library]\ncollection = "Algèbre"\nparent_collection = "Mathématiques"\n'
            "collection_rank = 2\nvolume = 3\n"
        )
    _make_project(tmp_path, "seul")
    by_slug = {p.slug: p for p in list_projects(tmp_path)}
    algebre = by_slug["maths~algebre~algebre"]
    assert (algebre.collection, algebre.parent_collection, algebre.collection_rank, algebre.volume) == (
        "Algèbre",
        "Mathématiques",
        2,
        3,
    )
    assert by_slug["seul"].collection is None and by_slug["seul"].parent_collection is None


@pytest.mark.unit
def test_multi_volume_project_is_named_after_its_series(tmp_path: Path) -> None:
    """Un projet en plusieurs tomes porte le nom de sa collection, pas le titre de son tome 1."""
    d = tmp_path / "oldies"
    (d / "tome-1").mkdir(parents=True)
    (d / "tome-2").mkdir()
    (d / "book.toml").write_text(
        '[project]\nname = "Oldies but goodies"\ntype = "collection"\nlanguage = "fr"\n'
        '[structure]\nmode = "multi-volume"\n'
        'volumes = [{dir = "tome-1", volume = 1}, {dir = "tome-2", volume = 2}]\n'
        '[latex]\nmain = "tome-1/livre.tex"\n',
        encoding="utf-8",
    )
    (d / "tome-1" / "livre.tex").write_text(r"\title{Le Mythe du mois-homme}", encoding="utf-8")
    [summary] = list_projects(tmp_path)
    assert summary.name == "Oldies but goodies"
    detail = get_project_detail(tmp_path, "oldies")
    assert detail is not None and detail.name == "Oldies but goodies"


@pytest.mark.unit
def test_list_projects_sorted_by_slug_case_insensitive(nested_root: Path) -> None:
    slugs = [p.slug for p in list_projects(nested_root)]
    assert slugs == sorted(slugs, key=str.lower)


@pytest.mark.unit
def test_list_projects_does_not_follow_symlink_loops(tmp_path: Path) -> None:
    _make_project(tmp_path, "groupe/livre")
    (tmp_path / "groupe" / "boucle").symlink_to(tmp_path)
    assert [p.slug for p in list_projects(tmp_path)] == ["groupe~livre"]


# --- slug_for / resolve_project_dir -------------------------------------------


@pytest.mark.unit
def test_slug_for_roundtrip(nested_root: Path) -> None:
    d = nested_root / "Pedagogie" / "robotique_but2"
    slug = slug_for(nested_root, d)
    assert slug == "Pedagogie~robotique_but2"
    assert resolve_project_dir(nested_root, slug) == d.resolve()


@pytest.mark.unit
def test_resolve_top_level_slug_unchanged(nested_root: Path) -> None:
    assert resolve_project_dir(nested_root, "radio") == (nested_root / "radio").resolve()


@pytest.mark.unit
@pytest.mark.security
@pytest.mark.parametrize(
    "slug",
    [
        "..",
        "radio~..~..",
        "~radio",
        "radio~",
        "Pedagogie~~robotique_but2",
        "Pedagogie/robotique_but2",
        "_ressources~vieux_livre",
        "Pedagogie~_archives~ancien",
        ".cache~x",
        "Pedagogie",  # dossier de regroupement, pas un projet
        "radio~tome1",  # book.toml à l intérieur d un projet
        "inexistant",
        "",
    ],
)
def test_resolve_rejects_invalid_or_unsafe_slugs(nested_root: Path, slug: str) -> None:
    assert resolve_project_dir(nested_root, slug) is None


@pytest.mark.unit
@pytest.mark.security
def test_resolve_rejects_symlink_escaping_root(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    _make_project(outside, "evil")
    root = tmp_path / "root"
    root.mkdir()
    (root / "lien").symlink_to(outside / "evil")
    assert resolve_project_dir(root, "lien") is None


# --- API ----------------------------------------------------------------------


def _client(root: Path) -> TestClient:
    return TestClient(create_app(WebSettings(books_root=root)))


@pytest.mark.api
def test_api_list_exposes_nested_slug_and_group(nested_root: Path) -> None:
    r = _client(nested_root).get("/api/projects")
    assert r.status_code == 200
    by_slug = {p["slug"]: p for p in r.json()}
    assert by_slug["Pedagogie~robotique_but2"]["group"] == "Pedagogie"
    assert by_slug["radio"]["group"] is None


@pytest.mark.api
def test_api_detail_of_nested_project(nested_root: Path) -> None:
    r = _client(nested_root).get("/api/projects/Pedagogie~robotique_but2")
    assert r.status_code == 200
    body = r.json()
    assert body["slug"] == "Pedagogie~robotique_but2"
    assert body["group"] == "Pedagogie"
    assert body["root"] == str((nested_root / "Pedagogie" / "robotique_but2").resolve())


@pytest.mark.api
def test_api_files_of_nested_project(nested_root: Path) -> None:
    r = _client(nested_root).get("/api/projects/Pedagogie~robotique_but2/files/main.tex/raw")
    assert r.status_code == 200


@pytest.mark.api
@pytest.mark.security
def test_api_rejects_ignored_folder(nested_root: Path) -> None:
    r = _client(nested_root).get("/api/projects/_ressources~vieux_livre")
    assert r.status_code == 404


@pytest.mark.api
def test_api_lists_fascicule_format_project(tmp_path: Path) -> None:
    d = tmp_path / "Pedagogie" / "filtrage_but1"
    d.mkdir(parents=True)
    (d / "book.toml").write_text(
        '[book]\ntitle = "Filtrage BUT1"\nlanguage = "fr"\n\n[latex]\nmain = "f.tex"\n\n[meta]\ntype = "fascicule"\n',
        encoding="utf-8",
    )
    (d / "f.tex").write_text("x", encoding="utf-8")
    r = _client(tmp_path).get("/api/projects")
    assert [(p["slug"], p["name"]) for p in r.json()] == [("Pedagogie~filtrage_but1", "Filtrage BUT1")]
