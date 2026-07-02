"""Test config — isolate each session in a temp DB/out/transcript dir.

Runs in RECORD mode (REPLAY_LLM=false) so tests generate their own transcripts
and never depend on (or pollute) the committed ones. Env is set before any app
module reads the cached settings.
"""
from __future__ import annotations

import os
import tempfile

_TMP = tempfile.mkdtemp(prefix="cedx-tests-")
_REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))

os.environ.update({
    "DATABASE_URL": f"sqlite:///{os.path.join(_TMP, 'test.db')}",
    "OUT_DIR": os.path.join(_TMP, "out"),
    "TRANSCRIPT_DIR": os.path.join(_TMP, "transcripts"),
    "SEED_DIR": os.path.join(_REPO, "seed"),
    "REPLAY_LLM": "false",
    "CASE_ID": "CEDX-966BBB",
    "PIPELINE_NOW": "2026-06-26",
})

from app.config import get_settings  # noqa: E402

get_settings.cache_clear()

import pytest  # noqa: E402

from app.database.engine import init_db  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _db():
    init_db()
    yield
