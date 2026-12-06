"""Traduction d'un projet : unités et codes LaTeX, glossaire, estimation, lots (modèle simulé), reprise, copie."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import httpx
import pytest

from bookai import ai_client, ai_settings
from bookai.ai_settings import AIProfile
from bookai.translation import build as build_mod
from bookai.translation import engine
from bookai.translation.units import assemble, check, protect, restore, split, units_of
from bookai.translation.workspace import TranslationError, Workspace

CHAPTER = r"""\chapter{Understanding Threat Models}\label{ch:threat}

Threat models matter.\footnote{A note about \emph{threats}.} See Figure~\ref{fig:a} and
\href{https://example.org}{the site}; 50\% of $x^2$ costs \$5.

\begin{codeblock}
$ candump can0   # never translated
\end{codeblock}

\begin{figure}
\centering
\includegraphics{figures/a.png}
\caption{Level 0 inputs}\label{fig:a}
\end{figure}

% a comment line

\begin{itemize}
\item First \textbf{bold} item
\end{itemize}

\begin{equation}
E = mc^2
\end{equation}
"""

MAIN = r"""\documentclass{book}
\usepackage[english]{babel}
\begin{document}
\include{chapitres/01-threat}
\end{document}
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "livre"
    (root / "chapitres").mkdir(parents=True)
    (root / "book.toml").write_text(
        '[project]\nname = "Car Book"\nlanguage = "en"\n\n[latex]\nmain = "livre.tex"\n\n'
        '[library]\ntitle = "Car Book"\n',
        encoding="utf-8",
    )
    (root / "livre.tex").write_text(MAIN, encoding="utf-8")
    (root / "chapitres" / "01-threat.tex").write_text(CHAPTER, encoding="utf-8")
    (root / "figures").mkdir()
    (root / "figures" / "a.png").write_bytes(b"\x89PNG")
    return root


def profile(provider: str = "anthropic", **kw: Any) -> AIProfile:
    base = {"input_price": 2.0, "output_price": 10.0} if provider != "ollama" else {}
    return AIProfile(
        id=kw.pop("id", provider), label=kw.pop("label", provider), provider=provider, model="m", **base, **kw
    )


def fake_translator(prefix: str = "FR ", refuse: bool = False, damage: bool = False) -> Any:
    """Modèle simulé : « traduit » chaque paragraphe numéroté en préfixant son texte, codes intacts."""
    calls: list[str] = []

    def caller(_p: AIProfile, _k: str, _system: str, messages: list[dict[str, str]]) -> ai_client.ChatReply:
        user = messages[-1]["content"]
        calls.append(user)
        if refuse:
            return ai_client.ChatReply(
                text="", complete=False, refused=True, usage={"input_tokens": 10, "output_tokens": 0}
            )
        body = user.split("Paragraphes à traduire :\n", 1)[1]
        parts = re.findall(r"^\[\[(\d+)\]\] (.*?)(?=^\[\[\d+\]\]|\Z)", body, re.DOTALL | re.MULTILINE)
        out = []
        for n, text in parts:
            text = text.strip()
            if damage and n == "1":
                text = re.sub(r"<x\d+/>", "", text, count=1)
            out.append(f"[[{n}]] {prefix}{text}")
        return ai_client.ChatReply(
            text="\n".join(out), complete=True, usage={"input_tokens": 1000, "output_tokens": 500}
        )

    caller.calls = calls  # type: ignore[attr-defined]
    return caller


# ----------------------------------------------------------------------------- unités et codes
@pytest.mark.unit
class TestUnits:
    def test_split_is_lossless_and_skips_code_and_math(self) -> None:
        segments = split(CHAPTER)
        assert "".join(s.text for s in segments) == CHAPTER
        units = [s.unit for s in segments if s.unit]
        joined = " ".join(u.source for u in units)
        assert "candump" not in joined and "mc^2" not in joined and "a comment" not in joined
        assert len(units) == 4  # titre, paragraphe, figure (légende), liste ; ni code, ni maths, ni commentaire

    def test_protect_keeps_text_of_text_commands(self) -> None:
        masked, codes = protect(
            r"Use \texttt{candump} with \emph{great \textbf{care}}, see~\ref{x}.\footnote{A \emph{note}.}"
        )
        assert masked == "Use <x1/> with <g2>great <g3>care</g3></g2>, see<x4/><x5/>.<g6>A <g7>note</g7>.</g6>"
        assert codes["x1"] == r"\texttt{candump}" and codes["g6"] == r"\footnote{"
        assert (
            restore(masked, codes)
            == r"Use \texttt{candump} with \emph{great \textbf{care}}, see~\ref{x}.\footnote{A \emph{note}.}"
        )

    def test_href_url_is_opaque_and_its_text_translatable(self) -> None:
        masked, codes = protect(r"\href{https://a.org/x_y}{the site} and 50\% of \(x\) % note" + "\nend")
        assert masked.startswith("<g1>the site</g1> and 50<x2/> of <x3/> <x4/>end")
        assert codes["g1"] == r"\href{https://a.org/x_y}{"
        assert codes["x4"] == "% note\n"

    def test_check_detects_missing_duplicated_and_misnested_codes(self) -> None:
        _m, codes = protect(r"See \ref{a} and \emph{b \textbf{c}}")
        assert check("Voir <x1/> et <g2>b <g3>c</g3></g2>", codes) == []
        assert check("Voir <g2>b <g3>c</g3></g2>", codes) == ["<x1/> absent"]
        assert "<x1/> en double" in check("<x1/> <x1/> <g2>b <g3>c</g3></g2>", codes)
        assert "paire <g2> mal imbriquée" in check("<x1/> <g2>b <g3>c</g2></g3>", codes)
        assert check("<x1/> <x9/> <g2>b <g3>c</g3></g2>", codes) == ["code inconnu <x9/>"]

    def test_moved_codes_are_accepted(self) -> None:
        masked, codes = protect(r"\emph{red} car")
        assert check("voiture <g1>rouge</g1>", codes) == []
        assert restore("voiture <g1>rouge</g1>", codes) == r"voiture \emph{rouge}"

    def test_unit_keys_are_stable_and_unique(self) -> None:
        text = "Summary\n\nBody.\n\nSummary\n"
        keys = [u.key for u in units_of(text)]
        assert len(set(keys)) == 3 and keys[0][:12] == keys[2][:12]
        assert keys == [u.key for u in units_of(text)]

    def test_assemble_replaces_translated_units_only(self) -> None:
        segments = split("One.\n\nTwo.\n")
        first = segments[0].unit
        assert first is not None
        text, done, missing = assemble(segments, {first.key: "Un."})
        assert (text, done, missing) == ("Un.\n\nTwo.\n", 1, 1)


# ----------------------------------------------------------------------------- espace de travail
@pytest.mark.unit
class TestWorkspace:
    def test_files_in_document_order_and_defaults(self, project: Path) -> None:
        ws = Workspace(project, "fr")
        assert ws.tex_files() == ["livre.tex", "chapitres/01-threat.tex"]
        ws.ensure()
        assert ws.glossary_path.is_file() and ws.style_path.is_file()
        assert ws.style()  # décisions par défaut, sans les commentaires
        assert ws.source_lang == "en"

    def test_glossary_relevant_terms_only(self, project: Path) -> None:
        ws = Workspace(project, "fr")
        ws.save_glossary('keep = ["CAN"]\n[terms]\n"threat model" = "modèle de menace"\n"firmware" = "micrologiciel"\n')
        prompt = ws.glossary().prompt("Threat models and the CAN bus")
        assert "threat model → modèle de menace" in prompt and "CAN" in prompt and "firmware" not in prompt
        with pytest.raises(TranslationError, match="TOML invalide"):
            ws.save_glossary("[terms\n")

    def test_bad_language_and_paths(self, project: Path) -> None:
        with pytest.raises(TranslationError):
            Workspace(project, "../x")
        with pytest.raises(TranslationError, match="hors du projet"):
            Workspace(project, "fr").check_file("../../etc/passwd.tex")


# ----------------------------------------------------------------------------- estimation et lots
@pytest.mark.unit
class TestEngine:
    def test_estimate_counts_and_prices(self, project: Path) -> None:
        ws = Workspace(project, "fr")
        est = engine.estimate(ws, profile())
        assert est.units == 4 and est.batches == 1 and est.usd > 0
        assert est.files == ["chapitres/01-threat.tex"]
        assert engine.estimate(ws, profile("ollama")).usd == 0
        with pytest.raises(TranslationError, match="tarifs"):
            engine.estimate(ws, AIProfile(id="x", label="x", provider="openai", model="m"))

    def test_run_translates_saves_and_resumes(self, project: Path) -> None:
        ws = Workspace(project, "fr")
        caller = fake_translator()
        result = engine.run(ws, [(profile(), "k")], max_usd=5, caller=caller)
        assert (result.translated, result.invalid, result.missing) == (4, 0, 0)
        assert result.usd == pytest.approx((1000 * 2 + 500 * 10) / 1e6)
        saved = ws.load_units("chapitres/01-threat.tex")
        assert any(
            v["latex"].startswith(r"FR Threat models matter.\footnote{A note about \emph{threats}.}")
            for v in saved.values()
        )
        assert all(v["status"] == "ia" for v in saved.values())
        # le prompt contient la fiche de style, jamais le code
        assert "Fiche de style" in caller.calls[0] and "candump" not in caller.calls[0]
        # reprise : plus rien à envoyer
        again = engine.run(ws, [(profile(), "k")], max_usd=5, caller=fake_translator())
        assert again.batches == 0 and engine.estimate(ws, profile()).units == 0
        assert json.loads(ws.journal_path.read_text())["spent_usd"] > 0

    def test_invalid_codes_are_rejected_and_retried_later(self, project: Path) -> None:
        ws = Workspace(project, "fr")
        result = engine.run(ws, [(profile(), "k")], max_usd=5, caller=fake_translator(damage=True))
        assert result.invalid == 1 and result.translated == 3
        assert "absent" in result.problems[0]
        assert engine.estimate(ws, profile()).units == 1

    def test_ceiling_stops_before_sending(self, project: Path) -> None:
        ws = Workspace(project, "fr")
        caller = fake_translator()
        result = engine.run(ws, [(profile(), "k")], max_usd=0.000001, caller=caller)
        assert result.batches == 0 and "plafond" in result.stopped and caller.calls == []

    def test_refusal_falls_back_to_next_model(self, project: Path) -> None:
        ws = Workspace(project, "fr")
        refusing, fallback = fake_translator(refuse=True), fake_translator(prefix="FB ")

        def chain_caller(p: AIProfile, k: str, s: str, m: list[dict[str, str]]) -> ai_client.ChatReply:
            return (refusing if p.id == "fable" else fallback)(p, k, s, m)

        chain = [(profile(id="fable", label="Fable"), "k"), (profile(id="sonnet", label="Sonnet"), "k")]
        result = engine.run(ws, chain, max_usd=5, caller=chain_caller)
        assert result.translated == 4 and result.refusals == ["Fable a refusé le lot 1"]
        assert all(v["latex"].startswith("FB ") for v in ws.load_units("chapitres/01-threat.tex").values())

    def test_retranslate_one_unit_with_instruction(self, project: Path) -> None:
        ws = Workspace(project, "fr")
        unit = units_of((project / "chapitres/01-threat.tex").read_text())[0]
        caller = fake_translator(prefix="Nouveau ")
        proposal = engine.retranslate(
            ws, profile(), "k", "chapitres/01-threat.tex", unit.key, "plus court", caller=caller
        )
        assert proposal["latex"].startswith(r"Nouveau \chapter{Understanding")
        assert "plus court" in caller.calls[0]
        assert ws.load_units("chapitres/01-threat.tex") == {}  # une proposition n'est pas enregistrée
        est = engine.estimate_one(ws, profile(), "chapitres/01-threat.tex", unit.key, "plus court")
        assert est["usd"] > 0

    def test_parse_answer(self) -> None:
        assert engine.parse_answer("[[1]] Un\n\n[[2]] Deux\nsuite\n[[9]] hors", 2) == {1: "Un", 2: "Deux\nsuite"}


# ----------------------------------------------------------------------------- traduction dans le projet
@pytest.mark.unit
def test_build_writes_translation_inside_the_project(project: Path) -> None:
    ws = Workspace(project, "fr")
    engine.run(ws, [(profile(), "k")], max_usd=5, caller=fake_translator())
    result = build_mod.build(ws, compile_pdf=False)
    assert (result.main, result.pdf) == ("livre-fr.tex", "livre-fr.pdf")
    chapter = (project / "traduction/fr/chapitres/01-threat.tex").read_text()
    assert "FR \\chapter{Understanding Threat Models}\\label{ch:threat}" in chapter
    assert "$ candump can0   # never translated" in chapter
    main = (project / "livre-fr.tex").read_text()
    assert "\\usepackage[english,french]{babel}" in main  # français = langue principale (dernière option)
    assert "\\include{traduction/fr/chapitres/01-threat}" in main
    assert "\\providecommand{\\BookaiVO}" in main.split("\\begin{document}")[0]
    # l'original n'est pas touché, et la traduction n'est pas prise pour une source
    assert (project / "livre.tex").read_text() == MAIN
    assert ws.tex_files() == ["livre.tex", "chapitres/01-threat.tex"]
    assert result.missing == 0 and result.translated == 4
    from bookai.config import load_book_toml

    entry = load_book_toml(project / "book.toml").translations[0]
    assert (entry.lang, entry.main, entry.pdf, entry.models) == ("fr", "livre-fr.tex", "livre-fr.pdf", ["m"])
    assert (entry.translated, entry.total, entry.untranslated) == (4, 4, "couleur")
    assert not (project.parent / "livre-fr").exists()  # plus de copie séparée


@pytest.mark.unit
def test_untranslated_paragraphs_fall_back_to_marked_original(project: Path) -> None:
    ws = Workspace(project, "fr")
    result = build_mod.build(ws, compile_pdf=False)
    assert result.translated == 0 and result.missing == 4
    chapter = (project / "traduction/fr/chapitres/01-threat.tex").read_text()
    assert "\\BookaiVO{}Threat models matter." in chapter and chapter.count("\\BookaiVOfin{}") == 4
    assert "\\BookaiVO{}\\begin{codeblock}" not in chapter  # le code n'est jamais marqué
    build_mod.build(ws, compile_pdf=False, untranslated="aucun")
    assert "BookaiVO" not in (project / "traduction/fr/chapitres/01-threat.tex").read_text()
    assert 'untranslated = "aucun"' in (project / "book.toml").read_text()
    build_mod.build(ws, compile_pdf=False)  # le réglage enregistré est repris
    assert "BookaiVO" not in (project / "traduction/fr/chapitres/01-threat.tex").read_text()
    with pytest.raises(TranslationError, match="Marque inconnue"):
        build_mod.build(ws, compile_pdf=False, untranslated="fluo")


@pytest.mark.unit
def test_hand_edited_translated_file_is_kept(project: Path) -> None:
    ws = Workspace(project, "fr")
    build_mod.build(ws, compile_pdf=False)
    target = project / "traduction/fr/chapitres/01-threat.tex"
    target.write_text("% retouché\n" + target.read_text())
    result = build_mod.build(ws, compile_pdf=False)
    assert result.kept == ["traduction/fr/chapitres/01-threat.tex"]
    assert target.read_text().startswith("% retouché") and "modifié(s) à la main" in result.warnings[0]
    target.unlink()
    assert build_mod.build(ws, compile_pdf=False).kept == []


@pytest.mark.unit
def test_old_separate_copy_is_left_alone_and_reported(project: Path) -> None:
    old = project.parent / "livre-fr"
    old.mkdir()
    (old / ".bookai-traduction").write_text("source = 'livre'\n")
    (old / "book.toml").write_text("[project]\nname='x'\n")
    result = build_mod.build(Workspace(project, "fr"), compile_pdf=False)
    assert any("ancienne copie séparée" in w for w in result.warnings)
    assert (old / "book.toml").read_text() == "[project]\nname='x'\n"


@pytest.mark.unit
def test_language_added_when_babel_comes_from_a_style(project: Path) -> None:
    (project / "livre.tex").write_text(
        "\\documentclass{book}\n\\usepackage{livre-commun}\n\\begin{document}\nHello.\n\\end{document}\n"
    )
    build_mod.build(Workspace(project, "fr"), compile_pdf=False)
    main = (project / "livre-fr.tex").read_text()
    assert "\\PassOptionsToPackage{french}{babel}" in main and "\\AtBeginDocument{\\selectlanguage{french}}" in main


@pytest.mark.unit
def test_sections_read_from_aux_files(tmp_path: Path) -> None:
    (tmp_path / "livre-fr.aux").write_text(
        "\\relax\n\\@input{traduction/fr/chapitres/01.aux}\n\\newlabel{fig:a}{{1.1}{3}{Une figure}{figure.1.1}{}}\n"
    )
    (tmp_path / "traduction/fr/chapitres").mkdir(parents=True)
    (tmp_path / "traduction/fr/chapitres/01.aux").write_text(
        "\\newlabel{ch:threat}{{1}{1}{Comprendre {\\emph{les}} menaces}{chapter.1}{}}\n"
        "\\newlabel{s:a}{{1.1}{2}{Modèle}{section.1.1}{}}\n"
        "\\newlabel{x@cref}{{[chapter][1][]1}{[1][1][]1}}\n"
    )
    found = build_mod.sections(tmp_path, "livre-fr.tex")
    assert [s["label"] for s in found] == ["ch:threat", "s:a"]
    assert found[0] == {
        "label": "ch:threat",
        "number": "1",
        "page": "1",
        "title": "Comprendre {\\emph{les}} menaces",
        "anchor": "chapter.1",
    }


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(
    __import__("shutil").which("latexmk") is None or __import__("shutil").which("lualatex") is None,
    reason="TeX Live absent",
)
def test_translated_pdf_compiles_next_to_original(project: Path) -> None:
    (project / "livre.tex").write_text(
        "\\documentclass{book}\n\\usepackage[english]{babel}\n\\usepackage{hyperref}\n\\title{Car Book}\n"
        "\\begin{document}\n\\include{chapitres/01-threat}\n\\end{document}\n"
    )
    (project / "chapitres/01-threat.tex").write_text(
        "\\chapter{Threat Models}\\label{ch:threat}\n\nOne paragraph.\n\nAnother one.\n"
    )
    toml = (
        (project / "book.toml")
        .read_text()
        .replace('main = "livre.tex"', 'main = "livre.tex"\ncommand = "latexmk -lualatex"')
    )
    (project / "book.toml").write_text(toml)
    ws = Workspace(project, "fr")
    engine.run(ws, [(profile(), "k")], max_usd=5, files=["chapitres/01-threat.tex"], caller=fake_translator())
    unit = units_of((project / "chapitres/01-threat.tex").read_text())[2]
    units = ws.load_units("chapitres/01-threat.tex")
    units.pop(unit.key)  # un paragraphe reste à traduire : marqué, le PDF compile quand même
    ws.save_units("chapitres/01-threat.tex", units)
    result = build_mod.build(ws)
    assert result.compiled, result.log_tail
    assert (project / "livre-fr.pdf").is_file()
    found = build_mod.sections(project, "livre-fr.tex")
    assert [s["label"] for s in found] == ["ch:threat"] and found[0]["anchor"].startswith("chapter")


# ----------------------------------------------------------------------------- client HTTP partagé
@pytest.mark.unit
@pytest.mark.parametrize(
    ("provider", "reply", "refused"),
    [
        ("anthropic", {"stop_reason": "refusal", "content": []}, True),
        ("anthropic", {"stop_reason": "end_turn", "content": [{"type": "text", "text": "ok"}]}, False),
        ("compatible", {"choices": [{"finish_reason": "content_filter", "message": {"content": ""}}]}, True),
        ("ollama", {"done": True, "done_reason": "stop", "message": {"content": "ok"}}, False),
    ],
)
def test_ai_client_detects_refusals(
    monkeypatch: pytest.MonkeyPatch, provider: str, reply: dict[str, Any], refused: bool
) -> None:
    client_class = httpx.Client
    monkeypatch.setattr(
        ai_client.httpx,
        "Client",
        lambda **kw: client_class(transport=httpx.MockTransport(lambda _r: httpx.Response(200, json=reply)), **kw),
    )
    p = AIProfile(id="t", label="t", provider=provider, model="m", base_url="http://localhost:9")  # type: ignore[arg-type]
    assert ai_client.chat(p, "k", "sys", [{"role": "user", "content": "x"}]).refused is refused


# ----------------------------------------------------------------------------- API et CLI
@pytest.fixture
def client(project: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from fastapi.testclient import TestClient

    from bookai.web.server import create_app
    from bookai.web.settings import WebSettings

    monkeypatch.setattr(
        ai_settings, "load", lambda: ai_settings.AISettings(profiles=[profile(id="claude", label="Claude")])
    )
    monkeypatch.setattr(ai_settings, "key_for", lambda _p: "secret")
    return TestClient(create_app(WebSettings(books_root=project.parent)))


@pytest.mark.api
def test_api_full_cycle(client: Any, project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    caller = fake_translator()
    original_run = engine.run
    monkeypatch.setattr(engine, "run", lambda ws, chain, **kw: original_run(ws, chain, caller=caller, **kw))

    models = client.get("/api/translation/models").json()
    assert models["providers"]["anthropic"]["keys"].startswith("https://console.anthropic.com")
    assert models["profiles"][0]["key_set"] is True and "secret" not in json.dumps(models)
    assert {m["model"] for m in models["claude"]} >= {"claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5-5"}

    status = client.get("/api/projects/livre/translation?lang=fr").json()
    assert status["files"][0]["file"] == "chapitres/01-threat.tex" and status["files"][0]["done"] == 0
    assert "[terms]" in status["glossary"]

    est = client.post("/api/projects/livre/translation/estimate", json={"profile_id": "claude"}).json()
    assert est["units"] == 4
    assert (
        client.post("/api/projects/livre/translation/run", json={"profile_id": "claude", "max_usd": 1}).status_code
        == 400
    )
    run = client.post(
        "/api/projects/livre/translation/run", json={"profile_id": "claude", "max_usd": 1, "confirm": True}
    )
    assert run.status_code == 200 and run.json()["translated"] == 4

    rows = client.get("/api/projects/livre/translation/units", params={"file": "chapitres/01-threat.tex"}).json()[
        "units"
    ]
    first = rows[0]
    assert first["translation"].startswith("FR \\chapter{")
    edit = client.put(
        "/api/projects/livre/translation/units",
        params={"file": "chapitres/01-threat.tex"},
        json={"key": first["key"], "translation": r"\chapter{Comprendre les modèles de menace}\label{ch:threat}"},
    )
    assert edit.status_code == 200 and edit.json()["warning"] == ""
    bad = client.put(
        "/api/projects/livre/translation/units",
        params={"file": "chapitres/01-threat.tex"},
        json={"key": first["key"], "translation": r"\chapter{oups"},
    )
    assert bad.status_code == 400

    built = client.post("/api/projects/livre/translation/build", json={"lang": "fr", "compile": False}).json()
    assert built["pdf"] == "livre-fr.pdf" and built["translated"] == 4 and built["compiled"] is None
    chapter = (project / "traduction/fr/chapitres/01-threat.tex").read_text()
    assert r"\chapter{Comprendre les modèles de menace}" in chapter
    detail = client.get("/api/projects/livre").json()
    assert detail["translations"][0]["lang"] == "fr" and detail["translations"][0]["pdf"] == "livre-fr.pdf"
    assert detail["translations"][0]["pdf_exists"] is False
    assert client.get("/api/projects/livre-fr").status_code == 404

    assert client.get("/api/projects/livre/translation/units", params={"file": "../x.tex"}).status_code == 404
    assert client.put("/api/projects/livre/translation/glossary", json={"text": "[terms\n"}).status_code == 400


@pytest.mark.unit
def test_cli_estimate_never_sends_without_yes(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from typer.testing import CliRunner

    from bookai.cli import app

    monkeypatch.setattr(ai_settings, "load", lambda: ai_settings.AISettings(profiles=[profile(id="claude")]))
    monkeypatch.setattr(ai_settings, "key_for", lambda _p: "secret")
    monkeypatch.setattr(ai_client, "chat", lambda *a, **k: pytest.fail("aucun envoi sans --yes"))
    runner = CliRunner()
    r = runner.invoke(app, ["translate", "run", "-p", str(project), "--profile", "claude"])
    assert r.exit_code == 0, r.output
    assert "Rien n'est envoyé sans --yes" in r.output
    r = runner.invoke(app, ["translate", "status", "-p", str(project)])
    assert "0/4" in r.output
    r = runner.invoke(app, ["translate", "estimate", "-p", str(project), "--profile", "inconnu"])
    assert r.exit_code == 1


@pytest.mark.unit
def test_main_file_preamble_only_title_is_translatable() -> None:
    main = (
        "\\documentclass{book}\n\\usepackage[english]{babel}\n\\title{The Book}\n\\author{Ada}\n"
        "\\begin{document}\nHello world.\n\\end{document}\n"
    )
    units = units_of(main)
    assert [u.source for u in units] == ["\\title{The Book}", "Hello world.\n\\end{document}"]
    title = units[0]
    assert title.strict and title.masked == "<g1>The Book</g1>"
    assert check("<g1>Le livre</g1>", title.codes, title.strict) == []
    assert check("<g1>Le livre</g1> é", title.codes, title.strict) == ["texte hors des balises dans le préambule"]
    assert "".join(s.text for s in split(main)) == main


# ----------------------------------------------------------------------------- choix du modèle, comparaison des coûts
@pytest.mark.unit
class TestModelChoice:
    def test_override_takes_table_prices_and_keeps_key_settings(self) -> None:
        from bookai.translation.catalog import profile_for_model

        base = profile(id="claude", label="Claude", base_url="https://proxy.example")
        base = base.model_copy(update={"model": "claude-haiku-5-5", "input_price": 0.1, "output_price": 0.5})
        fable = profile_for_model(base, "claude-fable-5-2")
        assert (fable.model, fable.input_price, fable.output_price) == ("claude-fable-5-2", 8.0, 40.0)
        assert fable.base_url == "https://proxy.example" and fable.id == "claude"
        assert profile_for_model(base, None) is base
        assert profile_for_model(base, "claude-haiku-5-5").input_price == 0.1  # tarif du profil pour son modèle

    def test_unknown_price_is_refused_unless_given(self) -> None:
        from bookai.translation.catalog import profile_for_model

        base = profile(id="claude").model_copy(update={"model": "claude-haiku-5-5"})
        with pytest.raises(TranslationError, match="Tarif inconnu"):
            profile_for_model(base, "claude-new-9")
        given = profile_for_model(base, "claude-new-9", input_price=3, output_price=15)
        assert (given.input_price, given.output_price) == (3, 15)
        local = profile_for_model(profile("ollama"), "qwen3:8b")
        assert local.model == "qwen3:8b" and local.input_price is None

    def test_default_fallbacks_for_claude_models(self) -> None:
        from bookai.translation.catalog import default_fallbacks

        assert default_fallbacks("claude-fable-5-2") == ["claude-sonnet-5-5", "claude-haiku-5-5"]
        assert default_fallbacks("claude-haiku-5-5") == []
        assert default_fallbacks("gpt-5") == []


@pytest.fixture
def haiku_client(project: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    """Le cas de l'utilisateur : un seul profil Anthropic, réglé sur Haiku 5.5, avec une clé."""
    from fastapi.testclient import TestClient

    from bookai.web.server import create_app
    from bookai.web.settings import WebSettings

    claude = AIProfile(
        id="claude", label="Claude", provider="anthropic", model="claude-haiku-5-5", input_price=0.1, output_price=0.5
    )
    monkeypatch.setattr(ai_settings, "load", lambda: ai_settings.AISettings(profiles=[claude]))
    monkeypatch.setattr(ai_settings, "key_for", lambda _p: "secret")
    return TestClient(create_app(WebSettings(books_root=project.parent)))


@pytest.mark.api
def test_api_estimate_compares_suggested_models(haiku_client: Any) -> None:
    r = haiku_client.post(
        "/api/projects/livre/translation/estimate/compare",
        json={"profile_id": "claude", "files": ["chapitres/01-threat.tex"]},
    )
    assert r.status_code == 200, r.text
    rows = r.json()["estimates"]
    by_model = {row["model"]: row for row in rows}
    assert list(by_model)[:4] == ["claude-fable-5-2", "claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5"]
    costs = [by_model[m]["usd"] for m in list(by_model)[:4]]
    assert costs == sorted(costs, reverse=True) and costs[-1] > 0
    assert by_model["claude-fable-5-2"]["units"] == 4 and by_model["claude-fable-5-2"]["input_tokens"] > 0
    assert by_model["claude-fable-5-2"]["label"] == "Claude Fable 5.2"
    assert by_model["claude-haiku-5-5"]["current"] is True  # modèle du profil


@pytest.mark.api
def test_api_estimate_and_run_with_overridden_model(
    haiku_client: Any, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []
    fake = fake_translator()

    def caller(p: AIProfile, k: str, s: str, m: list[dict[str, str]]) -> ai_client.ChatReply:
        seen.append(f"{p.model}|{k}")
        return fake(p, k, s, m)

    original_run = engine.run
    monkeypatch.setattr(engine, "run", lambda ws, chain, **kw: original_run(ws, chain, caller=caller, **kw))
    base = haiku_client.post("/api/projects/livre/translation/estimate", json={"profile_id": "claude"}).json()
    fable = haiku_client.post(
        "/api/projects/livre/translation/estimate", json={"profile_id": "claude", "model": "claude-fable-5-2"}
    ).json()
    assert fable["usd"] > base["usd"] * 50 and fable["model"] == "claude-fable-5-2"
    run = haiku_client.post(
        "/api/projects/livre/translation/run",
        json={"profile_id": "claude", "model": "claude-fable-5-2", "max_usd": 1, "confirm": True},
    )
    assert run.status_code == 200, run.text
    assert run.json()["translated"] == 4 and run.json()["usd"] > 0
    assert seen == ["claude-fable-5-2|secret"]
    units = ws_units(project)
    assert {u["model"] for u in units.values()} == {"claude-fable-5-2"}


def ws_units(project: Path) -> dict[str, Any]:
    return Workspace(project, "fr").load_units("chapitres/01-threat.tex")


@pytest.mark.api
def test_api_run_falls_back_to_catalog_models_with_same_key(
    haiku_client: Any, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    refusing, ok = fake_translator(refuse=True), fake_translator(prefix="S ")
    seen: list[str] = []

    def caller(p: AIProfile, k: str, s: str, m: list[dict[str, str]]) -> ai_client.ChatReply:
        seen.append(p.model)
        return (refusing if p.model == "claude-fable-5-2" else ok)(p, k, s, m)

    original_run = engine.run
    monkeypatch.setattr(engine, "run", lambda ws, chain, **kw: original_run(ws, chain, caller=caller, **kw))
    run = haiku_client.post(
        "/api/projects/livre/translation/run",
        json={"profile_id": "claude", "model": "claude-fable-5-2", "max_usd": 1, "confirm": True},
    ).json()
    assert seen == ["claude-fable-5-2", "claude-sonnet-5-5"]
    assert run["translated"] == 4 and run["refusals"]
    assert {u["model"] for u in ws_units(project).values()} == {"claude-sonnet-5-5"}


@pytest.mark.api
def test_api_unknown_model_price_and_zero_ceiling(haiku_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    unknown = haiku_client.post(
        "/api/projects/livre/translation/estimate", json={"profile_id": "claude", "model": "claude-new-9"}
    )
    assert unknown.status_code == 400 and "Tarif inconnu" in unknown.json()["detail"]
    priced = haiku_client.post(
        "/api/projects/livre/translation/estimate",
        json={"profile_id": "claude", "model": "claude-new-9", "input_price": 3, "output_price": 15},
    )
    assert priced.status_code == 200 and priced.json()["usd"] > 0
    monkeypatch.setattr(ai_client, "chat", lambda *a, **k: pytest.fail("rien ne part au-delà du plafond"))
    zero = haiku_client.post(
        "/api/projects/livre/translation/run",
        json={"profile_id": "claude", "model": "claude-opus-5-5", "max_usd": 0, "confirm": True},
    ).json()
    assert zero["batches"] == 0 and "plafond" in zero["stopped"]


@pytest.mark.api
def test_api_unit_estimate_and_retranslate_with_model(
    haiku_client: Any, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    unit = units_of((project / "chapitres/01-threat.tex").read_text())[1]
    body = {"profile_id": "claude", "file": "chapitres/01-threat.tex", "key": unit.key, "instruction": "plus court"}
    cheap = haiku_client.post("/api/projects/livre/translation/unit/estimate", json=body).json()
    dear = haiku_client.post(
        "/api/projects/livre/translation/unit/estimate", json={**body, "model": "claude-opus-5-5"}
    ).json()
    assert dear["usd"] > cheap["usd"] > 0 and dear["model"] == "claude-opus-5-5"
    fake = fake_translator(prefix="Court ")
    seen: list[str] = []

    def caller(p: AIProfile, k: str, s: str, m: list[dict[str, str]]) -> ai_client.ChatReply:
        seen.append(p.model)
        return fake(p, k, s, m)

    original = engine.retranslate
    monkeypatch.setattr(engine, "retranslate", lambda *a, **kw: original(*a, caller=caller, **kw))
    r = haiku_client.post(
        "/api/projects/livre/translation/unit/retranslate", json={**body, "model": "claude-opus-5-5", "confirm": True}
    )
    assert r.status_code == 200, r.text
    assert r.json()["model"] == "claude-opus-5-5" and seen == ["claude-opus-5-5"]


@pytest.mark.api
def test_api_live_models_of_a_profile(haiku_client: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from bookai import ai_models

    calls: list[tuple[str, str, str]] = []

    def fake_list(provider: str, base_url: str, key: str) -> list[ai_models.ModelInfo]:
        calls.append((provider, base_url, key))
        return [ai_models.ModelInfo(id="claude-fable-5-2", label="Claude Fable 5.2", input_price=8, output_price=40)]

    monkeypatch.setattr(ai_models, "list_models", fake_list)
    r = haiku_client.get("/api/translation/profiles/claude/models")
    assert r.status_code == 200
    assert r.json()["models"][0]["id"] == "claude-fable-5-2" and calls == [("anthropic", "", "secret")]
    assert "secret" not in r.text

    def failing(*_a: Any) -> list[ai_models.ModelInfo]:
        raise ai_models.ModelListError("Fournisseur injoignable (ConnectError)")

    monkeypatch.setattr(ai_models, "list_models", failing)
    r = haiku_client.get("/api/translation/profiles/claude/models")
    assert r.status_code == 502 and "injoignable" in r.json()["detail"]


@pytest.mark.unit
def test_cli_estimate_with_model_override(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from typer.testing import CliRunner

    from bookai.cli import app

    claude = AIProfile(
        id="claude", label="Claude", provider="anthropic", model="claude-haiku-5-5", input_price=0.1, output_price=0.5
    )
    monkeypatch.setattr(ai_settings, "load", lambda: ai_settings.AISettings(profiles=[claude]))
    monkeypatch.setattr(ai_settings, "key_for", lambda _p: "secret")
    runner = CliRunner()
    args = ["translate", "estimate", "-p", str(project), "--profile", "claude"]
    cheap = runner.invoke(app, args)
    dear = runner.invoke(app, [*args, "--model", "claude-fable-5-2"])
    assert cheap.exit_code == 0 and dear.exit_code == 0, dear.output

    def usd(out: str) -> float:
        return float(re.search(r"~([0-9.]+) \$", out).group(1))  # type: ignore[union-attr]

    assert usd(dear.output) > usd(cheap.output)
    bad = runner.invoke(app, [*args, "--model", "claude-new-9"])
    assert bad.exit_code == 1 and "Tarif inconnu" in bad.output


@pytest.mark.api
def test_api_compare_keeps_going_when_a_model_has_no_price(haiku_client: Any) -> None:
    rows = haiku_client.post(
        "/api/projects/livre/translation/estimate/compare", json={"profile_id": "claude", "model": "claude-new-9"}
    ).json()["estimates"]
    by_model = {r["model"]: r for r in rows}
    assert "Tarif inconnu" in by_model["claude-new-9"]["error"] and by_model["claude-new-9"]["chosen"]
    assert by_model["claude-opus-5-5"]["usd"] > 0


@pytest.mark.api
def test_api_status_compare_and_compile_with_translations(
    haiku_client: Any, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from bookai.compile_runner import CompileResult

    st = haiku_client.get("/api/projects/livre/translation?lang=fr").json()
    assert (st["main"], st["pdf"], st["pdf_exists"], st["original_pdf"]) == (
        "livre-fr.tex",
        "livre-fr.pdf",
        False,
        "livre.pdf",
    )
    built = haiku_client.post("/api/projects/livre/translation/build", json={"lang": "fr", "compile": False})
    assert built.status_code == 200 and built.json()["missing"] == 4
    for name, label in (("livre", "chapter.1"), ("livre-fr", "chapter.1")):
        (project / f"{name}.aux").write_text(f"\\newlabel{{ch:threat}}{{{{1}}{{1}}{{T}}{{{label}}}{{}}}}\n")
    (project / "livre.pdf").write_bytes(b"%PDF")
    cmp = haiku_client.get("/api/projects/livre/translation/compare?lang=fr").json()
    assert cmp["original"]["exists"] is True and cmp["translated"]["exists"] is False
    assert cmp["original"]["sections"][0]["label"] == cmp["translated"]["sections"][0]["label"] == "ch:threat"

    compiled: list[str] = []

    def fake_latexmk(main: Path, *_a: Any, **_k: Any) -> CompileResult:
        compiled.append(main.name)
        main.with_suffix(".pdf").write_bytes(b"%PDF")
        return CompileResult(
            success=True, duration_seconds=1.0, return_code=0, log_tail="ok", pdf_name=main.stem + ".pdf"
        )

    monkeypatch.setattr("bookai.web.routes.compile.run_latexmk_variant", fake_latexmk)
    monkeypatch.setattr("bookai.compile_runner.run_latexmk", fake_latexmk)
    monkeypatch.setattr("bookai.web.routes.compile.latexmk_available", lambda: True)
    r = haiku_client.post("/api/projects/livre/compile", json={"variant": "standard", "translations": True}).json()
    assert compiled == ["livre.tex", "livre-fr.tex"]
    assert r["success"] is True and r["translations"][0]["pdf_path"] == "livre-fr.pdf"
    compiled.clear()
    haiku_client.post("/api/projects/livre/compile", json={"variant": "standard"})
    assert compiled == ["livre.tex"]  # par défaut, l'original seul
    detail = haiku_client.get("/api/projects/livre").json()
    assert detail["pdf"] == "livre.pdf" and detail["translations"][0]["pdf_exists"] is True


@pytest.mark.unit
def test_cli_translate_build_and_compile_translations(project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from typer.testing import CliRunner

    from bookai.cli import app
    from bookai.compile_runner import CompileResult

    runner = CliRunner()
    r = runner.invoke(app, ["translate", "build", "-p", str(project), "--no-compile", "--marque", "marge"])
    assert r.exit_code == 0, r.output
    assert "livre-fr.tex" in r.output and (project / "traduction/fr/chapitres/01-threat.tex").is_file()
    assert "\\marginpar" in (project / "livre-fr.tex").read_text()

    compiled: list[str] = []

    def fake_latexmk(main: Path, *_a: Any, **_k: Any) -> CompileResult:
        compiled.append(main.name)
        return CompileResult(
            success=True, duration_seconds=1.0, return_code=0, log_tail="", pdf_name=main.stem + ".pdf"
        )

    monkeypatch.setattr("bookai.commands.compile_cmd.run_latexmk_variant", fake_latexmk)
    monkeypatch.setattr("bookai.compile_runner.run_latexmk", fake_latexmk)
    monkeypatch.setattr("bookai.commands.compile_cmd.latexmk_available", lambda: True)
    monkeypatch.chdir(project)
    r = runner.invoke(app, ["compile", "--translations"])
    assert r.exit_code == 0, r.output
    assert compiled == ["livre.tex", "livre-fr.tex"] and "livre-fr.pdf" in r.output
