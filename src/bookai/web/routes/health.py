"""Endpoint santé."""

from __future__ import annotations

import sys

from fastapi import APIRouter

from bookai import __version__ as bookai_version
from bookai.web.models import HealthResponse

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    lc_version: str | None
    try:
        from latex_correct import __version__ as lc_version  # type: ignore[no-redef]
    except ImportError:
        lc_version = None
    return HealthResponse(
        bookai_version=bookai_version,
        latex_correct_version=lc_version,
        books_export=sys.platform == "darwin",
    )
