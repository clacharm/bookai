"""Tests endpoint santé."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from bookai.web.server import create_app
from bookai.web.settings import WebSettings


def test_health_responds_200() -> None:
    app = create_app(WebSettings(books_root=Path("/tmp")))
    client = TestClient(app)
    r = client.get("/api/health")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "bookai_version" in body
    # Verifie le format X.Y.Z plutot qu'une version exacte (sinon il faut
    # patcher ce test a chaque bump).
    assert re.match(r"^\d+\.\d+\.\d+$", body["bookai_version"]), body["bookai_version"]


def test_health_tells_whether_books_export_is_available(monkeypatch: pytest.MonkeyPatch) -> None:
    from bookai.web.routes import health

    client = TestClient(create_app(WebSettings(books_root=Path("/tmp"))))
    monkeypatch.setattr(health.sys, "platform", "darwin")
    assert client.get("/api/health").json()["books_export"] is True
    monkeypatch.setattr(health.sys, "platform", "linux")
    assert client.get("/api/health").json()["books_export"] is False
