"""Base agent: shared contract plumbing + trace construction.

Every agent declares a static :class:`AgentContract` (name, version, prompt
version, allowed downstream agents). Adding a new agent = subclass this, declare
a contract, implement one method, and register it in the graph — a few minutes.
"""
from __future__ import annotations

from app.contracts.agents import AgentContract, AgentTrace
from app.contracts.enums import AgentName
from app.llm.gateway import CallResult
from app.utils.ids import new_id


class BaseAgent:
    contract: AgentContract

    def can_call(self, other: AgentName) -> bool:
        """Topology enforcement — the orchestrator refuses illegal delegations."""
        return other in self.contract.allowed_downstream

    def _trace(
        self,
        run_id: str,
        record_id: str | None,
        model: str,
        status: str,
        call: CallResult | None = None,
        detail: str = "",
    ) -> AgentTrace:
        return AgentTrace(
            trace_id=new_id("trc"),
            run_id=run_id,
            record_id=record_id,
            agent=self.contract.name,
            model=model,
            prompt_version=self.contract.prompt_version,
            status=status,
            tokens_in=call.response.tokens_in if call else 0,
            tokens_out=call.response.tokens_out if call else 0,
            cost_usd=call.cost_usd if call else 0.0,
            latency_ms=call.latency_ms if call else 0.0,
            transcript_id=call.transcript_id if call else None,
            detail=detail,
        )
