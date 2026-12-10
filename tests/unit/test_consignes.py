"""Consignes en cascade : _shared → collection → sous-collection → livre → tome (specification_series.md § 13)."""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from bookai import consignes, series_bootstrap, socle


def _git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def root(tmp_path: Path) -> Path:
    r = tmp_path / "Mes_Livres"
    shared = r / "_shared"
    shared.mkdir(parents=True)
    (shared / "livre-commun.sty").write_text("% commun\n", encoding="utf-8")
    (shared / "specification_forme.md").write_text("# Forme\nRègle commune.\n", encoding="utf-8")
    (shared / "modele_suivi_redaction.md").write_text("# modèle\n", encoding="utf-8")
    return r


@pytest.fixture
def maths(root: Path) -> Path:
    """maths/ (collection) > algebre/ (sous-collection, un dépôt multi-volume de 2 tomes)."""
    (repo,) = series_bootstrap.create_series(
        root,
        "Algèbre",
        titles=["Groupes", "Corps"],
        one_repo=True,
        parent="Mathématiques",
        parent_dir="maths",
        git=False,
    )
    (root / "maths" / "specs" / "consignes.md").write_text("Notations : ℕ commence à 0.\n", encoding="utf-8")
    (root / "maths" / "algebre" / "specs" / "consignes.md").write_text("Groupes notés multiplicativement.\n")
    (repo / "tome-1" / "specs" / "spec-livre.md").write_text("Tome 1 : groupes.\n", encoding="utf-8")
    return repo


@pytest.mark.unit
def test_series_new_creates_specs_at_each_collection_level(root: Path) -> None:
    series_bootstrap.create_series(root, "Algèbre", count=2, one_repo=True, parent="Mathématiques", git=False)
    for level in ("mathematiques", "mathematiques/algebre"):
        files = sorted(p.name for p in (root / level / "specs").iterdir())
        assert files == ["consignes.md"], level
    assert "Mathématiques" in (root / "mathematiques" / "specs" / "consignes.md").read_text(encoding="utf-8")


@pytest.mark.unit
def test_levels_of_a_tome_go_from_shared_to_the_tome(root: Path, maths: Path) -> None:
    levels = consignes.levels(root, maths, "tome-1")
    assert [(lv.kind, lv.label) for lv in levels] == [
        ("commun", "Commun (_shared)"),
        ("collection", "Collection Mathématiques"),
        ("sous-collection", "Sous-collection Algèbre"),
        ("livre", "Livre"),
        ("tome", "Tome tome-1"),
    ]
    assert [p.name for p in levels[0].files] == ["specification_forme.md"]  # pas les modèles
    assert levels[1].files == [root / "maths" / "specs" / "consignes.md"]
    assert levels[2].files == [root / "maths" / "algebre" / "specs" / "consignes.md"]
    assert levels[3].files == []  # pas de specs/ à la racine du dépôt
    assert "spec-livre.md" in [p.name for p in levels[4].files]


@pytest.mark.unit
def test_locate_finds_project_and_tome_from_any_folder(root: Path, maths: Path) -> None:
    assert consignes.locate(maths / "tome-2" / "chapitres") == (root.resolve(), maths.resolve(), "tome-2")
    assert consignes.locate(maths) == (root.resolve(), maths.resolve(), None)


@pytest.mark.unit
def test_assemble_concatenates_levels_in_order(root: Path, maths: Path) -> None:
    text = consignes.assemble(root, consignes.levels(root, maths, "tome-1"))
    order = [text.index(s) for s in ("Règle commune.", "ℕ commence à 0", "multiplicativement", "Tome 1 : groupes")]
    assert order == sorted(order)
    assert "## Collection Mathématiques" in text and "### maths/specs/consignes.md" in text


@pytest.mark.unit
def test_book_outside_a_series_has_shared_and_book_levels(root: Path) -> None:
    (book,) = series_bootstrap.create_series(root, "Solo", titles=["Un"], git=False)
    toml = book / "book.toml"
    toml.write_text(toml.read_text(encoding="utf-8").split("[library]")[0], encoding="utf-8")
    hors = root / "hors"
    book.rename(hors)
    assert [lv.kind for lv in consignes.levels(root, hors)] == ["commun", "livre"]


@pytest.mark.unit
def test_agent_files_list_inherited_specs_without_copying_them(root: Path, maths: Path) -> None:
    # écrits par series new, avant le premier commit
    assert (maths / "AGENTS.md").is_file() and (maths / "CLAUDE.md").is_file()
    (maths / "AGENTS.md").unlink()
    (maths / "CLAUDE.md").unlink()
    changed = consignes.write_agent_files(root, maths)
    assert sorted(p.name for p in changed) == ["AGENTS.md", "CLAUDE.md"]
    agents = (maths / "AGENTS.md").read_text(encoding="utf-8")
    assert consignes.AGENT_BEGIN in agents and consignes.AGENT_END in agents
    assert "../specs/consignes.md" in agents and "../../specs/consignes.md" in agents
    assert "../../../_shared/specification_forme.md" in agents
    assert "multiplicativement" not in agents  # liste, pas de copie
    assert (maths / "CLAUDE.md").read_text(encoding="utf-8").strip() == "@AGENTS.md"
    assert consignes.write_agent_files(root, maths) == []  # idempotent


