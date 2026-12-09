"""Rangement des séries sur disque (specification_series.md § 11)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from bookai import gitops, series, series_layout, socle
from bookai.config import ConfigError, load_book_toml
from bookai.user_settings import GitSettings
from bookai.web.scanner import list_projects


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def _init(d: Path) -> None:
    _git(d, "init", "-q", "-b", "main")
    _git(d, "config", "user.email", "test@example.org")
    _git(d, "config", "user.name", "Test")


def _book(root: Path, rel: str, library: str = "", *, multi: bool = False) -> Path:
    d = root / rel
    d.mkdir(parents=True)
    structure = '[structure]\nmode = "multi-volume"\nvolumes = [{ dir = "tome-1", volume = 1 }]\n' if multi else ""
    (d / "book.toml").write_text(
        f'[project]\nname = "{d.name}"\n{structure}[latex]\nmain = "livre.tex"\n{library}', encoding="utf-8"
    )
    (d / "livre.tex").write_text("\\title{T}", encoding="utf-8")
    return d


def _lib(collection: str, volume: int | None = None, series_dir: str | None = None) -> str:
    out = f'[library]\ncollection = "{collection}"\n'
    if volume is not None:
        out += f"volume = {volume}\n"
    if series_dir is not None:
        out += f'series_dir = "{series_dir}"\n'
    return out


@pytest.fixture
def library(tmp_path: Path) -> Path:
    root = tmp_path / "Mes_Livres"
    (root / "_shared").mkdir(parents=True)
    (root / "_shared" / "livre-commun.sty").write_text("% style\n", encoding="utf-8")
    _book(root, "typage", _lib("Fondements de l'informatique", 2, "fondements"))
    _book(root, "compiler", _lib("Fondements de l'informatique", 3))
    _book(root, "radio", _lib("Radio et transmission"), multi=True)
    _book(root, "solo")  # hors série
    _book(root, "Pedagogie/BUT/GEII/robotique_but2", _lib("Robotique", 1))
    return root


# --- configuration et nom du dossier --------------------------------------------------------


@pytest.mark.unit
@pytest.mark.parametrize("bad", ["", "a/b", "..", "_cache", ".x", " "])
def test_series_dir_is_validated(tmp_path: Path, bad: str) -> None:
    _book(tmp_path, "b", f'[library]\ncollection = "S"\nseries_dir = "{bad}"\n')
    with pytest.raises(ConfigError):
        load_book_toml(tmp_path / "b" / "book.toml")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("name", "expected"),
    [
        ("Penser l'IA en matériel", "penser_l_ia_en_materiel"),
        ("Au-delà des modèles de langage : mémoire", "au_dela_des_modeles_de_langage_memoire"),
        ("De la cassette à ChatGPT — Lettres à mon fils", "de_la_cassette_a_chatgpt_lettres_a_mon_fils"),
        ("Sécurité", "securite"),
    ],
)
def test_default_series_dir_is_derived_from_the_name(name: str, expected: str) -> None:
    assert series_layout.default_series_dir(name) == expected


# --- plan de rangement ----------------------------------------------------------------------


@pytest.mark.unit
def test_plan_moves_every_series_member_into_its_series_folder(library: Path) -> None:
    plan = series_layout.plan(library)
    moves = {m.source.relative_to(library).as_posix(): m.target.relative_to(library).as_posix() for m in plan.moves}
    assert moves == {
        # series_dir déclaré par un seul volume : vaut pour toute la série
        "typage": "fondements/typage",
        "compiler": "fondements/compiler",
        # série d'un seul dépôt multi-volume : même règle
        "radio": "radio_et_transmission/radio",
        # dans son dossier de regroupement
        "Pedagogie/BUT/GEII/robotique_but2": "Pedagogie/BUT/GEII/robotique/robotique_but2",
    }
    assert plan.issues == []


@pytest.mark.unit
def test_plan_leaves_well_placed_projects(library: Path) -> None:
    series_layout.apply(series_layout.plan(library), busy=lambda _p: [])
    assert series_layout.plan(library).moves == []
    assert (library / "fondements" / "typage" / "book.toml").is_file()
    assert (library / "solo" / "book.toml").is_file()


@pytest.mark.unit
def test_project_already_in_another_series_folder_is_moved_out_of_it(library: Path) -> None:
    series_layout.apply(series_layout.plan(library), busy=lambda _p: [])
    toml = library / "fondements" / "compiler" / "book.toml"
    toml.write_text(toml.read_text(encoding="utf-8").replace("Fondements de l'informatique", "Compilation"))
    moves = series_layout.plan(library).moves
    assert [(m.source.relative_to(library).as_posix(), m.target.relative_to(library).as_posix()) for m in moves] == [
        ("fondements/compiler", "compilation/compiler")
    ]


@pytest.mark.unit
def test_conflicting_series_dirs_are_an_error(library: Path) -> None:
    toml = library / "compiler" / "book.toml"
    toml.write_text(toml.read_text(encoding="utf-8") + 'series_dir = "autre"\n', encoding="utf-8")
    plan = series_layout.plan(library)
    assert not any(m.series == "Fondements de l'informatique" for m in plan.moves)
    assert [(i.level, i.series) for i in plan.issues] == [("erreur", "Fondements de l'informatique")]
    assert "autre" in plan.issues[0].message and "fondements" in plan.issues[0].message


@pytest.mark.unit
def test_check_series_reports_misplaced_projects(library: Path) -> None:
    issues = [(i.level, i.series, i.message) for i in series.check_series(library)]
    assert ("avertissement", "Fondements de l'informatique", "typage : à ranger dans fondements/typage") in issues


# --- déplacement ----------------------------------------------------------------------------


@pytest.fixture
def repo_book(library: Path) -> Path:
    """`typage` en dépôt Git, avec un lien vers _shared, un lien interne et une modif en cours."""
    d = library / "typage"
    (d / "livre-commun.sty").symlink_to("../_shared/livre-commun.sty")
    (d / "tome").mkdir()
    (d / "macros.sty").write_text("% m\n", encoding="utf-8")
    (d / "tome" / "macros.sty").symlink_to("../macros.sty")
    _init(d)
    _git(d, "add", "-A")
    _git(d, "commit", "-q", "-m", "init")
    (d / "livre.tex").write_text("\\title{T modifié}", encoding="utf-8")  # modif d'un autre : jamais commitée
    return d


@pytest.mark.unit
def test_apply_moves_and_rewrites_links_leaving_out_other_changes(library: Path, repo_book: Path) -> None:
    report = series_layout.apply(series_layout.plan(library), busy=lambda _p: [])
    assert all(r.success for r in report), report
    moved = library / "fondements" / "typage"
    assert not repo_book.exists()
    assert os.readlink(moved / "livre-commun.sty") == "../../_shared/livre-commun.sty"
    assert (moved / "livre-commun.sty").read_text(encoding="utf-8") == "% style\n"
    assert os.readlink(moved / "tome" / "macros.sty") == "../macros.sty"  # interne : inchangé
    assert _git(moved, "log", "-1", "--name-only", "--format=%s").splitlines()[-1] == "livre-commun.sty"
    assert _git(moved, "status", "--porcelain") == "M livre.tex"


@pytest.mark.unit
def test_apply_refuses_a_busy_project(library: Path) -> None:
    plan = series_layout.plan(library)
    report = series_layout.apply(plan, busy=lambda p: ["4242 claude"] if p.name == "typage" else [])
    typage = next(r for r in report if r.move.source.name == "typage")
    assert typage.success is False and "4242 claude" in typage.message
    assert (library / "typage").is_dir()
    assert (library / "fondements" / "compiler").is_dir()


@pytest.mark.unit
def test_apply_refuses_an_existing_target(library: Path) -> None:
    (library / "radio_et_transmission" / "radio").mkdir(parents=True)
    report = series_layout.apply(series_layout.plan(library), busy=lambda _p: [])
    radio = next(r for r in report if r.move.source.name == "radio")
    assert radio.success is False and "existe" in radio.message
    assert (library / "radio" / "book.toml").is_file()


@pytest.mark.unit
def test_apply_removes_emptied_series_folder(library: Path) -> None:
    series_layout.apply(series_layout.plan(library), busy=lambda _p: [])
    for name in ("typage", "compiler"):
        toml = library / "fondements" / name / "book.toml"
        toml.write_text(toml.read_text(encoding="utf-8").replace("Fondements de l'informatique", "Compilation"))
        toml.write_text(toml.read_text(encoding="utf-8").replace('series_dir = "fondements"\n', ""))
    series_layout.apply(series_layout.plan(library), busy=lambda _p: [])
    assert not (library / "fondements").exists()
    assert (library / "compilation" / "typage").is_dir()


# --- bibliothèque, noms de dépôt, socle -----------------------------------------------------


@pytest.mark.unit
def test_library_group_ignores_the_series_folder(library: Path) -> None:
    series_layout.apply(series_layout.plan(library), busy=lambda _p: [])
    groups = {p.slug: p.group for p in list_projects(library)}
    assert groups["fondements~typage"] is None
    assert groups["Pedagogie~BUT~GEII~robotique~robotique_but2"] == "Pedagogie/BUT/GEII"


@pytest.mark.unit
def test_projects_are_found_six_levels_deep(tmp_path: Path) -> None:
    _book(tmp_path, "a/b/c/d/e/profond")
    _book(tmp_path, "a/b/c/d/e/f/trop_profond")
    assert [p.slug for p in list_projects(tmp_path)] == ["a~b~c~d~e~profond"]


@pytest.mark.unit
def test_suggested_repo_name_ignores_the_series_folder() -> None:
    gs = GitSettings()
    assert gitops.suggest_repo_name("fondements~typage", gs, series_dir="fondements") == "livre-typage"
    assert (
        gitops.suggest_repo_name("Pedagogie~BUT~GEII~robotique~robotique_but2", gs, series_dir="robotique")
        == "peda-but-geii-robotique_but2"
    )
    assert gitops.suggest_repo_name("fondements~typage", gs) == "livre-fondements-typage"


@pytest.mark.unit
def test_socle_update_moves_a_clone_listed_under_a_new_path(tmp_path: Path) -> None:
    root = tmp_path / "Mes_Livres"
    root.mkdir()
    _init(root)
    url = "https://github.com/clacharm/livre-typage.git"
    d = _book(root, "typage")
    _init(d)
    _git(d, "remote", "add", "origin", url)
    (root / socle.INVENTORY_FILE).write_text(f"{socle.INVENTORY_HEADER}\nfondements/typage\t{url}\tmain\n")
    report = socle.update(root)
    assert report.restored == []
    assert [(o.path, o.success) for o in report.relocated] == [("fondements/typage", True)]
    assert "typage" in report.relocated[0].output
    assert (root / "fondements" / "typage" / "book.toml").is_file()
    assert not (root / "typage").exists()


# --- sous-collections (collection mère) -----------------------------------------------------


def _sub(collection: str, parent: str, volume: int | None = None) -> str:
    return _lib(collection, volume) + f'parent_collection = "{parent}"\n'


@pytest.mark.unit
def test_sub_collection_is_ranged_under_its_parent_folder(tmp_path: Path) -> None:
    _book(tmp_path, "algebre_repo", _sub("Algèbre", "Mathématiques"), multi=True)
    _book(tmp_path, "analyse_1", _sub("Analyse", "Mathématiques", 1) + 'parent_dir = "maths"\n')
    _book(tmp_path, "Pedagogie/BUT/GEII/proba", _sub("Probabilités", "Mathématiques", 1))
    plan = series_layout.plan(tmp_path)
    moves = {m.source.relative_to(tmp_path).as_posix(): m.target.relative_to(tmp_path).as_posix() for m in plan.moves}
    assert moves == {
        # parent_dir déclaré par un volume : vaut pour toute la collection
        "algebre_repo": "maths/algebre/algebre_repo",
        "analyse_1": "maths/analyse/analyse_1",
        "Pedagogie/BUT/GEII/proba": "Pedagogie/BUT/GEII/maths/probabilites/proba",
    }
    series_layout.apply(plan, busy=lambda _p: [])
    assert series_layout.plan(tmp_path).moves == []
    assert (tmp_path / "maths" / series_layout.MARKER).read_text(encoding="utf-8").strip() == "Mathématiques"
    groups = {p.slug: p.group for p in list_projects(tmp_path)}
    assert groups["maths~analyse~analyse_1"] is None
    assert groups["Pedagogie~BUT~GEII~maths~probabilites~proba"] == "Pedagogie/BUT/GEII"


@pytest.mark.unit
def test_volumes_of_a_series_must_share_their_parent(tmp_path: Path) -> None:
    _book(tmp_path, "a", _sub("Algèbre", "Mathématiques", 1))
    _book(tmp_path, "b", _sub("Algèbre", "Maths", 2))
    issues = [(i.level, i.series, i.message) for i in series.check_series(tmp_path)]
    assert ("erreur", "Algèbre", "collections mères différentes : Maths, Mathématiques") in issues


@pytest.mark.unit
def test_series_file_and_opf_carry_the_parent_collection(tmp_path: Path) -> None:
    from bookai.epub_postfix import set_metadata

    d = _book(tmp_path, "a", _sub("Algèbre", "Mathématiques", 3))
    cfg = load_book_toml(d / "book.toml")
    pos = series.position(d, cfg, d / "livre.tex")
    assert pos is not None and pos.parent == "Mathématiques"
    tex = series.series_tex(pos)
    assert "\\LivreSerie{Algèbre}{Tome}{3}" in tex
    assert "\\providecommand{\\LivreCollection}[1]{}\\LivreCollection{Mathématiques}" in tex
    opf = "<package><metadata><dc:title>x</dc:title></metadata></package>"
    once, _ = set_metadata(opf, "T", ("Algèbre", "3"), "Mathématiques")
    assert '<meta property="belongs-to-collection" id="bookai-set">Mathématiques</meta>' in once
    assert '<meta refines="#bookai-set" property="collection-type">set</meta>' in once
    assert '<meta name="calibre:series" content="Algèbre"/>' in once
    twice, _ = set_metadata(once, "T", ("Algèbre", "3"), "Mathématiques")
    assert twice == once


@pytest.mark.api
def test_library_orders_sub_collections_by_their_rank(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from bookai.web.server import create_app
    from bookai.web.settings import WebSettings

    _book(tmp_path, "z_isole", "")
    _book(tmp_path, "a1", _sub("Au-delà", "Mathématiques", 1) + "collection_rank = 3\n")
    _book(tmp_path, "f1", _sub("Fondements", "Mathématiques", 1) + "collection_rank = 2\n")
    _book(tmp_path, "p1", _sub("Premiers pas", "Mathématiques", 1) + "collection_rank = 1\n")
    _book(tmp_path, "e1", _sub("Énigmes", "Mathématiques", 1))  # sans rang : après les rangées
    cards = TestClient(create_app(WebSettings(books_root=tmp_path))).get("/api/library").json()
    maths = [c["collection"] for c in cards if c["parent_collection"] == "Mathématiques"]
    assert maths == ["Premiers pas", "Fondements", "Au-delà", "Énigmes"]
    assert [c["collection_rank"] for c in cards if c["parent_collection"]] == [1, 2, 3, None]


@pytest.mark.unit
def test_volumes_of_a_sub_collection_must_share_their_rank(tmp_path: Path) -> None:
    _book(tmp_path, "a", _sub("Algèbre", "Mathématiques", 1) + "collection_rank = 1\n")
    _book(tmp_path, "b", _sub("Algèbre", "Mathématiques", 2) + "collection_rank = 2\n")
    issues = [(i.level, i.series, i.message) for i in series.check_series(tmp_path)]
    assert ("erreur", "Algèbre", "collection_rank différents dans la sous-collection : 1, 2") in issues
