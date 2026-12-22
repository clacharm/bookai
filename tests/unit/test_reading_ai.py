"""Contrats du lecteur annoté : isolation des sources, coût et validation humaine."""

from __future__ import annotations

import gzip
import json
import os
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from bookai import ai_review, ai_settings
from bookai.web.server import create_app
from bookai.web.settings import WebSettings

URL = "/api/projects/demo/reading"


@pytest.fixture
def env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[TestClient, Path]:
    monkeypatch.setenv("BOOKAI_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    project = tmp_path / "demo"
    project.mkdir()
    (project / "book.toml").write_text('[project]\nname = "Demo"\n')
    (project / "chapter.tex").write_text("Original LaTeX\n")
    (project / "context.tex").write_text("Contexte en lecture seule\n")
    ai_settings.save(
        ai_settings.AISettings(
            profiles=[
                ai_settings.AIProfile(
                    id="local",
                    label="Local",
                    provider="ollama",
                    model="test",
                    context_tokens=32768,
                )
            ]
        )
    )
    return TestClient(create_app(WebSettings(books_root=tmp_path))), project


def request_body() -> dict[str, Any]:
    return {"path": "chapter.tex", "profile_id": "local", "context_paths": ["context.tex"]}


def saved_note(client: TestClient) -> None:
    assert (
        client.put(
            URL + "/note", json={"path": "chapter.tex", "content": "- [ ] Corriger le texte, page 2"}
        ).status_code
        == 200
    )


def test_notes_follow_paths_including_volumes(env: tuple[TestClient, Path]) -> None:
    client, project = env
    for folder in ["tome1", "tome2"]:
        (project / folder).mkdir()
        (project / folder / "intro.tex").write_text("Texte")
        path = f"{folder}/intro.tex"
        assert path in client.get(URL + "/note", params={"path": path}).json()["content"]
        assert client.put(URL + "/note", json={"path": path, "content": folder}).status_code == 200
    assert (project / "specs/notes-sources/tome1/intro.tex.md").read_text() == "tome1"
    assert (project / "specs/notes-sources/tome2/intro.tex.md").read_text() == "tome2"
    assert not (project / "specs/notes-lecture.md").exists()


def test_source_note_stale_write_is_refused(env: tuple[TestClient, Path]) -> None:
    client, project = env
    base = client.get(URL + "/note", params={"path": "chapter.tex"}).json()["version"]
    body = {"path": "chapter.tex", "base_version": base}
    saved = client.put(URL + "/note", json={**body, "content": "Mac"})
    assert saved.status_code == 200
    stale = client.put(URL + "/note", json={**body, "content": "iPad"})
    assert stale.status_code == 409
    assert stale.json()["detail"]["content"] == "Mac"
    assert stale.json()["detail"]["version"] == saved.json()["version"]
    assert (project / "specs/notes-sources/chapter.tex.md").read_text() == "Mac"


@pytest.mark.parametrize("path", ["../escape.tex", "/tmp/escape.tex", "chapter.md", ".git/secret.tex"])
def test_source_scope(env: tuple[TestClient, Path], path: str) -> None:
    client, _ = env
    assert client.get(URL + "/note", params={"path": path}).status_code == 400


def test_symlink_note_and_source_cannot_escape(env: tuple[TestClient, Path], tmp_path: Path) -> None:
    client, project = env
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "a.tex").write_text("private")
    (project / "link.tex").symlink_to(outside / "a.tex")
    assert client.get(URL + "/note", params={"path": "link.tex"}).status_code == 400
    (project / "specs").symlink_to(outside)
    assert client.put(URL + "/note", json={"path": "chapter.tex", "content": "x"}).status_code == 400
    assert list(outside.iterdir()) == [outside / "a.tex"]