@pytest.mark.unit
def test_agent_section_is_replaced_and_hand_written_text_kept(root: Path, maths: Path) -> None:
    (maths / "CLAUDE.md").write_text("# Règles du dépôt\n\nÉcrire en français.\n", encoding="utf-8")
    consignes.write_agent_files(root, maths)
    claude = (maths / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude.startswith("# Règles du dépôt\n\nÉcrire en français.\n")
    assert claude.count(consignes.AGENT_BEGIN) == 1
    (root / "maths" / "specs" / "notations.md").write_text("x\n", encoding="utf-8")
    consignes.write_agent_files(root, maths)
    claude = (maths / "CLAUDE.md").read_text(encoding="utf-8")
    assert claude.count(consignes.AGENT_BEGIN) == 1 and "../../specs/notations.md" in claude


@pytest.mark.unit
def test_agent_section_points_to_the_resume_files_of_each_tome(root: Path, maths: Path) -> None:
    for name in ("suivi-redaction.md", "journal-sessions.md"):
        (maths / "tome-1" / "specs" / name).write_text("x\n", encoding="utf-8")
        (maths / "tome-2" / "specs" / name).unlink(missing_ok=True)
    consignes.write_agent_files(root, maths)
    agents = (maths / "AGENTS.md").read_text(encoding="utf-8")
    assert agents.index("## Consignes héritées") < agents.index("## Reprise") < agents.index(consignes.AGENT_END)
    (tome_line,) = [line for line in agents.splitlines() if line.startswith("- **Tome en cours**")]
    assert "`suivi-redaction.md` et `journal-sessions.md`" in tome_line
    assert tome_line.endswith("(tome-1)")  # seulement les tomes qui ont un suivi
    assert "`.apmp/HANDOVER.md`" in agents


@pytest.mark.unit
def test_book_without_inherited_specs_gets_only_the_resume_part(root: Path) -> None:
    book = root / "solo"
    (book / "specs").mkdir(parents=True)
    (book / "book.toml").write_text('[book]\ntitle = "Solo"\n', encoding="utf-8")
    assert consignes.agent_section(root, book) is None  # ni consignes héritées ni suivi
    (book / "specs" / "suivi-redaction.md").write_text("x\n", encoding="utf-8")
    section = consignes.agent_section(root, book)
    assert section is not None
    assert "## Reprise" in section and "- **Livre** : `specs/suivi-redaction.md`" in section
    assert "## Consignes héritées" not in section


# --- socle : liste blanche des specs de collection ------------------------------------------


@pytest.mark.unit
def test_socle_whitelists_collection_specs_but_not_the_books(root: Path, maths: Path) -> None:
    (root / ".gitignore").write_text("/*\n!/.gitignore\n!/_shared/\n", encoding="utf-8")
    _git(root, "init", "-q", "-b", "main")
    assert socle.write_collection_whitelist(root) is True
    assert socle.write_collection_whitelist(root) is False  # idempotent
    tracked = set(_git(root, "ls-files", "--others", "--exclude-standard").splitlines())
    assert "maths/specs/consignes.md" in tracked
    assert "maths/algebre/specs/consignes.md" in tracked
    assert "maths/.bookai-serie" in tracked and "maths/algebre/.bookai-serie" in tracked
    assert not any(p.startswith("maths/algebre/algebre/") for p in tracked)  # le dépôt du livre reste exclu


@pytest.mark.unit
def test_publish_commits_only_collection_specs(root: Path, maths: Path) -> None:
    (root / ".gitignore").write_text("/*\n!/.gitignore\n!/_shared/\n", encoding="utf-8")
    (root / "projets.tsv").write_text("# chemin\turl_origin\tbranche\n", encoding="utf-8")
    _git(root, "init", "-q", "-b", "main")
    _git(root, "config", "user.email", "t@example.org")
    _git(root, "config", "user.name", "T")
    (root / "_shared" / "autre.md").write_text("non commité\n", encoding="utf-8")
    result = socle.publish_collection_specs(root, "consignes : maths")
    assert result is not None and result.success, result
    committed = set(_git(root, "show", "--name-only", "--format=", "HEAD").splitlines())
    assert committed == {
        ".gitignore",
        "maths/.bookai-serie",
        "maths/specs/consignes.md",
        "maths/algebre/.bookai-serie",
        "maths/algebre/specs/consignes.md",
    }
    assert socle.publish_collection_specs(root, "rien") is None


@pytest.mark.api
def test_specs_api_lists_inherited_levels(root: Path, maths: Path) -> None:
    from fastapi.testclient import TestClient

    from bookai.web.server import create_app
    from bookai.web.settings import WebSettings

    client = TestClient(create_app(WebSettings(books_root=root)))
    data = client.get("/api/projects/maths~algebre~algebre/specs").json()
    levels = [(lv["kind"], lv["label"]) for lv in data["levels"]]
    assert levels == [
        ("collection", "Collection Mathématiques"),
        ("sous-collection", "Sous-collection Algèbre"),
        ("tome", "Tome tome-1"),
        ("tome", "Tome tome-2"),
    ]
    coll = data["levels"][0]["files"][0]
    assert coll["path"] == "maths/specs/consignes.md" and "ℕ commence à 0" in coll["content"]
    tome = data["levels"][2]["files"]
    assert "tome-1/specs/spec-livre.md" in [f["project_file"] for f in tome]
