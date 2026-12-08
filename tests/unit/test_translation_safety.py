"""Caractères spéciaux ajoutés par le modèle (cas réels de la traduction du Car Hacker's Handbook) et suivi
des exécutions (tâche de fond, progression, dernier passage, refus et modèle de remplacement)."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

import pytest

from bookai import ai_client, ai_settings
from bookai.ai_settings import AIProfile
from bookai.translation import build as build_mod
from bookai.translation import engine
from bookai.translation.units import clean_model_text, latex_problems, protect, restore, units_of
from bookai.translation.workspace import Workspace

CHAPTER = r"""\chapter{Rating}\label{ch:r}

The risk rises by \emph{10 percent} for a cost of 1300 dollars.

Only \emph{100 percent} of cars.

Plain paragraph.
"""


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = tmp_path / "livre"
    (root / "chapitres").mkdir(parents=True)
    (root / "book.toml").write_text('[project]\nname = "Car"\nlanguage = "en"\n\n[latex]\nmain = "livre.tex"\n')
    (root / "livre.tex").write_text(
        "\\documentclass{book}\n\\usepackage[english]{babel}\n\\begin{document}\n\\include{chapitres/01}\n"
        "\\end{document}\n"
    )
    (root / "chapitres" / "01.tex").write_text(CHAPTER)
    return root


def profile(pid: str = "claude", label: str = "Claude", model: str = "m") -> AIProfile:
    return AIProfile(id=pid, label=label, provider="anthropic", model=model, input_price=2.0, output_price=10.0)


# ----------------------------------------------------------------------------- nettoyage du texte du modèle
@pytest.mark.unit
class TestCleanModelText:
    def test_french_percent_inside_emph_is_escaped_with_nbsp(self) -> None:
        masked, codes = protect(r"by \emph{10 percent}")
        reply = "de <g1>10 %</g1>"
        cleaned = clean_model_text(reply)
        assert cleaned == "de <g1>10~\\%</g1>"
        latex = restore(cleaned, codes)
        assert latex == "de \\emph{10~\\%}" and latex_problems(latex, r"by \emph{10 percent}") == []
        assert clean_model_text("100 % des voitures") == "100~\\% des voitures"

    def test_html_entities_are_decoded(self) -> None:
        assert clean_model_text("1&#8239;300 $") == "1\\,300 \\$"
        assert clean_model_text("a &amp; b,&nbsp;c &eacute;t&eacute;") == "a \\& b,~c été"
        assert clean_model_text("x&#x202F;y") == "x\\,y"

    def test_other_specials_and_existing_escapes(self) -> None:
        assert clean_model_text("#1 x_y ~ 2^3") == "\\#1 x\\_y \\textasciitilde{} 2\\textasciicircum{}3"
        assert clean_model_text("déjà 50\\% et \\& ok") == "déjà 50\\% et \\& ok"  # déjà protégés : inchangés
        assert clean_model_text("espace fine\u202favant ; insécable\u00a0ici") == "espace fine\\,avant ; insécable~ici"

    def test_codes_are_never_touched(self) -> None:
        masked, codes = protect(r"Use \texttt{a_b} and 50\% of \(x\) % comment" + "\nnext")
        assert clean_model_text(masked) == masked


@pytest.mark.unit
class TestLatexProblems:
    def test_unescaped_percent_added_to_a_paragraph(self) -> None:
        problems = latex_problems("Une hausse de \\emph{10 % de risque}", "A rise of \\emph{10 percent}")
        assert problems == ["caractère % non protégé (il masque la suite de la ligne) : écrire \\%"]

    def test_source_comments_are_not_counted(self) -> None:
        source = "Text % a real comment\nmore"
        assert latex_problems("Texte % a real comment\nplus", source) == []

    def test_unbalanced_braces(self) -> None:
        assert latex_problems("\\emph{oups", "\\emph{x}") == ["accolades déséquilibrées"]
        assert latex_problems("trop }", "x") == ["accolades déséquilibrées"]
        assert latex_problems("\\{ ok \\}", "x") == []


# ----------------------------------------------------------------------------- moteur
def replying(answers: dict[int, str] | None = None, refuse_models: tuple[str, ...] = (), delay: float = 0) -> Any:
    """Modèle simulé : réponses imposées par numéro, sinon le texte reçu ; refuse pour certains modèles."""
    import re

    calls: list[str] = []

    def caller(p: AIProfile, _k: str, _s: str, messages: list[dict[str, str]]) -> ai_client.ChatReply:
        calls.append(p.model)
        if delay:
            time.sleep(delay)
        if p.model in refuse_models:
            return ai_client.ChatReply(
                text="", complete=False, refused=True, usage={"input_tokens": 10, "output_tokens": 0}
            )
        body = messages[-1]["content"].split("Paragraphes à traduire :\n", 1)[1]
        parts = re.findall(r"^\[\[(\d+)\]\] (.*?)(?=^\[\[\d+\]\]|\Z)", body, re.DOTALL | re.MULTILINE)
        out = [f"[[{n}]] {(answers or {}).get(int(n), t.strip())}" for n, t in parts]
        return ai_client.ChatReply(text="\n".join(out), complete=True, usage={"input_tokens": 100, "output_tokens": 50})

    caller.calls = calls  # type: ignore[attr-defined]
    return caller


@pytest.mark.unit
def test_run_escapes_model_specials_and_parks_broken_units(project: Path) -> None:
    ws = Workspace(project, "fr")
    answers = {
        1: "<g1>Évaluation</g1><x2/>",
        2: "Le risque augmente de <g1>10 %</g1> pour un coût de 1&#8239;300 $.",
        3: "Seulement <g1>100 %</g1> des voitures }",  # accolade ajoutée : inutilisable
        4: "Paragraphe simple.",
    }
    result = engine.run(ws, [(profile(), "k")], max_usd=5, caller=replying(answers))
    assert (result.translated, result.invalid) == (3, 1)
    units = ws.load_units("chapitres/01.tex")
    keys = [u.key for u in units_of(CHAPTER)]
    assert units[keys[1]]["latex"] == "Le risque augmente de \\emph{10~\\%} pour un coût de 1\\,300 \\$."
    parked = units[keys[2]]
    assert parked["status"] == "a-revoir" and parked["latex"] is None
    assert parked["reason"] == "accolades déséquilibrées" and parked["proposal"].startswith("Seulement \\emph{100~\\%}")
    # à refaire au prochain passage, et jamais écrit dans la traduction
    assert engine.estimate(ws, profile()).units == 1
    built = build_mod.build(ws, compile_pdf=False)
    text = (project / "traduction/fr/chapitres/01.tex").read_text()
    assert "\\BookaiVO{}Only \\emph{100 percent} of cars." in text and "}\n" in text
    assert built.translated == 3


@pytest.mark.unit
def test_build_precheck_falls_back_and_reports_file_and_paragraph(project: Path) -> None:
    ws = Workspace(project, "fr")
    keys = [u.key for u in units_of(CHAPTER)]
    # traductions écrites par une version antérieure (ou à la main dans le JSON) : % nu, accolade en trop
    ws.save_units(
        "chapitres/01.tex",
        {
            keys[1]: {"latex": "Le risque augmente de \\emph{10 % de}.", "status": "ia", "model": "m"},
            keys[2]: {"latex": "Seulement \\emph{100}} des voitures.", "status": "ia", "model": "m"},
            keys[3]: {"latex": "Paragraphe simple.", "status": "ia", "model": "m"},
        },
    )
    result = build_mod.build(ws, compile_pdf=False)
    assert [(i["file"], i["paragraph"]) for i in result.issues] == [("chapitres/01.tex", 2), ("chapitres/01.tex", 3)]
    assert "% non protégé" in result.issues[0]["reason"] and result.issues[1]["reason"] == "accolades déséquilibrées"
    assert any("chapitres/01.tex § 2" in w for w in result.warnings)
    text = (project / "traduction/fr/chapitres/01.tex").read_text()
    assert "10 % de" not in text and "\\BookaiVO{}The risk rises by" in text and "Paragraphe simple." in text
    assert result.translated == 1


@pytest.mark.unit
def test_retranslate_cleans_the_proposal(project: Path) -> None:
    ws = Workspace(project, "fr")
    unit = units_of(CHAPTER)[1]
    caller = replying({1: "Hausse de <g1>10 %</g1> pour 1&#8239;300 $."})
    proposal = engine.retranslate(ws, profile(), "k", "chapitres/01.tex", unit.key, "", caller=caller)
    assert proposal["latex"] == "Hausse de \\emph{10~\\%} pour 1\\,300 \\$."


@pytest.mark.slow
@pytest.mark.integration
@pytest.mark.skipif(
    __import__("shutil").which("latexmk") is None or __import__("shutil").which("lualatex") is None,
    reason="TeX Live absent",
)
@pytest.mark.parametrize("engine_flag", ["-lualatex", "-pdf"])
def test_cleaned_translation_compiles(project: Path, engine_flag: str) -> None:
    toml = (project / "book.toml").read_text()
    (project / "book.toml").write_text(
        toml.replace('main = "livre.tex"', f'main = "livre.tex"\ncommand = "latexmk {engine_flag}"')
    )
    (project / "livre.tex").write_text(
        "\\documentclass{book}\n\\usepackage[T1]{fontenc}\n\\usepackage[english]{babel}\n\\begin{document}\n"
        "\\include{chapitres/01}\n\\end{document}\n"
    )
    ws = Workspace(project, "fr")
    answers = {1: "<g1>Évaluation</g1><x2/>", 2: "Hausse de <g1>10 %</g1> pour 1&#8239;300 $ &amp; plus.", 3: "x }"}
    engine.run(ws, [(profile(), "k")], max_usd=5, caller=replying(answers))
    result = build_mod.build(ws)
    assert result.compiled, result.log_tail


# ----------------------------------------------------------------------------- API : édition à la main, tâche de fond
@pytest.fixture
def client(project: Path, monkeypatch: pytest.MonkeyPatch) -> Any:
    from fastapi.testclient import TestClient

    from bookai.web.server import create_app
    from bookai.web.settings import WebSettings

    fable = AIProfile(
        id="claude", label="Claude", provider="anthropic", model="claude-fable-5-2", input_price=8, output_price=40
    )
    monkeypatch.setattr(ai_settings, "load", lambda: ai_settings.AISettings(profiles=[fable]))
    monkeypatch.setattr(ai_settings, "key_for", lambda _p: "secret")
    return TestClient(create_app(WebSettings(books_root=project.parent)))


@pytest.mark.api
def test_manual_edit_refuses_unescaped_percent_and_fixes_pasted_spaces(client: Any) -> None:
    key = units_of(CHAPTER)[1].key
    params = {"file": "chapitres/01.tex", "lang": "fr"}
    bad = client.put(
        "/api/projects/livre/translation/units",
        params=params,
        json={"key": key, "translation": "Hausse de \\emph{10 %}."},
    )
    assert bad.status_code == 400 and "\\%" in bad.json()["detail"]
    ok = client.put(
        "/api/projects/livre/translation/units",
        params=params,
        json={"key": key, "translation": "Hausse de \\emph{10~\\%} pour 1\u202f300 \\$."},
    )
    assert ok.status_code == 200
    doc = client.get("/api/projects/livre/translation/units", params=params).json()["units"][1]
    assert doc["translation"] == "Hausse de \\emph{10~\\%} pour 1\\,300 \\$."


def wait_idle(client: Any, timeout: float = 10) -> dict[str, Any]:
    deadline = time.time() + timeout
    while time.time() < deadline:
        st = client.get("/api/projects/livre/translation?lang=fr").json()
        if not st["job"] or st["job"]["state"] != "en cours":
            return st
        time.sleep(0.05)
    raise AssertionError("la tâche ne s'est pas terminée")


@pytest.mark.api
def test_background_job_reports_progress_refusals_and_last_run(
    client: Any, project: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    caller = replying(refuse_models=("claude-fable-5-2",))
    original = engine.run
    monkeypatch.setattr(engine, "run", lambda ws, chain, **kw: original(ws, chain, caller=caller, **kw))
    idle = client.get("/api/projects/livre/translation?lang=fr").json()
    assert idle["job"] is None and idle["last_run"] is None
    r = client.post(
        "/api/projects/livre/translation/jobs", json={"profile_id": "claude", "max_usd": 1, "confirm": True}
    )
    assert r.status_code == 202, r.text
    st = wait_idle(client)
    last = st["last_run"]
    assert last["state"] == "terminé" and last["translated"] == 4 and last["total_batches"] == 1
    assert last["events"][0]["text"] == "lot 1 : refusé par Claude Fable 5.2 → traduit par Claude Sonnet 5.5"
    assert last["tally"] == {"claude-sonnet-5-5": 4}
    assert last["models"] == ["claude-sonnet-5-5"] and last["started"] and last["ended"]
    assert (project / "traduction/fr/derniere-execution.json").is_file()
    # le résumé survit au serveur : relu depuis le disque
    assert Workspace(project, "fr").last_run()["tally"] == {"claude-sonnet-5-5": 4}


@pytest.mark.api
def test_background_job_can_be_stopped(client: Any, project: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(engine, "BATCH_WORDS", 3)  # un paragraphe par lot
    caller = replying(delay=0.3)
    original = engine.run
    monkeypatch.setattr(engine, "run", lambda ws, chain, **kw: original(ws, chain, caller=caller, **kw))
    assert (
        client.post(
            "/api/projects/livre/translation/jobs", json={"profile_id": "claude", "max_usd": 1, "confirm": True}
        ).status_code
        == 202
    )
    deadline = time.time() + 5
    while time.time() < deadline:
        job = client.get("/api/projects/livre/translation?lang=fr").json()["job"]
        if job and job["batch"] >= 1:
            break
        time.sleep(0.02)
    assert job["state"] == "en cours" and job["total_batches"] == 4 and job["current_model"] == "claude-fable-5-2"
    again = client.post(
        "/api/projects/livre/translation/jobs", json={"profile_id": "claude", "max_usd": 1, "confirm": True}
    )
    assert again.status_code == 409
    assert client.post("/api/projects/livre/translation/job/stop?lang=fr").status_code == 200
    last = wait_idle(client)["last_run"]
    assert last["state"] == "arrêté" and last["stopped"] == "arrêt demandé" and last["translated"] < 4


@pytest.mark.unit
def test_brace_balance_is_compared_with_the_source() -> None:
    # paragraphe qui ouvre un groupe refermé plus loin (longtable de pandoc) : même déséquilibre, accepté
    source = "{\\def\\LTcaptype{none} % ne pas compter\nACM & airbag control module \\\\"
    assert latex_problems("{\\def\\LTcaptype{none} % ne pas compter\nACM & module de commande \\\\", source) == []
    assert latex_problems("ACM & module de commande \\\\", source) == ["accolades déséquilibrées"]
    assert latex_problems("\\emph{a", "\\emph{a}") == ["accolades déséquilibrées"]
    assert latex_problems("a}", "a") == ["accolades déséquilibrées"]
