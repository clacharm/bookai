"""Séries : rang déclaré, titre publié, livre-serie.tex, contrôles, migration (specification_series.md)."""

from __future__ import annotations

from pathlib import Path

import pytest
import tomlkit

from bookai import series
from bookai.config import ConfigError, load_book_toml
from bookai.titles import compilation_title, volume_series


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _multi(root: Path, volumes: str, library: str = "") -> Path:
    _write(
        root / "book.toml",
        '[project]\nname = "Transmission numérique"\n[structure]\nmode = "multi-volume"\n'
        f"volumes = {volumes}\n"
        '[latex]\nmain = "tome-1-but2/livre.tex"\n' + library,
    )
    _write(root / "tome-1-but2" / "livre.tex", "\\LivreMakeTitle{Les fondamentaux}{s}{a}{b}")
    _write(root / "tome-2-but3" / "livre.tex", "\\title{Approfondissement}")
    return root


def _single(root: Path, library: str, title: str = "Compiler et interpréter") -> Path:
    _write(root / "book.toml", f'[project]\nname = "compiler_interpreter"\n[latex]\nmain = "livre.tex"\n{library}')
    _write(root / "livre.tex", f"\\LivreMakeTitle{{{title}}}{{s}}{{a}}{{b}}")
    return root


# --- configuration -------------------------------------------------------------------------


@pytest.mark.unit
def test_volumes_accept_tables_and_legacy_strings(tmp_path: Path) -> None:
    root = _multi(
        tmp_path,
        '[{ dir = "tome-1-but2", volume = 1, epub_main = "livre_texte.tex" }, "tome-2-but3"]',
        '[library]\nvolume_word = "Volume"\n',
    )
    cfg = load_book_toml(root / "book.toml")
    assert cfg.structure.volume_dirs == ["tome-1-but2", "tome-2-but3"]
    first, second = cfg.structure.volumes
    assert (first.dir, first.volume, first.epub_main) == ("tome-1-but2", 1, "livre_texte.tex")
    assert (second.dir, second.volume, second.epub_main) == ("tome-2-but3", None, None)
    assert cfg.library.volume_word == "Volume"


@pytest.mark.unit
@pytest.mark.parametrize("bad", ['[{ dir = "../x", volume = 1 }]', "[{ volume = 1 }]", '[{ dir = "a", volume = -1 }]'])
def test_volume_table_is_validated(tmp_path: Path, bad: str) -> None:
    root = _multi(tmp_path, bad)
    with pytest.raises(ConfigError):
        load_book_toml(root / "book.toml")


# --- position et titre publié ----------------------------------------------------------------


@pytest.mark.unit
def test_declared_rank_of_a_volume_wins_over_folder_name(tmp_path: Path) -> None:
    root = _multi(
        tmp_path,
        '[{ dir = "tome-1-but2", volume = 3 }, { dir = "tome-2-but3", volume = 4 }]',
        '[library]\ncollection = "Transmission"\n',
    )
    cfg = load_book_toml(root / "book.toml")
    main = root / "tome-1-but2" / "livre.tex"
    assert series.position(root, cfg, main) == series.SeriesPosition("Transmission", "Tome", "3", declared=True)
    assert compilation_title(root, cfg, main) == "Les fondamentaux – Transmission – Tome 3"
    assert volume_series(root, cfg, main) == ("Transmission", "3")


@pytest.mark.unit
def test_legacy_volume_keeps_its_guessed_rank(tmp_path: Path) -> None:
    root = _multi(tmp_path, '["tome-1-but2", "tome-2-but3"]')
    cfg = load_book_toml(root / "book.toml")
    main = root / "tome-2-but3" / "livre.tex"
    assert series.position(root, cfg, main) == series.SeriesPosition(
        "Transmission numérique", "Tome", "2", declared=False
    )
    assert compilation_title(root, cfg, main) == "Approfondissement – Transmission numérique – Tome 2"


@pytest.mark.unit
def test_separate_project_in_a_series_gets_series_title_and_opf(tmp_path: Path) -> None:
    root = _single(tmp_path, '[library]\ncollection = "Fondements de l\'informatique"\nvolume = 3\n')
    cfg = load_book_toml(root / "book.toml")
    main = root / "livre.tex"
    assert compilation_title(root, cfg, main) == "Compiler et interpréter – Fondements de l'informatique – Tome 3"
    assert volume_series(root, cfg, main) == ("Fondements de l'informatique", "3")


