"""Tests de bookai.analyze."""

from __future__ import annotations

from pathlib import Path

import pytest

from bookai.analyze import (
    _acronym_has_expansion,
    analyze_terminology,
    collect_text_from_project,
)


@pytest.mark.unit
def test_empty_text() -> None:
    report = analyze_terminology("")
    assert report.total_words == 0
    assert dict(report.term_counts) == {}


@pytest.mark.unit
def test_word_counting() -> None:
    text = "Le chat mange la souris. Le chat dort."
    report = analyze_terminology(text)
    assert report.term_counts["chat"] == 2
    assert report.term_counts["souris"] == 1
    assert report.term_counts["mange"] == 1
    assert report.term_counts["dort"] == 1


@pytest.mark.unit
def test_stopwords_filtered() -> None:
    text = "les chats mangent les souris dans les rues"
    report = analyze_terminology(text)
    assert "les" not in report.term_counts
    assert "dans" not in report.term_counts
    assert "chats" in report.term_counts


@pytest.mark.unit
def test_short_words_ignored() -> None:
    # mots de < 3 caractères ne matchent pas WORD_RE
    text = "Il a vu un os."
    report = analyze_terminology(text)
    assert "Il" not in report.term_counts
    assert "os" not in report.term_counts


@pytest.mark.unit
def test_case_variants_detected() -> None:
    text = "QAM est utilisée. QAM permet. La QAM est rapide. qam est moins formelle. qam parfois écrite ainsi."
    report = analyze_terminology(text, min_count=2)
    assert "qam" in report.case_variants
    forms = dict(report.case_variants["qam"])
    assert forms.get("QAM", 0) >= 2
    assert forms.get("qam", 0) >= 2


@pytest.mark.unit
def test_case_variants_skipped_if_below_min_count() -> None:
    text = "QAM QAM QAM qam"  # qam apparait 1 seule fois
    report = analyze_terminology(text, min_count=2)
    # qam (1 occ) ne passe pas le seuil => pas de variant signalé
    assert "qam" not in report.case_variants


@pytest.mark.unit
def test_acronyms_detected() -> None:
    text = "L'utilisation de QAM dépend de la BPSK et de la FSK."
    report = analyze_terminology(text)
    assert report.acronym_counts["QAM"] == 1
    assert report.acronym_counts["BPSK"] == 1
    assert report.acronym_counts["FSK"] == 1


@pytest.mark.unit
def test_acronym_has_expansion_paren_pattern() -> None:
    text = "On utilise la Quadrature Amplitude Modulation (QAM) dans ce contexte."
    assert _acronym_has_expansion(text, "QAM")


@pytest.mark.unit
def test_acronym_has_expansion_inverse_pattern() -> None:
    text = "Le QAM (Quadrature Amplitude Modulation) est répandu."
    assert _acronym_has_expansion(text, "QAM")


@pytest.mark.unit
def test_acronym_without_expansion() -> None:
    text = "La technique XQRT permet d'améliorer le signal."
    assert not _acronym_has_expansion(text, "XQRT")


@pytest.mark.unit
def test_acronym_not_in_text() -> None:
    text = "Aucun acronyme ici."
    assert not _acronym_has_expansion(text, "FOO")


@pytest.mark.unit
def test_collect_from_empty_project(tmp_path: Path) -> None:
    assert collect_text_from_project(tmp_path) == ""


@pytest.mark.unit
def test_collect_from_project_with_tex(tmp_path: Path) -> None:
    sources = tmp_path / "sources"
    sources.mkdir()
    (sources / "ch1.tex").write_text(
        r"\chapter{Intro}Un texte simple avec QAM.",
        encoding="utf-8",
    )
    text = collect_text_from_project(tmp_path)
    assert "texte" in text or "simple" in text or "QAM" in text


@pytest.mark.unit
def test_collect_flat_project(tmp_path: Path) -> None:
    # Pas de sources/ : fallback sur root
    (tmp_path / "a.tex").write_text("Texte plat avec mot.", encoding="utf-8")
    text = collect_text_from_project(tmp_path)
    assert "plat" in text or "Texte" in text or "mot" in text


@pytest.mark.unit
def test_undefined_acronyms_in_report() -> None:
    text = "Avec XQRT et YPYP, on obtient des résultats."
    report = analyze_terminology(text)
    assert "XQRT" in report.undefined_acronyms
    assert "YPYP" in report.undefined_acronyms


@pytest.mark.unit
def test_acronyms_with_expansion_not_undefined() -> None:
    text = "On utilise QAM (Quadrature Amplitude Modulation) ici."
    report = analyze_terminology(text)
    assert "QAM" not in report.undefined_acronyms


@pytest.mark.unit
def test_total_words_excludes_stopwords() -> None:
    text = "les des chat chien"  # 2 stopwords + 2 mots
    report = analyze_terminology(text)
    assert report.total_words == 2
