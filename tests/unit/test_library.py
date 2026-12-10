"""Bibliothèque : livrables, couverture, mots-clés."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai import library
from bookai.config import load_book_toml
from bookai.web.routes import library as library_routes
from bookai.web.server import create_app
from bookai.web.settings import WebSettings

TOML = '[project]\nname = "Caducé"\nauthor = "A"\n[latex]\nmain = "livre.tex"\n'


@pytest.fixture
def books(tmp_path: Path) -> Path:
    p = tmp_path / "caduce"
    p.mkdir()
    (p / "book.toml").write_text(TOML + '[library]\nkeywords = ["IA", "ia", "Rust"]\n', encoding="utf-8")
    (p / "livre.tex").write_text("x", encoding="utf-8")
    (p / "livre.pdf").write_bytes(b"%PDF old")
    (p / "Caducé.pdf").write_bytes(b"%PDF titled")
    (p / "Caducé (liseuse).pdf").write_bytes(b"%PDF e")
    (p / "epub").mkdir()
    (p / "epub" / "Caducé.epub").write_bytes(b"PK")
    (p / "livre-couleur.sty").write_text("\\definecolor{colPrincipal}{HTML}{1f4e79}", encoding="utf-8")
    return tmp_path


@pytest.fixture(autouse=True)
def _no_real_books_library(monkeypatch: pytest.MonkeyPatch) -> None:
    """Jamais la vraie bibliothèque de l'app Livres pendant les tests."""
    monkeypatch.setattr(library_routes.apple_books, "read_library", lambda: [])


def _client(root: Path) -> TestClient:
    return TestClient(create_app(WebSettings(books_root=root)))


@pytest.mark.unit
def test_deliverables_prefer_titled_names(books: Path) -> None:
    p = books / "caduce"
    d = library.find_deliverables(p, load_book_toml(p / "book.toml"))
    assert d.pdf == "Caducé.pdf"
    assert d.liseuse == "Caducé (liseuse).pdf"
    assert d.epub == "epub/Caducé.epub"


@pytest.mark.unit
def test_deliverables_fall_back_to_legacy_names(tmp_path: Path) -> None:
    (tmp_path / "book.toml").write_text(TOML, encoding="utf-8")
    (tmp_path / "livre.pdf").write_bytes(b"%PDF")
    (tmp_path / "livre-ereader.pdf").write_bytes(b"%PDF")
    (tmp_path / "epub").mkdir()
    (tmp_path / "epub" / "autre.epub").write_bytes(b"PK")
    d = library.find_deliverables(tmp_path, load_book_toml(tmp_path / "book.toml"))
    assert (d.pdf, d.liseuse, d.epub) == ("livre.pdf", "livre-ereader.pdf", "epub/autre.epub")


@pytest.mark.unit
def test_spine_color_from_palette_then_hash(books: Path, tmp_path: Path) -> None:
    p = books / "caduce"
    assert library.spine_color(p, load_book_toml(p / "book.toml")) == "#1F4E79"
    (p / "livre-couleur.sty").unlink()
    color = library.spine_color(p, load_book_toml(p / "book.toml"))
    assert color.startswith("#") and len(color) == 7


@pytest.mark.unit
def test_keywords_deduplicated_case_insensitive(books: Path) -> None:
    cfg = load_book_toml(books / "caduce" / "book.toml")
    assert cfg.library.keywords == ["IA", "Rust"]


@pytest.mark.unit
def test_list_and_set_keywords(books: Path) -> None:
    c = _client(books)
    cards = c.get("/api/library").json()
    assert [b["slug"] for b in cards] == ["caduce"]
    assert cards[0]["formats"]["epub"] == "epub/Caducé.epub"
    assert cards[0]["has_cover"] is True
    r = c.put("/api/library/caduce/keywords", json={"keywords": [" IA locale ", "", "Rust"]})
    assert r.json() == {"keywords": ["IA locale", "Rust"]}
    text = (books / "caduce" / "book.toml").read_text(encoding="utf-8")
    assert 'name = "Caducé"' in text  # reste du fichier intact
    assert load_book_toml(books / "caduce" / "book.toml").library.keywords == ["IA locale", "Rust"]


@pytest.mark.unit
def test_cover_explicit_image_wins(books: Path) -> None:
    fig = books / "caduce" / "figures"
    fig.mkdir()
    (fig / "couverture.png").write_bytes(b"\x89PNG")
    r = _client(books).get("/api/library/caduce/cover")
    assert r.status_code == 200 and r.content == b"\x89PNG"