@pytest.mark.unit
def test_volume_word_and_series_already_in_title(tmp_path: Path) -> None:
    root = _single(
        tmp_path,
        '[library]\ncollection = "Langage algorithmique"\nvolume = 2\nvolume_word = "Livre"\n',
        title="Langage algorithmique : les bases",
    )
    cfg = load_book_toml(root / "book.toml")
    assert compilation_title(root, cfg, root / "livre.tex") == "Langage algorithmique : les bases – Livre 2"


@pytest.mark.unit
def test_book_outside_a_series_keeps_its_title(tmp_path: Path) -> None:
    for library in ("", '[library]\ncollection = "Sécurité"\n'):  # collection sans rang : pas de volume
        root = _single(tmp_path / str(len(library)), library)
        cfg = load_book_toml(root / "book.toml")
        assert series.position(root, cfg, root / "livre.tex") is None
        assert compilation_title(root, cfg, root / "livre.tex") == "Compiler et interpréter"


# --- livre-serie.tex -------------------------------------------------------------------------


@pytest.mark.unit
def test_series_file_is_written_only_when_it_changes(tmp_path: Path) -> None:
    root = _single(tmp_path, '[library]\ncollection = "R&D 100 %"\nvolume = 1\n')
    cfg = load_book_toml(root / "book.toml")
    target = series.write_series_file(root, cfg, root / "livre.tex")
    assert target == root / "livre-serie.tex"
    text = target.read_text(encoding="utf-8")
    assert text.startswith(series.SERIES_FILE_MARKER)
    assert "\\LivreSerie{R\\&D 100 \\%}{Tome}{1}" in text
    mtime = target.stat().st_mtime_ns
    series.write_series_file(root, cfg, root / "livre.tex")
    assert target.stat().st_mtime_ns == mtime


@pytest.mark.unit
def test_series_file_removed_when_book_leaves_the_series(tmp_path: Path) -> None:
    root = _single(tmp_path, '[library]\ncollection = "C"\nvolume = 1\n')
    series.write_series_file(root, load_book_toml(root / "book.toml"), root / "livre.tex")
    _single(tmp_path, "")
    assert series.write_series_file(root, load_book_toml(root / "book.toml"), root / "livre.tex") is None
    assert not (root / "livre-serie.tex").exists()
    # un fichier écrit à la main (sans la marque) n'est jamais supprimé
    _write(root / "livre-serie.tex", "\\LivreSerie{X}{Tome}{9}\n")
    series.write_series_file(root, load_book_toml(root / "book.toml"), root / "livre.tex")
    assert (root / "livre-serie.tex").exists()


# --- contrôles de cohérence ------------------------------------------------------------------


@pytest.mark.unit
def test_check_reports_duplicates_gaps_missing_ranks_and_words(tmp_path: Path) -> None:
    _single(tmp_path / "a", '[library]\ncollection = "S"\nvolume = 1\n')
    _single(tmp_path / "b", '[library]\ncollection = "S"\nvolume = 1\n')
    _single(tmp_path / "c", '[library]\ncollection = "S"\nvolume = 4\nvolume_word = "Volume"\n')
    _single(tmp_path / "d", '[library]\ncollection = "S"\n')
    _multi(tmp_path / "m", '["tome-1-but2"]', '[library]\ncollection = "T"\n')
    issues = series.check_series(tmp_path)
    text = [(i.level, i.series, i.message) for i in issues]
    assert ("erreur", "S", "rang 1 en double : a, b") in text
    assert ("avertissement", "S", "rangs manquants : 2, 3") in text
    assert ("avertissement", "S", "mots de rang différents : Tome, Volume") in text
    assert ("avertissement", "S", "d : rang manquant ([library] volume)") in text
    assert ("avertissement", "T", "m/tome-1-but2 : rang manquant (volumes = [{ dir, volume }])") in text


@pytest.mark.api
def test_library_api_lists_series_issues(tmp_path: Path) -> None:
    from fastapi.testclient import TestClient

    from bookai.web.server import create_app
    from bookai.web.settings import WebSettings

    _single(tmp_path / "s" / "a", '[library]\ncollection = "S"\nvolume = 1\n')
    _single(tmp_path / "s" / "b", '[library]\ncollection = "S"\nvolume = 1\n')
    issues = TestClient(create_app(WebSettings(books_root=tmp_path))).get("/api/library/series-issues").json()
    assert issues == [{"level": "erreur", "series": "S", "message": "rang 1 en double : s/a, s/b"}]


# --- migration -------------------------------------------------------------------------------


