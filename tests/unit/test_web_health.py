"""Tests endpoint santé."""

from __future__ import annotations

import re
from pathlib import Path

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
