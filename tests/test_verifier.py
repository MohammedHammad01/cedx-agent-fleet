"""Verifier grounding logic (deterministic brain)."""
from __future__ import annotations

from app.llm.base import LLMRequest
from app.llm.deterministic import DeterministicLLMClient


def _verify(source: dict, worker_fields: dict, raw: dict | None = None) -> dict:
    req = LLMRequest(
        task="verifier.verify", prompt_version="v", system="",
        payload={"record_id": "r", "source_fields": source, "raw": raw or {}, "worker_fields": worker_fields},
    )
    return DeterministicLLMClient().complete(req, "deterministic").content


def test_grounded_output_passes():
    src = {"entity_name": "Acme", "amount": 100.0, "description": "ok"}
    out = _verify(src, dict(src))
    assert out["verdict"] == "pass"
    assert out["reason_codes"] == []


def test_hallucination_detected_and_overruled():
    src = {"entity_name": "Acme", "amount": 100.0}
    out = _verify(src, {"entity_name": "GHOST-ENTITY-NOT-IN-SOURCE", "amount": 100.0})
    assert out["verdict"] == "fail"
    assert "AGENT_HALLUCINATION" in out["reason_codes"]
    assert out["overruled_worker"] is True


def test_malformed_amount_detected():
    src = {"entity_name": "Acme", "amount": 100.0}
    out = _verify(src, {"entity_name": "Acme", "amount": {"bad": "shape"}})
    assert "AGENT_MALFORMED" in out["reason_codes"]


def test_numeric_disagreement_flagged():
    src = {"entity_name": "Acme", "amount": 100.0}
    out = _verify(src, {"entity_name": "Acme", "amount": 999.0}, raw={"amount": 999.0})
    assert "UNVERIFIED_ANOMALY" in out["reason_codes"]
