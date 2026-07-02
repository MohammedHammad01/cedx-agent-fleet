"""Cost-aware model Router — a sub-agent of the fleet (appears in the roster).

Cheap model by default; escalate to the strong model only on high value, verifier
disagreement, or a retry. Budget pressure forces cheap. Purely signal-driven.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.contracts.agents import AgentContract
from app.contracts.enums import AgentName
from app.config import get_settings


@dataclass
class RoutingSignals:
    amount: float | None = None
    worker_confidence: float | None = None
    verifier_disagreed: bool = False
    attempt: int = 0
    budget_remaining: float = 1.0


@dataclass
class RoutingDecision:
    model: str
    tier: str
    reason: str


class ModelRouter:
    def __init__(self) -> None:
        s = get_settings()
        self._cheap = s.cheap_model
        self._strong = s.strong_model
        self._threshold = s.amendment.threshold
        self.contract = AgentContract(
            name=AgentName.ROUTER, role="router", version="1.0.0", prompt_version="router-v1",
            models=[self._cheap, self._strong], allowed_downstream=[AgentName.WORKER],
        )

    def choose(self, signals: RoutingSignals) -> RoutingDecision:
        if signals.budget_remaining <= 0.10:
            return RoutingDecision(self._cheap, "cheap", "budget_pressure")
        reasons = []
        if signals.verifier_disagreed:
            reasons.append("verifier_disagreement")
        if signals.amount is not None and signals.amount >= self._threshold:
            reasons.append("high_value")
        if signals.attempt >= 1:
            reasons.append("retry_escalation")
        if reasons:
            return RoutingDecision(self._strong, "strong", "+".join(reasons))
        return RoutingDecision(self._cheap, "cheap", "default_easy_record")
