"""Orchestrator agent — workflow policy: delegation, retry, budget, topology.

Owns decisions (retry? escalate? over budget? loop?) while the LangGraph pipeline
owns the wiring. Also the home of the model Router (a sub-agent in the roster).
"""
from __future__ import annotations

from app.agents.base import BaseAgent
from app.contracts.agents import AgentContract, VerifierOutput
from app.contracts.enums import AgentName, ReasonCode
from app.config import get_settings

RETRYABLE = {ReasonCode.AGENT_MALFORMED, ReasonCode.UNVERIFIED_ANOMALY}


class TopologyViolation(RuntimeError):
    pass


class OrchestratorAgent(BaseAgent):
    def __init__(self) -> None:
        s = get_settings()
        self.contract = AgentContract(
            name=AgentName.ORCHESTRATOR, role="orchestrator", version="1.0.0",
            prompt_version="orchestrator-v1", models=[],
            allowed_downstream=[AgentName.ROUTER, AgentName.WORKER, AgentName.VERIFIER],
        )
        self._max_cost = s.max_cost_usd_per_record
        self._max_steps = s.max_steps_per_record

    def enforce_topology(self, caller: BaseAgent, callee: AgentName) -> None:
        if not caller.can_call(callee):
            raise TopologyViolation(f"{caller.contract.name.value} may not call {callee.value}")

    def should_retry(self, verifier: VerifierOutput, attempt: int) -> bool:
        if attempt >= 1:  # one bounded retry
            return False
        return any(rc in RETRYABLE for rc in verifier.reason_codes)

    def is_loop(self, steps: int) -> bool:
        return steps >= self._max_steps

    def over_budget(self, spent_usd: float) -> bool:
        # A non-positive ceiling means "no spend permitted" (used by probe-budget).
        return self._max_cost <= 0 or spent_usd > self._max_cost

    def budget_remaining_fraction(self, spent_usd: float) -> float:
        if self._max_cost <= 0:
            return 0.0
        return max(0.0, (self._max_cost - spent_usd) / self._max_cost)
