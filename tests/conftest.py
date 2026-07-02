"""Test config: isolate every test session in a temp DB + out dir.

Env is set at import time (before any app module reads the cached settings), then
the settings cache is cleared so the app picks up the test values.
"""
from __future__ import annotations

import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="cedx-tests-")
os.environ["CEDX_DATABASE_URL"] = f"sqlite:///{os.path.join(_TMP, 'test.db')}"
os.environ["CEDX_OUT_DIR"] = os.path.join(_TMP, "out")
os.environ["CEDX_TRANSCRIPT_DIR"] = os.path.join(_TMP, "transcripts")
# seed dir resolves to the repo's ./seed (tests run from repo root).
os.environ["CEDX_SEED_DIR"] = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "seed"))

from app.config import get_settings  # noqa: E402

get_settings.cache_clear()

import pytest  # noqa: E402

from app.database.engine import init_db  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _db():
    init_db()
    yield
