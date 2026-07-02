"""Verifier grounding logic (deterministic brain)."""
from __future__ import annotations

from app.llm.base import LLMRequest
from app.llm.deterministic import DeterministicLLMClient


def _verify(source: dict, worker_fields: dict, raw: dict | None = None) -> dict:
    req = LLMRequest(task="verifier.verify", prompt_version="v", system="",
                     payload={"id": "r", "source_fields": source, "raw": raw or {}, "worker_fields": worker_fields})
    return DeterministicLLMClient().complete(req, "gpt-4o-mini").content


def test_grounded_passes():
    src = {"owner": "a.shah", "amount": 4800, "category": "ONBOARDING", "deadline": "2026-07-15"}
    out = _verify(src, dict(src))
    assert out["verdict"] == "pass" and out["reason_codes"] == []


def test_hallucination_overruled():
    src = {"owner": "a.shah", "amount": 4800}
    out = _verify(src, {"owner": "GHOST-OWNER-NOT-IN-SOURCE", "amount": 4800})
    assert out["verdict"] == "fail"
    assert "AGENT_HALLUCINATION" in out["reason_codes"]
    assert out["overruled_worker"] is True


def test_malformed_amount():
    src = {"owner": "a", "amount": 4800}
    out = _verify(src, {"owner": "a", "amount": {"bad": "shape"}})
    assert "AGENT_MALFORMED" in out["reason_codes"]
