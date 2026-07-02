"""Replay reproducibility + intake idempotency."""
from __future__ import annotations

from sqlalchemy import func, select

from app.config import Settings, get_settings
from app.database.engine import session_scope
from app.database.models import RawRecord
from app.pipelines.runner import PipelineRunner


def test_replay_reproduces_dispositions():
    live = PipelineRunner(get_settings()).run(run_id="test-replay-live")
    replay_settings = Settings(**{**get_settings().model_dump(), "llm_mode": "replay"})
    replay = PipelineRunner(replay_settings).run(run_id="test-replay-replay")
    assert live.summary["dispositions"] == replay.summary["dispositions"]
    assert replay.summary["delivered"] == live.summary["delivered"]


def test_intake_is_idempotent():
    run_id = "test-idempotency"
    r1 = PipelineRunner().run(run_id=run_id)
    r2 = PipelineRunner().run(run_id=run_id)  # same run_id -> upsert
    with session_scope() as s:
        raw_count = s.execute(
            select(func.count()).select_from(RawRecord).where(RawRecord.run_id == run_id)
        ).scalar_one()
    assert raw_count == r1.summary["records"]
    assert r1.summary["dispositions"] == r2.summary["dispositions"]