def test_estimate_has_no_api_call_and_binds_notes_context_settings(
    env: tuple[TestClient, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, project = env
    monkeypatch.setattr(ai_review, "ask", lambda *a: pytest.fail("No API before consent"))
    assert client.post(URL + "/estimate", json=request_body()).status_code == 400
    saved_note(client)
    est = client.post(URL + "/estimate", json=request_body()).json()
    assert est["estimated_usd"] == 0 and est["local"]
    assert est["files"] == ["chapter.tex", "specs/notes-sources/chapter.tex.md", "context.tex"]
    for target in ["specs/notes-sources/chapter.tex.md", "context.tex", "chapter.tex"]:
        path = project / target
        original = path.read_text()
        path.write_text(original + "changed")
        assert (
            client.post(URL + "/propose", json={**request_body(), "fingerprint": est["fingerprint"]}).status_code == 409
        )
        path.write_text(original)


def test_cloud_pricing_and_secret_not_exposed(env: tuple[TestClient, Path]) -> None:
    client, _ = env
    config = {"profiles": [{"id": "cloud", "label": "Cloud", "provider": "openai", "model": "a-model"}]}
    assert client.put("/api/settings/ai", json=config).status_code == 200
    assert client.put("/api/settings/ai/cloud/key", json={"value": "secret-example-key"}).status_code == 200
    response = client.get("/api/settings/ai")
    assert "secret-example-key" not in response.text and response.json()["profiles"][0]["key_set"]
    assert ai_settings.key_for(ai_settings.load().profiles[0]) == "secret-example-key"
    assert (ai_settings.config_dir() / "ai-secrets.toml").stat().st_mode & 0o777 == 0o600
    saved_note(client)
    body = {**request_body(), "profile_id": "cloud"}
    assert client.post(URL + "/estimate", json=body).status_code == 400
    config["profiles"][0].update(input_price=2, output_price=8)
    client.put("/api/settings/ai", json=config)
    estimate = client.post(URL + "/estimate", json=body).json()
    assert estimate["estimated_usd"] > 0
    assert client.put("/api/settings/ai/cloud/key", json={"value": ""}).status_code == 200
    assert client.get("/api/settings/ai").json()["profiles"][0]["key_set"] is False


@pytest.mark.parametrize("accept", [True, False])
def test_proposal_is_persistent_and_only_written_after_accept(
    env: tuple[TestClient, Path], monkeypatch: pytest.MonkeyPatch, accept: bool
) -> None:
    client, project = env
    saved_note(client)
    captured: list[str] = []

    def ask(*args: Any) -> ai_review.AIReply:
        captured.append(args[2])
        return ai_review.AIReply("Correction LaTeX\n", "Résumé", {"input_tokens": 123, "output_tokens": 30})

    monkeypatch.setattr(ai_review, "ask", ask)
    estimate = client.post(URL + "/estimate", json=request_body()).json()
    res = client.post(URL + "/propose", json={**request_body(), "fingerprint": estimate["fingerprint"]})
    assert res.status_code == 200, res.text
    review = res.json()
    assert (project / "chapter.tex").read_text() == "Original LaTeX\n"
    assert "Contexte en lecture seule" in captured[0] and "page 2" in captured[0]
    assert "+Correction LaTeX" in review["diff"] and "-Original LaTeX" in review["diff"]
    assert client.get(URL + "/reviews").json()[0]["id"] == review["id"]
    decision = URL + "/reviews/" + review["id"]
    assert client.post(decision, json={"accept": accept}).status_code == 200
    assert (project / "chapter.tex").read_text() == ("Correction LaTeX\n" if accept else "Original LaTeX\n")
    assert (project / "context.tex").read_text() == "Contexte en lecture seule\n"
    assert client.post(decision, json={"accept": accept}).status_code == 409
    stored = json.loads((project / "build/bookai-review" / (review["id"] + ".json")).read_text())
    assert stored["original"] == "Original LaTeX\n"


def test_apply_refuses_concurrent_edit(env: tuple[TestClient, Path], monkeypatch: pytest.MonkeyPatch) -> None:
    client, project = env
    saved_note(client)
    monkeypatch.setattr(ai_review, "ask", lambda *args: ai_review.AIReply("Correction", "Résumé", {}))
    estimate = client.post(URL + "/estimate", json=request_body()).json()
    review = client.post(URL + "/propose", json={**request_body(), "fingerprint": estimate["fingerprint"]}).json()
    (project / "chapter.tex").write_text("Modification manuelle")
    assert client.post(URL + "/reviews/" + review["id"], json={"accept": True}).status_code == 409
    assert (project / "chapter.tex").read_text() == "Modification manuelle"


def test_synctex_uses_physical_pages_and_multiple_sources(env: tuple[TestClient, Path]) -> None:
    client, project = env
    pdf = project / "livre.pdf"
    pdf.write_bytes(b"pdf")
    sync = pdf.with_suffix(".synctex.gz")
    with gzip.open(sync, "wt") as f:
        f.write(
            f"Input:1:{project}/chapter.tex\nInput:2:./context.tex\nInput:3:/etc/secret.tex\n"
            "Content:\n{1\n[1,5:0,0:0,0,0\nh2,10:0,0:0\nx3,2:0,0\n}1\n{2\nh2,20:0,0:0\n}2\n"
        )
    result = client.get(URL + "/page-sources", params={"pdf": "livre.pdf"}).json()
    assert result["pages"] == {"1": ["chapter.tex", "context.tex"], "2": ["context.tex"]}
    # Première ligne source de chaque fichier sur la page : l'éditeur s'y place.
    assert result["lines"] == {"1": {"chapter.tex": 5, "context.tex": 10}, "2": {"context.tex": 20}}
    os.utime(sync, (1, 1))
    assert client.get(URL + "/page-sources", params={"pdf": "livre.pdf"}).json()["available"] is False
    assert client.get(URL + "/page-sources", params={"pdf": "../else.pdf"}).status_code == 400


@pytest.mark.parametrize("provider", ["openai", "anthropic", "ollama", "compatible"])
@pytest.mark.parametrize("complete", [True, False])
def test_provider_contract_and_truncation(monkeypatch: pytest.MonkeyPatch, provider: str, complete: bool) -> None:
    text = json.dumps({"content": "Correction LaTeX", "summary": "Résumé"})
    replies = {
        "openai": {
            "status": "completed" if complete else "incomplete",
            "output": [{"content": [{"type": "output_text", "text": text}]}],
        },
        "anthropic": {
            "stop_reason": "end_turn" if complete else "max_tokens",
            "content": [{"type": "text", "text": text}],
        },
        "ollama": {"done": True, "done_reason": "stop" if complete else "length", "message": {"content": text}},
        "compatible": {"choices": [{"finish_reason": "stop" if complete else "length", "message": {"content": text}}]},
    }
    sent: list[httpx.Request] = []

    def handle(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(200, json=replies[provider])

    client_class = httpx.Client
    monkeypatch.setattr(
        ai_review.httpx, "Client", lambda **kwargs: client_class(transport=httpx.MockTransport(handle), **kwargs)
    )
    profile = ai_settings.AIProfile(
        id="test", label="Test", provider=provider, model="test", base_url="http://localhost:9999"
    )
    if complete:
        assert ai_review.ask(profile, "key", "prompt").content == "Correction LaTeX"
    else:
        with pytest.raises(ValueError, match="incomplète"):
            ai_review.ask(profile, "key", "prompt")
    assert len(sent) == 1
    payload = json.loads(sent[0].content)
    if provider == "openai":
        assert sent[0].url.path == "/responses" and payload["store"] is False
    if provider == "ollama":
        assert payload["stream"] is False and payload["options"]["num_predict"] == profile.max_output_tokens


def test_standalone_file_uses_its_own_document_and_variant(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from bookai import chapter_compile
    from bookai.compile_runner import CompileResult

    main = tmp_path / "main.tex"
    main.write_text("main")
    standalone = tmp_path / "standalone.tex"
    standalone.write_text("\\documentclass{article}\n\\begin{document}Texte\\end{document}")
    pdf = tmp_path / "standalone-ereader.pdf"
    pdf.write_bytes(b"pdf")
    calls: list[Any] = []

    def compile_one(*args: Any, **kwargs: Any) -> CompileResult:
        calls.append((args, kwargs))
        return CompileResult(True, 0.1, 0, "", pdf.name)

    monkeypatch.setattr(chapter_compile, "run_latexmk_variant", compile_one)
    result = chapter_compile.compile_chapter(main, standalone, "latexmk -pdf", variant="ereader")
    assert result.success and result.pdf_path == pdf and result.wrapper_path == standalone
    assert calls[0][0][0] == standalone and calls[0][1]["variant"] == "ereader"
    assert not list(tmp_path.glob("__chapter*"))


def test_published_pdf_carries_synctex(tmp_path: Path) -> None:
    from bookai.compile_runner import publish_pdf_copy

    produced = tmp_path / "main.pdf"
    produced.write_bytes(b"pdf")
    sync = produced.with_suffix(".synctex.gz")
    sync.write_bytes(b"synctex")
    target = tmp_path / "Titre du livre.pdf"
    assert publish_pdf_copy(produced, target) == target.name
    assert target.with_suffix(".synctex.gz").read_bytes() == b"synctex"
    assert target.with_suffix(".synctex.gz").stat().st_mtime >= target.stat().st_mtime - 2


NOTE_TODO = "# Notes\n\n## À traiter\nCorriger la figure 12\n\nAjouter les mots-clés SQL\n\n## Traité\n"


def test_dialogue_followup_then_accept_moves_handled_items(
    env: tuple[TestClient, Path], monkeypatch: pytest.MonkeyPatch
) -> None:
    client, project = env
    assert client.put(URL + "/note", json={"path": "chapter.tex", "content": NOTE_TODO}).status_code == 200
    calls: list[tuple[str, list[tuple[str, str]]]] = []

    def ask(profile: Any, key: str, user: str, history: Any = ()) -> ai_review.AIReply:
        calls.append((user, list(history)))
        n = len(calls)
        return ai_review.AIReply(
            f"Version {n}\n", f"Réponse {n}", {}, handled=[1] if n == 1 else [1, 2], raw=f'{{"n": {n}}}'
        )

    monkeypatch.setattr(ai_review, "ask", ask)
    est = client.post(URL + "/estimate", json=request_body()).json()
    assert est["items"] == ["Corriger la figure 12", "Ajouter les mots-clés SQL"]
    review = client.post(URL + "/propose", json={**request_body(), "fingerprint": est["fingerprint"]}).json()
    assert '"items"' in calls[0][0] and "Corriger la figure 12" in calls[0][0]
    assert review["handled"] == [1] and review["turns"][-1] == {"role": "assistant", "text": "Réponse 1"}
    followup = URL + "/reviews/" + review["id"] + "/followup"
    # Estimation d'abord : aucun appel au modèle.
    estimate = client.post(followup, json={"message": "Garde le style du chapitre"}).json()
    assert len(calls) == 1 and estimate["fingerprint"]
    assert (
        client.post(followup, json={"message": "Autre chose", "fingerprint": estimate["fingerprint"]}).status_code
        == 409
    )
    second = client.post(
        followup, json={"message": "Garde le style du chapitre", "fingerprint": estimate["fingerprint"]}
    )
    assert second.status_code == 200, second.text
    review = second.json()
    # La relance rejoue la réponse précédente puis le message de l'auteur.
    assert calls[1][1] == [('{"n": 1}', "Garde le style du chapitre")]
    assert review["content"] == "Version 2\n" and "+Version 2" in review["diff"]
    assert [t["text"] for t in review["turns"]][-2:] == ["Garde le style du chapitre", "Réponse 2"]
    accepted = client.post(URL + "/reviews/" + review["id"], json={"accept": True}).json()
    assert accepted == {"status": "accepted", "path": "chapter.tex", "moved": 2}
    note = (project / "specs/notes-sources/chapter.tex.md").read_text()
    todo, done = note.split("## Traité")
    assert "figure 12" not in todo and "mots-clés" not in todo
    assert "Corriger la figure 12" in done and "traité par l'IA (Local)" in done
    assert (project / "chapter.tex").read_text() == "Version 2\n"
    assert client.post(followup, json={"message": "encore"}).status_code == 409


def test_conversation_alternates_roles() -> None:
    msgs = ai_review.conversation("demande", [("r1", "relance 1"), ("r2", "relance 2")])
    assert [m["role"] for m in msgs] == ["user", "assistant", "user", "assistant", "user"]
    assert msgs[-1]["content"] == "relance 2"


@pytest.mark.parametrize("provider", ["openai", "anthropic", "ollama", "compatible"])
def test_followup_sends_whole_conversation(monkeypatch: pytest.MonkeyPatch, provider: str) -> None:
    text = json.dumps({"content": "V2", "summary": "R2", "handled": [2, 1, 9, "x"]})
    replies = {
        "openai": {"status": "completed", "output": [{"content": [{"type": "output_text", "text": text}]}]},
        "anthropic": {"stop_reason": "end_turn", "content": [{"type": "text", "text": text}]},
        "ollama": {"done": True, "done_reason": "stop", "message": {"content": text}},
        "compatible": {"choices": [{"finish_reason": "stop", "message": {"content": text}}]},
    }
    sent: list[dict[str, Any]] = []

    def handle(request: httpx.Request) -> httpx.Response:
        sent.append(json.loads(request.content))
        return httpx.Response(200, json=replies[provider])

    client_class = httpx.Client
    monkeypatch.setattr(
        ai_review.httpx, "Client", lambda **kwargs: client_class(transport=httpx.MockTransport(handle), **kwargs)
    )
    profile = ai_settings.AIProfile(id="t", label="T", provider=provider, model="m", base_url="http://localhost:9999")
    reply = ai_review.ask(profile, "key", "demande", [("réponse 1", "relance")])
    assert reply.handled == [1, 2, 9] and reply.raw == text
    convo = sent[0].get("messages") or sent[0].get("input")
    roles = [m["role"] for m in convo if m["role"] != "system"]
    assert roles == ["user", "assistant", "user"] and convo[-1]["content"] == "relance"
