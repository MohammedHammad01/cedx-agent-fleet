"""Cost-aware model router.

Cheap model by default; escalate to the expensive model only when a record is
genuinely ambiguous, the Verifier disagreed on a prior pass, or the value is
high. This keeps average cost and P95 latency down while protecting quality on
the records that matter. Budget pressure forces cheap.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.config import get_settings


@dataclass
class RoutingSignals:
    """Everything the router needs to pick a tier. Purely data-driven."""

    amount: float | None = None
    worker_confidence: float | None = None
    verifier_disagreed: bool = False
    attempt: int = 0
    budget_remaining: float = 1.0


@dataclass
class RoutingDecision:
    model: str
    tier: str          # "cheap" | "expensive"
    reason: str


class ModelRouter:
    def __init__(self) -> None:
        s = get_settings()
        self._cheap = s.cheap_model
        self._expensive = s.expensive_model
        self._threshold = s.compliance_threshold
        self._low_conf = s.low_confidence_threshold

    def choose(self, signals: RoutingSignals) -> RoutingDecision:
        # Budget pressure always forces the cheap model.
        if signals.budget_remaining <= 0.10:
            return RoutingDecision(self._cheap, "cheap", "budget_pressure")

        reasons = []
        if signals.verifier_disagreed:
            reasons.append("verifier_disagreement")
        if signals.worker_confidence is not None and signals.worker_confidence < self._low_conf:
            reasons.append("low_confidence")
        if signals.amount is not None and signals.amount >= self._threshold:
            reasons.append("high_value")
        if signals.attempt >= 1:
            reasons.append("retry_escalation")

        if reasons:
            return RoutingDecision(self._expensive, "expensive", "+".join(reasons))
        return RoutingDecision(self._cheap, "cheap", "default_easy_record")
