"""Tests C6 : répétitions & lisibilité."""

from __future__ import annotations

from pathlib import Path

import pytest

from bookai.analyze_style import _readability_fr, _syllables, analyze_style

pytestmark = pytest.mark.unit


@pytest.fixture
def project(tmp_path: Path) -> Path:
    src = tmp_path / "sources"
    src.mkdir()
    # Repetition rapprochee voulue : « protocole ... protocole » a 3 mots
    # d'ecart, sur la ligne 2. Mot surutilise : « capteur » x10.
    (src / "ch1.tex").write_text(
        "\n".join(
            [
                r"\chapter{Un}",
                "Le protocole simple utilise le protocole rapidement.",
                "% commentaire avec protocole protocole : ignore",
                r"Du texte avec \emph{commande} et $x=1$ math.",
            ]
            + ["Le capteur mesure. Ce capteur transmet la valeur du capteur principal."] * 4
        ),
        encoding="utf-8",
    )
    (src / "vide.tex").write_text("% que des commentaires\n", encoding="utf-8")
    return tmp_path


def test_repetition_detected_with_line(project: Path) -> None:
    report = analyze_style(project)
    ch1 = next(f for f in report.files if f.file.endswith("ch1.tex"))
    hits = [r for r in ch1.repetitions if r.word == "protocole"]
    assert hits, "repetition 'protocole' non detectee"
    assert hits[0].line == 2  # 2e occurrence ligne 2 ; le commentaire est ignore
    assert hits[0].distance <= 12


def test_overused_word_detected(project: Path) -> None:
    report = analyze_style(project)
    ch1 = next(f for f in report.files if f.file.endswith("ch1.tex"))
    words = {o.word for o in ch1.overused}
    assert "capteur" in words  # 12 occurrences, forte densite


def test_empty_file_skipped(project: Path) -> None:
    report = analyze_style(project)
    assert not any(f.file.endswith("vide.tex") for f in report.files)


def test_sentence_metrics(project: Path) -> None:
    report = analyze_style(project)
    ch1 = next(f for f in report.files if f.file.endswith("ch1.tex"))
    assert ch1.n_sentences >= 8
    assert ch1.avg_sentence_words > 0


def test_syllables_approx() -> None:
    assert _syllables("protocole") == 4  # o-o-o-e
    assert _syllables("bus") == 1
    assert _syllables("xyz") == 1  # minimum 1


def test_readability_bounds() -> None:
    assert _readability_fr(10, 2, 15) is None  # trop court
    score = _readability_fr(200, 20, 300)  # phrases de 10 mots, 1.5 syll/mot
    assert score is not None and 0 <= score <= 100
    # Phrases tres longues et mots lourds → score plus bas
    hard = _readability_fr(200, 4, 560)
    assert hard is not None and hard < score