@pytest.mark.unit
def test_migrate_writes_guessed_ranks_and_keeps_comments(tmp_path: Path) -> None:
    root = _multi(tmp_path, '[\n  # tomes\n  "tome-1-but2",\n  "tome-2-but3",\n]', '[library]\ncollection = "T"\n')
    _write(root / "tome-1-but2" / "livre.tex", "\\LivreMakeTitle{T – Tome 1 : les fondamentaux}{s}{a}{b}")
    report = series.migrate(root, dry_run=True)
    assert report.changed and "volume = 1" not in (root / "book.toml").read_text(encoding="utf-8")
    assert any("contient la série ou le rang" in w for w in report.warnings)
    report = series.migrate(root)
    text = (root / "book.toml").read_text(encoding="utf-8")
    assert "# tomes" in text
    doc = tomlkit.parse(text)
    assert [dict(v) for v in doc["structure"]["volumes"]] == [
        {"dir": "tome-1-but2", "volume": 1},
        {"dir": "tome-2-but3", "volume": 2},
    ]
    assert not series.migrate(root).changed


@pytest.mark.unit
def test_migrate_sets_volume_word_from_folder_names(tmp_path: Path) -> None:
    _write(
        tmp_path / "book.toml",
        '[project]\nname = "Lettres"\n[structure]\nmode = "multi-volume"\nvolumes = ["livre-1-a", "livre-2-b"]\n'
        '[latex]\nmain = "livre-1-a/livre.tex"\n',
    )
    for d in ("livre-1-a", "livre-2-b"):
        _write(tmp_path / d / "livre.tex", "\\title{X}")
    series.migrate(tmp_path)
    cfg = load_book_toml(tmp_path / "book.toml")
    assert cfg.library.volume_word == "Livre"
    assert [v.volume for v in cfg.structure.volumes] == [1, 2]


@pytest.mark.unit
def test_epub_source_of_a_volume_is_its_epub_main(tmp_path: Path) -> None:
    from bookai import epub

    root = _multi(tmp_path, '[{ dir = "tome-1-but2", volume = 1, epub_main = "livre_texte.tex" }, "tome-2-but3"]')
    cfg = load_book_toml(root / "book.toml")
    tome1 = root / "tome-1-but2" / "livre.tex"
    tome2 = root / "tome-2-but3" / "livre.tex"
    assert epub.epub_source(root, cfg, tome1) == tome1  # source absente : le .tex principal
    _write(root / "tome-1-but2" / "livre_texte.tex", "x")
    assert epub.epub_source(root, cfg, tome1) == root / "tome-1-but2" / "livre_texte.tex"
    assert epub.epub_source(root, cfg, tome2) == tome2


@pytest.mark.unit
def test_series_name_is_matched_word_by_word(tmp_path: Path) -> None:
    root = _single(tmp_path, '[library]\ncollection = "Sécurité"\nvolume = 1\n', title="Cybersécurité en 2025")
    cfg = load_book_toml(root / "book.toml")
    assert compilation_title(root, cfg, root / "livre.tex") == "Cybersécurité en 2025 – Sécurité – Tome 1"
    assert not series.migrate(root).warnings


@pytest.mark.unit
def test_series_name_is_matched_with_its_case(tmp_path: Path) -> None:
    # « robotique », nom commun du titre, n'est pas la série « Robotique »
    root = _single(tmp_path / "a", '[library]\ncollection = "Robotique"\nvolume = 1\n', title="Bases de la robotique")
    cfg = load_book_toml(root / "book.toml")
    assert compilation_title(root, cfg, root / "livre.tex") == "Bases de la robotique – Robotique – Tome 1"
    same = _single(
        tmp_path / "b", '[library]\ncollection = "Filtrage des signaux"\nvolume = 1\n', title="Filtrage des signaux"
    )
    cfg = load_book_toml(same / "book.toml")
    assert compilation_title(same, cfg, same / "livre.tex") == "Filtrage des signaux – Tome 1"


@pytest.mark.unit
def test_migrate_flags_volume_complet_in_fascicule_titles(tmp_path: Path) -> None:
    root = _single(tmp_path, '[library]\ncollection = "C"\nvolume = 1\n', title="Robotique – Volume complet")
    assert any("Volume complet" in w for w in series.migrate(root, dry_run=True).warnings)


@pytest.mark.unit
def test_volume_main_finds_the_only_standalone_document(tmp_path: Path) -> None:
    root = _multi(tmp_path, '["tome-1-but2", "tome-09-markov"]')
    _write(root / "tome-09-markov" / "cours_markov.tex", "\\documentclass{book}\n\\title{Chaînes de Markov}")
    _write(root / "tome-09-markov" / "annexe.tex", "\\section{x}")
    cfg = load_book_toml(root / "book.toml")
    assert series.volume_main(root, cfg, "tome-09-markov") == root / "tome-09-markov" / "cours_markov.tex"
    assert series.migrate(root, dry_run=True).ranks == [("tome-1-but2", 1), ("tome-09-markov", 9)]
