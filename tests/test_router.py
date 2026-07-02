"""Cost-aware model router."""
from __future__ import annotations

from app.config import get_settings
from app.llm.router import ModelRouter, RoutingSignals


def test_easy_record_uses_cheap_model():
    d = ModelRouter().choose(RoutingSignals(amount=100, worker_confidence=1.0, attempt=0, budget_remaining=1.0))
    assert d.tier == "cheap"


def test_high_value_escalates():
    thr = get_settings().compliance_threshold
    d = ModelRouter().choose(RoutingSignals(amount=thr + 1, budget_remaining=1.0))
    assert d.tier == "expensive"
    assert "high_value" in d.reason


def test_verifier_disagreement_escalates():
    d = ModelRouter().choose(RoutingSignals(amount=1, verifier_disagreed=True, budget_remaining=1.0))
    assert d.tier == "expensive"


def test_budget_pressure_forces_cheap():
    d = ModelRouter().choose(RoutingSignals(amount=10_000_000, budget_remaining=0.05))
    assert d.tier == "cheap"
    assert d.reason == "budget_pressure"
