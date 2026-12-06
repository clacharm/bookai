"""Tests de la vérification orthographique en ligne (I8b) : positions, filtres, API."""

from __future__ import annotations

import json
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai import spellcheck
from bookai.web.server import create_app
from bookai.web.settings import WebSettings

# Dictionnaire français réellement trouvé (Linux : /usr/share/hunspell ; macOS : LibreOffice).
HUNSPELL_FR = shutil.which("hunspell") is not None and spellcheck._locate_dict("fr_FR", "fr") is not None


@dataclass(frozen=True)
class _Sugg:
    start: int
    end: int
    original: str
    replacements: list[str]
    message: str
    provider: str = "languagetool"
    confidence: float | None = None


class FakeProvider:
    """Signale chaque occurrence des mots de ``faults`` dans le texte protégé."""

    name = "languagetool"

    def __init__(self, faults: dict[str, list[str]]) -> None:
        self.faults = faults
        self.calls: list[str] = []

    def check(self, text: str, language: str) -> list[_Sugg]:
        self.calls.append(text)
        out: list[_Sugg] = []
        for word, reps in self.faults.items():
            for m in re.finditer(re.escape(word), text):
                out.append(_Sugg(m.start(), m.end(), word, reps, f"Faute : {word}"))
        return out


SOURCE = """\\chapter{Essai}
\\label{ch:essai}

Ce chapitre definit le vocabulair de base~: \\motcle{capteur}, $x^2$ et \\emph{réseau}.
Une deuxieme phrase avec le mot TCP et une \\textbf{faute volontair}.

\\begin{itemize}
  \\item Un item avec une fote.
\\end{itemize}
"""


@pytest.fixture
def book(tmp_path: Path) -> tuple[Path, Path]:
    proj = tmp_path / "essai"
    (proj / "chapitres").mkdir(parents=True)
    (proj / "book.toml").write_text(
        '[project]\nname = "essai"\ntype = "single-book"\n\n[latex]\nmain = "livre.tex"\n',
        encoding="utf-8",
    )
    (proj / "livre.tex").write_text("\\documentclass{book}\n\\begin{document}\n\\end{document}\n", encoding="utf-8")
    f = proj / "chapitres" / "chapitre-01.tex"
    f.write_text(SOURCE, encoding="utf-8")
    return tmp_path, f


@pytest.fixture(autouse=True)
def _clear_cache() -> None:
    """Les caches sont globaux au module : chaque test repart à vide."""
    spellcheck._cache.clear()
    spellcheck._detect_cache.clear()
    spellcheck._sugg_cache.clear()


def _install(monkeypatch: pytest.MonkeyPatch, faults: dict[str, list[str]]) -> FakeProvider:
    prov = FakeProvider(faults)
    monkeypatch.setattr(spellcheck, "_get_provider", lambda language, picky: prov)
    return prov


def test_positions_are_mapped_back_to_source(monkeypatch: pytest.MonkeyPatch, book: tuple[Path, Path]) -> None:
    _, f = book
    _install(
        monkeypatch,
        {"definit": ["définit"], "vocabulair": ["vocabulaire"], "volontair": ["volontaire"], "fote": ["faute"]},
    )
    r = spellcheck.check_source(SOURCE, f)
    found = {SOURCE[i.start : i.end] for i in r.issues}
    assert found == {"definit", "vocabulair", "fote"}  # « volontair » est dans un \textbf{} masqué
    by = {i.original: i for i in r.issues}
    assert by["vocabulair"].replacements == ["vocabulaire"]
    # Le décalage dû aux jetons (\motcle{capteur}, $x^2$…) ne perturbe pas « fote »
    assert SOURCE[by["fote"].start : by["fote"].end] == "fote"
    assert by["fote"].paragraph > by["definit"].paragraph
    assert r.n_paragraphs >= 2
    assert r.issues == sorted(r.issues, key=lambda i: i.start)


def test_protected_text_hides_latex(monkeypatch: pytest.MonkeyPatch, book: tuple[Path, Path]) -> None:
    _, f = book
    prov = _install(monkeypatch, {})
    spellcheck.check_source(SOURCE, f)
    joined = "\n".join(prov.calls)
    assert "\\motcle" not in joined
    assert "$x^2$" not in joined
    assert "__LATEX_TOKEN_" in joined
    assert "Ce chapitre definit" in joined