@pytest.mark.unit
def test_cover_404_without_pdf_or_image(tmp_path: Path) -> None:
    (tmp_path / "vide").mkdir()
    (tmp_path / "vide" / "book.toml").write_text(TOML, encoding="utf-8")
    assert _client(tmp_path).get("/api/library/vide/cover").status_code == 404


@pytest.mark.unit
def test_documents_projects_excluded(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "book.toml").write_text(TOML + "[documents]\n", encoding="utf-8")
    assert _client(tmp_path).get("/api/library").json() == []


@pytest.mark.unit
def test_loose_pdf_names_fall_back_to_newest(tmp_path: Path) -> None:
    """Un PDF au nom libre (ancien nommage) est retrouvé ; intermédiaires et liseuse écartés."""
    (tmp_path / "book.toml").write_text(TOML, encoding="utf-8")
    (tmp_path / "Complétude.pdf").write_bytes(b"%PDF")
    (tmp_path / "__chapter_preview_ab.pdf").write_bytes(b"%PDF")
    (tmp_path / "__ereader_livre.pdf").write_bytes(b"%PDF")
    (tmp_path / "livre-ereader.pdf").write_bytes(b"%PDF")
    d = library.find_deliverables(tmp_path, load_book_toml(tmp_path / "book.toml"))
    assert d.pdf == "Complétude.pdf"
    assert d.liseuse == "livre-ereader.pdf"


@pytest.mark.unit
def test_cover_falls_back_to_liseuse_pdf(tmp_path: Path) -> None:
    (tmp_path / "book.toml").write_text(TOML, encoding="utf-8")
    (tmp_path / "livre-ereader.pdf").write_bytes(b"%PDF")
    assert library.describe(tmp_path).has_cover is True


@pytest.mark.unit
def test_bulk_keywords_add_and_remove(books: Path) -> None:
    other = books / "autre"
    other.mkdir()
    (other / "book.toml").write_text(TOML, encoding="utf-8")
    r = (
        _client(books)
        .post(
            "/api/library/keywords",
            json={"slugs": ["caduce", "autre", "nope"], "add": ["IA locale"], "remove": ["rust"]},
        )
        .json()
    )
    assert r["updated"]["caduce"] == ["IA", "IA locale"]  # « rust » retiré sans tenir compte de la casse
    assert r["updated"]["autre"] == ["IA locale"]
    assert r["failed"] == {"nope": "projet introuvable"}
    assert load_book_toml(other / "book.toml").library.keywords == ["IA locale"]


@pytest.mark.unit
def test_newest_deliverable_wins_over_stale_titled_copy(tmp_path: Path) -> None:
    """Une copie titrée plus ancienne que livre.pdf (recompilé à la main) ne doit pas l'emporter."""
    import os

    (tmp_path / "book.toml").write_text(TOML, encoding="utf-8")
    old, new = tmp_path / "Caducé.pdf", tmp_path / "livre.pdf"
    old.write_bytes(b"%PDF old")
    new.write_bytes(b"%PDF new")
    os.utime(old, (1_000_000, 1_000_000))
    d = library.find_deliverables(tmp_path, load_book_toml(tmp_path / "book.toml"))
    assert d.pdf == "livre.pdf"


