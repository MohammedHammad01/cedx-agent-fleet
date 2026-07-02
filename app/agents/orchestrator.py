"""Orchestrator agent — workflow policy, delegation, retry, budget, topology.

It owns the *decisions* (retry? escalate? give up? over budget?) while the
LangGraph pipeline owns the *wiring*. Keeping policy here means the graph stays
declarative and the policy stays unit-testable in isolation.
"""
from __future__ import annotations

from app.agents.base import BaseAgent
from app.contracts.agents import AgentContract, VerifierOutput
from app.contracts.enums import AgentName, ReasonCode
from app.config import get_settings

# Reason codes that a Worker retry (with an escalated model) could plausibly fix.
RETRYABLE = {ReasonCode.AGENT_MALFORMED, ReasonCode.UNVERIFIED_ANOMALY, ReasonCode.LOW_CONFIDENCE}


class TopologyViolation(RuntimeError):
    pass


class OrchestratorAgent(BaseAgent):
    contract = AgentContract(
        name=AgentName.ORCHESTRATOR,
        version="1.0.0",
        prompt_version="orchestrator-v1",
        allowed_downstream=[AgentName.WORKER, AgentName.VERIFIER, AgentName.NARRATOR],
    )

    def __init__(self) -> None:
        s = get_settings()
        self._max_retries = s.max_worker_retries
        self._max_loops = s.max_agent_loops
        self._budget = s.run_budget_usd

    def enforce_topology(self, caller: BaseAgent, callee: AgentName) -> None:
        if not caller.can_call(callee):
            raise TopologyViolation(f"{caller.contract.name.value} may not call {callee.value}")

    def should_retry(self, verifier: VerifierOutput, attempt: int) -> bool:
        if attempt >= self._max_retries:
            return False
        return any(rc in RETRYABLE for rc in verifier.reason_codes)

    def is_loop(self, attempt: int) -> bool:
        """Guardrail: too many attempts is itself an agent failure."""
        return attempt >= self._max_loops

    def budget_exceeded(self, spent_usd: float) -> bool:
        return spent_usd > self._budget

    def budget_remaining_fraction(self, spent_usd: float) -> float:
        if self._budget <= 0:
            return 0.0
        return max(0.0, (self._budget - spent_usd) / self._budget)