def test_allowlist_and_decisions_are_respected(monkeypatch: pytest.MonkeyPatch, book: tuple[Path, Path]) -> None:
    root, f = book
    proj = f.parent.parent
    (proj / "latex-correct.toml").write_text('[terms]\nallow = ["TCP", "vocabulair"]\n', encoding="utf-8")
    dec_dir = proj / ".latex-correct"
    dec_dir.mkdir()
    import hashlib

    # Décision : « fote » → « faute » déjà refusée pour ce paragraphe
    para_src = "\\item Un item avec une fote."
    (dec_dir / "decisions.json").write_text(
        json.dumps(
            {
                "ignored": [
                    {
                        "text_hash": "sha256:" + hashlib.sha256(para_src.encode()).hexdigest(),
                        "original": "fote",
                        "suggestion": "faute",
                        "provider": "languagetool",
                        "decided_at": "2026-10-20T00:00:00+00:00",
                    }
                ],
                "accepted_terms": ["definit"],
            }
        ),
        encoding="utf-8",
    )
    _install(
        monkeypatch, {"TCP": ["tcp"], "vocabulair": ["vocabulaire"], "definit": ["définit"], "fote": ["faute", "fête"]}
    )
    r = spellcheck.check_source(SOURCE, f)
    by = {i.original: i for i in r.issues}
    assert "TCP" not in by and "vocabulair" not in by  # allowlist
    assert "definit" not in by  # accepted_terms des décisions
    # La décision ne concerne que « faute » : « fête » reste proposé, si le
    # paragraphe a bien le même hash (sinon les deux restent).
    assert "fote" in by
    assert "faute" not in by["fote"].replacements or by["fote"].replacements == ["faute", "fête"]


def test_too_long_source_rejected(monkeypatch: pytest.MonkeyPatch, book: tuple[Path, Path]) -> None:
    _, f = book
    _install(monkeypatch, {})
    with pytest.raises(ValueError):
        spellcheck.check_source("a" * (spellcheck.MAX_SOURCE_CHARS + 1), f)


def test_api_spellcheck(monkeypatch: pytest.MonkeyPatch, book: tuple[Path, Path]) -> None:
    root, _ = book
    _install(monkeypatch, {"fote": ["faute"]})
    client = TestClient(create_app(WebSettings(books_root=root)))
    r = client.post(
        "/api/projects/essai/spellcheck",
        json={"path": "chapitres/chapitre-01.tex", "text": SOURCE},
    )
    assert r.status_code == 200, r.text
    body = r.json()
    assert len(body["issues"]) == 1
    issue = body["issues"][0]
    assert SOURCE[issue["start"] : issue["end"]] == "fote"
    assert issue["replacements"] == ["faute"]
    assert body["language"] == "fr"

    assert client.post("/api/projects/essai/spellcheck", json={"path": "../x.tex", "text": "a"}).status_code == 400
    assert client.post("/api/projects/essai/spellcheck", json={"path": "livre.sty", "text": "a"}).status_code == 400
    assert client.post("/api/projects/nope/spellcheck", json={"path": "a.tex", "text": "a"}).status_code == 404


def test_api_spellcheck_unavailable(monkeypatch: pytest.MonkeyPatch, book: tuple[Path, Path]) -> None:
    root, _ = book

    class Dead:
        name = "languagetool"

        def check(self, text: str, language: str) -> list[_Sugg]:
            raise RuntimeError("java introuvable")

    monkeypatch.setattr(spellcheck, "_get_provider", lambda language, picky: Dead())
    client = TestClient(create_app(WebSettings(books_root=root)))
    r = client.post("/api/projects/essai/spellcheck", json={"path": "chapitres/chapitre-01.tex", "text": SOURCE})
    assert r.status_code == 503
    assert "java" in r.json()["detail"]


def test_close_providers_closes_and_clears(monkeypatch: pytest.MonkeyPatch) -> None:
    closed: list[str] = []

    class P:
        name = "languagetool"

        def check(self, text: str, language: str) -> list[_Sugg]:
            return []

        def close(self) -> None:
            closed.append("ok")

    monkeypatch.setattr(spellcheck, "_providers", {("fr", False): P()})
    spellcheck._close_providers()
    assert closed == ["ok"]
    assert spellcheck._providers == {}


def test_lt_chunks_group_paragraphs_and_remap_positions(
    monkeypatch: pytest.MonkeyPatch, book: tuple[Path, Path]
) -> None:
    """Les paragraphes partent groupés (une requête par bloc), les positions reviennent locales."""
    _, f = book
    prov = _install(monkeypatch, {"fote": ["faute"], "definit": ["définit"]})
    r = spellcheck.check_source(SOURCE, f)
    assert len(prov.calls) == 1  # un seul bloc pour ce petit source
    assert "\n\n" in prov.calls[0]
    assert {SOURCE[i.start : i.end] for i in r.issues} == {"fote", "definit"}


