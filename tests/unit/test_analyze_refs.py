"""Tests de l'analyse des références croisées et des TODO."""

from __future__ import annotations

from pathlib import Path

import pytest

from bookai.analyze_refs import analyze_references, scan_todos

pytestmark = pytest.mark.unit


@pytest.fixture
def project(tmp_path: Path) -> Path:
    """Projet LaTeX minimal avec des problèmes de références connus."""
    src = tmp_path / "sources"
    (src / "figures").mkdir(parents=True)
    (src / "figures" / "schema.png").write_bytes(b"png")
    (src / "ch1.tex").write_text(
        "\n".join(
            [
                r"\chapter{Un}\label{ch:un}",
                r"Voir \ref{ch:deux} et \eqref{eq:inconnue}.",  # eq:inconnue cassée
                r"\label{sec:orpheline}",  # jamais référencée
                r"\includegraphics{figures/schema}",  # OK (png trouvé)
                r"\includegraphics{figures/fantome.pdf}",  # manquante
                r"% \ref{commentee} ne doit pas compter",
                r"% TODO: vérifier la démonstration",
                r"Du texte. % FIXME refaire la figure 3",
            ]
        ),
        encoding="utf-8",
    )
    (src / "ch2.tex").write_text(
        "\n".join(
            [
                r"\chapter{Deux}\label{ch:deux}",
                r"Retour vers \ref{ch:un}. Source : \cite{shannon1948}.",
                r"Et \cite{inconnue2024}.",  # citation sans entrée
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "biblio.bib").write_text(
        "@article{shannon1948,\n  title={A Mathematical Theory},\n}\n@book{jamais_cite,\n  title={Oublié},\n}\n",
        encoding="utf-8",
    )
    return tmp_path


def _kinds(report) -> dict[str, list[str]]:  # noqa: ANN001
    out: dict[str, list[str]] = {}
    for issue in report.issues:
        out.setdefault(issue.kind, []).append(issue.name)
    return out


def test_broken_ref_detected(project: Path) -> None:
    kinds = _kinds(analyze_references(project))
    assert kinds["broken-ref"] == ["eq:inconnue"]  # ch:deux existe, commentée exclue


def test_orphan_label_detected(project: Path) -> None:
    kinds = _kinds(analyze_references(project))
    assert "sec:orpheline" in kinds["orphan-label"]
    assert "ch:un" not in kinds.get("orphan-label", [])  # référencé depuis ch2


def test_missing_citation_and_uncited_entry(project: Path) -> None:
    kinds = _kinds(analyze_references(project))
    assert kinds["missing-citation"] == ["inconnue2024"]
    assert kinds["uncited-entry"] == ["jamais_cite"]


def test_missing_figure_detected_with_extension_resolution(project: Path) -> None:
    kinds = _kinds(analyze_references(project))
    # schema (sans extension, .png présent) OK ; fantome.pdf manquante
    assert kinds["missing-figure"] == ["figures/fantome.pdf"]


def test_counts(project: Path) -> None:
    report = analyze_references(project)
    assert report.n_labels == 3
    assert report.n_bib_entries == 2
    assert report.n_graphics == 2


def test_issue_locations_are_precise(project: Path) -> None:
    report = analyze_references(project)
    broken = next(i for i in report.issues if i.kind == "broken-ref")
    assert broken.file == "sources/ch1.tex"
    assert broken.line == 2


def test_scan_todos(project: Path) -> None:
    todos = scan_todos(project)
    assert len(todos) == 2
    tags = {t.tag for t in todos}
    assert tags == {"TODO", "FIXME"}
    todo = next(t for t in todos if t.tag == "TODO")
    assert todo.file == "sources/ch1.tex"
    assert todo.line == 7
    assert "démonstration" in todo.text


def test_no_bib_no_citation_issues(tmp_path: Path) -> None:
    """Sans .bib, on ne signale pas les citations (projet sans biblio gérée)."""
    (tmp_path / "main.tex").write_text(r"\cite{xyz}", encoding="utf-8")
    report = analyze_references(tmp_path)
    assert all(i.kind not in ("missing-citation", "uncited-entry") for i in report.issues)