@pytest.mark.unit
def test_export_to_books_copies_with_title_name(books: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from bookai.web.routes import library as routes

    opened: list[list[Path]] = []
    monkeypatch.setattr(routes, "_open_in_books", lambda paths: opened.append(paths))
    monkeypatch.setattr(routes.sys, "platform", "darwin")
    (books / "caduce" / "livre.pdf").write_bytes(b"%PDF-1.4")
    r = _client(books).post("/api/library/export-books", json={"slugs": ["caduce", "nope"], "format": "pdf"}).json()
    assert len(r["exported"]) == 1
    assert r["skipped"] == {"nope": "projet introuvable"}
    assert len(opened) == 1 and opened[0][0].suffix == ".pdf" and opened[0][0].is_file()
    assert opened[0][0].stem != "livre"


@pytest.mark.unit
def test_export_to_books_rejects_unknown_format(books: Path) -> None:
    r = _client(books).post("/api/library/export-books", json={"slugs": ["caduce"], "format": "docx"})
    assert r.status_code == 422


@pytest.mark.unit
def test_export_flags_stale_liseuse(books: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    from bookai.web.routes import library as routes

    monkeypatch.setattr(routes, "_open_in_books", lambda paths: None)
    monkeypatch.setattr(routes.sys, "platform", "darwin")
    book = books / "caduce"
    os.utime(book / "Caducé (liseuse).pdf", (1, 1))
    r = _client(books).post("/api/library/export-books", json={"slugs": ["caduce"], "format": "liseuse"}).json()
    assert r["stale"] == ["Caducé"]


MULTI = (
    '[project]\nname = "COLL"\n[structure]\nmode = "multi-volume"\nvolumes = ["tome-2-b", "tome-1-a", "annexes"]\n'
    '[latex]\nmain = "tome-1-a/livre.tex"\n[library]\ncollection = "Ma collection"\n'
)


@pytest.fixture
def multi(tmp_path: Path) -> Path:
    proj = tmp_path / "coll"
    proj.mkdir()
    (proj / "book.toml").write_text(MULTI, encoding="utf-8")
    for vol, title in (("tome-1-a", "Premier"), ("tome-2-b", "Second")):
        (proj / vol).mkdir()
        (proj / vol / "livre.tex").write_text(f"\\LivreMakeTitle{{{title}}}{{sub}}", encoding="utf-8")
        (proj / vol / f"{title}.pdf").write_bytes(b"%PDF")
    (proj / "epub").mkdir()
    (proj / "epub" / "COLL.epub").write_bytes(b"PK")
    return tmp_path


@pytest.mark.unit
def test_multi_volume_gives_one_card_per_volume(multi: Path) -> None:
    cards = _client(multi).get("/api/library").json()
    assert [(c["id"], c["volume_label"], c["title"], c["collection"]) for c in cards] == [
        ("coll#tome-1-a", "Tome 1", "Premier", "Ma collection"),
        ("coll#tome-2-b", "Tome 2", "Second", "Ma collection"),
    ]  # « annexes » sans livre.tex est ignoré ; tri par rang, pas par ordre de déclaration
    assert cards[0]["formats"]["pdf"] == "tome-1-a/Premier.pdf"
    assert cards[0]["formats"]["epub"] is None  # l'EPUB du projet n'est pas attribué à un tome au hasard


@pytest.mark.unit
def test_declared_ranks_and_word_order_the_volumes(multi: Path) -> None:
    toml = multi / "coll" / "book.toml"
    toml.write_text(
        MULTI.replace(
            'volumes = ["tome-2-b", "tome-1-a", "annexes"]',
            'volumes = [{ dir = "tome-2-b", volume = 1 }, { dir = "tome-1-a", volume = 2 }]',
        ).replace('collection = "Ma collection"', 'collection = "Ma collection"\nvolume_word = "Livre"'),
        encoding="utf-8",
    )
    cards = _client(multi).get("/api/library").json()
    assert [(c["id"], c["volume_label"]) for c in cards] == [("coll#tome-2-b", "Livre 1"), ("coll#tome-1-a", "Livre 2")]


@pytest.mark.unit
def test_volume_cover_rejects_unknown_volume(multi: Path) -> None:
    c = _client(multi)
    assert c.get("/api/library/coll/cover", params={"volume": "../coll"}).status_code == 404
    assert c.get("/api/library/coll/cover", params={"volume": "annexes"}).status_code == 404


@pytest.mark.unit
def test_bulk_keywords_accepts_volume_ids(multi: Path) -> None:
    r = _client(multi).post("/api/library/keywords", json={"slugs": ["coll#tome-1-a", "coll#tome-2-b"], "add": ["X"]})
    assert r.json()["updated"] == {"coll": ["X"]}


@pytest.mark.unit
def test_explicit_collection_and_volume_on_separate_projects(tmp_path: Path) -> None:
    for name, vol in (("b", 2), ("a", 1)):
        d = tmp_path / name
        d.mkdir()
        (d / "book.toml").write_text(
            f'[project]\nname = "{name}"\n[latex]\nmain = "livre.tex"\n[library]\ncollection = "C"\nvolume = {vol}\n',
            encoding="utf-8",
        )
        (d / "livre.tex").write_text("x", encoding="utf-8")
    assert [(c["slug"], c["volume_label"]) for c in _client(tmp_path).get("/api/library").json()] == [
        ("a", "Tome 1"),
        ("b", "Tome 2"),
    ]


@pytest.mark.unit
def test_pdf_outdated_when_a_source_is_newer(books: Path) -> None:
    import os

    p = books / "caduce"
    pdf = p / "Caducé.pdf"
    os.utime(pdf, (2_000_000, 2_000_000))
    for src in (p / "livre.tex", p / "livre-couleur.sty", p / "book.toml"):
        os.utime(src, (1_000_000, 1_000_000))
    assert not library.pdf_outdated(p, pdf)
    (p / "book.toml").write_text(TOML + '[library]\nkeywords = ["IA"]\n', encoding="utf-8")  # mots-clés
    assert not library.pdf_outdated(p, pdf)
    (p / "chapitres").mkdir()
    (p / "chapitres" / "ch1.tex").write_text("y", encoding="utf-8")  # mtime : maintenant
    assert library.pdf_outdated(p, pdf)


@pytest.mark.unit
def test_pdf_outdated_ignores_build_and_other_volumes(multi: Path) -> None:
    import os

    proj = multi / "coll"
    pdf = proj / "tome-1-a" / "Premier.pdf"
    for f in proj.rglob("*"):
        if f.is_file():
            os.utime(f, (1_000_000, 1_000_000))
    os.utime(pdf, (2_000_000, 2_000_000))
    (proj / "tome-1-a" / "build").mkdir()
    (proj / "tome-1-a" / "build" / "livre.tex").write_text("aux", encoding="utf-8")
    (proj / "tome-2-b" / "ch.tex").write_text("autre tome", encoding="utf-8")
    assert not library.pdf_outdated(proj, pdf, volume_dir=proj / "tome-1-a")
    (proj / "preambule.sty").write_text("commun", encoding="utf-8")  # partagé à la racine
    assert library.pdf_outdated(proj, pdf, volume_dir=proj / "tome-1-a")


@pytest.mark.unit
def test_export_flags_pdf_older_than_sources(books: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    from bookai.web.routes import library as routes

    monkeypatch.setattr(routes, "_open_in_books", lambda paths: None)
    monkeypatch.setattr(routes.sys, "platform", "darwin")
    book = books / "caduce"
    for f in book.rglob("*.pdf"):
        os.utime(f, (1_000_000, 1_000_000))
    r = _client(books).post("/api/library/export-books", json={"slugs": ["caduce"], "format": "pdf"}).json()
    assert r["exported"] == ["Caducé"]
    assert r["stale"] == ["Caducé"]


@pytest.mark.unit
def test_export_single_volume_by_id(multi: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from bookai.web.routes import library as routes

    opened: list[list[Path]] = []
    monkeypatch.setattr(routes, "_open_in_books", lambda paths: opened.append(paths))
    monkeypatch.setattr(routes.sys, "platform", "darwin")
    body = {"slugs": ["coll#tome-2-b"], "format": "pdf"}
    r = _client(multi).post("/api/library/export-books", json=body).json()
    assert r["exported"] == ["Second"]
    assert [p.name for p in opened[0]] == ["Second.pdf"]


def _books_library(monkeypatch: pytest.MonkeyPatch, copies: list[tuple[str, str, float]]) -> None:
    from bookai import apple_books
    from bookai.web.routes import library as routes

    monkeypatch.setattr(routes.sys, "platform", "darwin")
    monkeypatch.setattr(
        routes.apple_books,
        "read_library",
        lambda: [apple_books.BooksCopy(title=t, path=Path("/livres") / n, added=a, size=1) for t, n, a in copies],
    )


@pytest.mark.unit
def test_books_status_reports_state_of_each_book(books: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    for f in (books / "caduce").glob("*.pdf"):
        os.utime(f, (5_000, 5_000))
    _books_library(monkeypatch, [("Caducé", "Caducé.pdf", 2_000.0), ("Caducé", "Caducé 1.pdf", 9_000.0)])
    r = _client(books).get("/api/library/books-status").json()
    assert r["available"] is True
    assert r["books"]["caduce"] == {"state": "a_jour", "copies": ["Caducé.pdf", "Caducé 1.pdf"], "sent": 9_000.0}


@pytest.mark.unit
def test_books_status_outdated_and_absent(books: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os

    for f in (books / "caduce").glob("*.pdf"):
        os.utime(f, (50_000, 50_000))
    _books_library(monkeypatch, [("Caducé", "Caducé.pdf", 2_000.0)])
    assert _client(books).get("/api/library/books-status").json()["books"]["caduce"]["state"] == "perime"
    _books_library(monkeypatch, [])
    assert _client(books).get("/api/library/books-status").json()["books"]["caduce"]["state"] == "absent"


@pytest.mark.unit
def test_books_status_unavailable_off_macos(books: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from bookai.web.routes import library as routes

    monkeypatch.setattr(routes.sys, "platform", "linux")
    assert _client(books).get("/api/library/books-status").json() == {"available": False, "books": {}}


@pytest.mark.unit
def test_export_lists_previous_copies_to_delete(books: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from bookai.web.routes import library as routes

    monkeypatch.setattr(routes, "_open_in_books", lambda paths: None)
    _books_library(monkeypatch, [("Caducé", "Caducé.pdf", 2_000.0)])
    r = _client(books).post("/api/library/export-books", json={"slugs": ["caduce"], "format": "pdf"}).json()
    assert r["previous"] == {"Caducé": ["Caducé.pdf"]}


RECUEIL_TOMES = (
    '[project]\nname = "APC"\n[structure]\nmode = "multi-volume"\nvolumes = [\n'
    '  { dir = "but1", volume = 1, title = "Comprendre l\'APC", subtitle = "BUT1",'
    ' student_pdf = "fascicule-etudiant.pdf", student_task = "etu1" },\n'
    '  { dir = "but2", volume = 2, title = "Le PAÉ en BUT2" },\n]\n'
    '[latex]\nmain = "but1/guide-enseignant.tex"\n[library]\ncollection = "APC et PAÉ"\n'
    '[documents]\ninclude = ["**/*.tex"]\n[tasks]\netu1 = "make etudiant"\n'
)


@pytest.fixture
def recueil(tmp_path: Path) -> Path:
    """Recueil de documents dont chaque formation est un tome : guide (principal), fascicule, kits."""
    import os

    proj = tmp_path / "apc"
    proj.mkdir()
    (proj / "book.toml").write_text(RECUEIL_TOMES, encoding="utf-8")
    for vol in ("but1", "but2"):
        (proj / vol).mkdir()
        for doc in ("guide-enseignant", "fascicule-etudiant", "kit-jeu"):
            (proj / vol / f"{doc}.tex").write_text("\\documentclass{article}\\coursnom{jeu « \\nomjeu{} »}", "utf-8")
        (proj / vol / "guide-enseignant.pdf").write_bytes(b"%PDF guide")
        (proj / vol / "fascicule-etudiant.pdf").write_bytes(b"%PDF etu")
        os.utime(proj / vol / "guide-enseignant.pdf", (1_000_000, 1_000_000))
        (proj / vol / "kit-verrouille-A.pdf").write_bytes(b"%PDF kit")
    return tmp_path


@pytest.mark.unit
def test_documents_project_with_tomes_shows_one_card_per_tome(recueil: Path) -> None:
    cards = _client(recueil).get("/api/library").json()
    assert [(c["id"], c["volume_label"], c["title"], c["subtitle"], c["collection"]) for c in cards] == [
        ("apc#but1", "Tome 1", "Comprendre l'APC", "BUT1", "APC et PAÉ"),
        ("apc#but2", "Tome 2", "Le PAÉ en BUT2", None, "APC et PAÉ"),
    ]
    # Le document principal du tome est le guide (nom de [latex] main), jamais un kit plus récent.
    assert cards[0]["formats"]["pdf"] == "but1/guide-enseignant.pdf"
    assert cards[0]["student_pdf"] == "but1/fascicule-etudiant.pdf"
    assert cards[1]["student_pdf"] is None


@pytest.mark.unit
def test_volume_without_livre_tex_uses_latex_main_name(recueil: Path) -> None:
    found = library.volume_cfg(load_book_toml(recueil / "apc" / "book.toml"), recueil / "apc", "but2")
    assert found is not None
    assert found[0].latex.main == "but2/guide-enseignant.tex"


@pytest.mark.unit
def test_volume_with_guessed_main_only_is_not_a_library_tome(multi: Path) -> None:
    """Un tome sans livre.tex ni le nom de [latex] main n'a pas de carte, même s'il a un seul .tex."""
    (multi / "coll" / "annexes").mkdir()
    (multi / "coll" / "annexes" / "cours.tex").write_text("\\documentclass{book}", encoding="utf-8")
    cfg = load_book_toml(multi / "coll" / "book.toml")
    assert library.volume_cfg(cfg, multi / "coll", "annexes") is None