def test_chunks_respect_size() -> None:
    texts = [(i, "x" * 2500) for i in range(5)]
    chunks = spellcheck._chunks(texts, 6000)
    assert [len(c) for c in chunks] == [2, 2, 1]
    assert spellcheck._chunks([(0, "y" * 10_000)], 6000) == [[(0, "y" * 10_000)]]


def test_split_chunk_drops_cross_paragraph_suggestion() -> None:
    chunk = [(3, "aaa bbb"), (7, "ccc ddd")]
    sugg = [
        _Sugg(4, 7, "bbb", ["b"], "m"),
        _Sugg(9, 12, "ccc", ["c"], "m"),
        _Sugg(4, 12, "bbb\n\nccc", [], "chevauche"),
    ]
    out = spellcheck._split_chunk_suggestions(chunk, sugg)
    assert [(s.start, s.end) for s in out[3]] == [(4, 7)]
    assert [(s.start, s.end) for s in out[7]] == [(0, 3)]


def test_parse_hunspell_suggestions() -> None:
    output = (
        "@(#) International Ispell Version 3.2.06 (but really Hunspell 1.7.5)\n"
        "& ééé 3 1: été, réé, béé\n\n& fote 1 1: faute\n\n# zzzzq 1\n\n*\n\n"
    )
    assert spellcheck.parse_hunspell_suggestions(output) == {
        "ééé": ["été", "réé", "béé"],
        "fote": ["faute"],
        "zzzzq": [],
    }


def test_looks_like_identifier() -> None:
    assert spellcheck._looks_like_identifier("MQTT")
    assert spellcheck._looks_like_identifier("I2C")
    assert spellcheck._looks_like_identifier("WebSocket")
    assert spellcheck._looks_like_identifier("34465A")
    assert not spellcheck._looks_like_identifier("Vocabulaire")
    assert not spellcheck._looks_like_identifier("fote")
    assert not spellcheck._looks_like_identifier("clang-format")


@pytest.mark.skipif(not HUNSPELL_FR, reason="hunspell fr_FR absent")
def test_hunspell_engine_end_to_end(monkeypatch: pytest.MonkeyPatch, book: tuple[Path, Path]) -> None:
    _, f = book
    r = spellcheck.check_source(SOURCE, f, engine="hunspell")
    assert r.engine == "hunspell"
    found = {SOURCE[i.start : i.end] for i in r.issues}
    assert {"definit", "vocabulair", "deuxieme", "fote"} <= found
    assert "volontair" not in found  # dans \textbf{} masqué
    by = {i.original: i for i in r.issues}
    assert "vocabulaire" in by["vocabulair"].replacements
    # Deuxième passe : tout vient du cache
    r2 = spellcheck.check_source(SOURCE, f, engine="hunspell")
    assert [i.start for i in r2.issues] == [i.start for i in r.issues]


def test_api_rejects_unknown_engine(monkeypatch: pytest.MonkeyPatch, book: tuple[Path, Path]) -> None:
    root, _ = book
    _install(monkeypatch, {})
    client = TestClient(create_app(WebSettings(books_root=root)))
    r = client.post(
        "/api/projects/essai/spellcheck", json={"path": "chapitres/chapitre-01.tex", "text": "x", "engine": "ispell"}
    )
    assert r.status_code == 400


def _fake_dict(directory: Path, name: str) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    (directory / f"{name}.aff").write_text("SET UTF-8\n")
    (directory / f"{name}.dic").write_text("1\nmot\n")


def test_hunspell_dict_found_in_libreoffice_extensions(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """macOS : pas de fr_FR dans les dossiers de hunspell, mais LibreOffice livre dict-fr/fr.aff."""
    ext = tmp_path / "extensions"
    _fake_dict(ext / "dict-fr", "fr")
    _fake_dict(ext / "dict-en", "en_US")
    monkeypatch.setattr(spellcheck, "_HUNSPELL_DIRS", (tmp_path / "vide",))
    monkeypatch.setattr(spellcheck, "_LIBREOFFICE_EXTENSIONS", (ext,))
    assert spellcheck._hunspell_dict("fr") == f"{ext / 'dict-fr' / 'fr'},{ext / 'dict-en' / 'en_US'}"


def test_hunspell_dict_prefers_regional_name_and_falls_back_to_bare_name(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    system = tmp_path / "hunspell"
    _fake_dict(system, "fr_FR")
    monkeypatch.setattr(spellcheck, "_HUNSPELL_DIRS", (system,))
    monkeypatch.setattr(spellcheck, "_LIBREOFFICE_EXTENSIONS", ())
    assert spellcheck._hunspell_dict("fr") == str(system / "fr_FR")
    # Introuvable : le nom seul, hunspell cherchera dans ses propres dossiers.
    assert spellcheck._hunspell_dict("de") == "de_DE"
