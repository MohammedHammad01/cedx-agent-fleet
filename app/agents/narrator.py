"""Narrator agent — FOURTH-AGENT EXTENSION EXAMPLE (see EXTENSION_EXAMPLE.md).

Config-gated (enable_narrator). Produces a plain-language explanation of a
delivered record's journey for the audit trail. Terminal (calls no one).
"""
from __future__ import annotations

from app.agents.base import BaseAgent
from app.contracts.agents import AgentContract, NarratorOutput
from app.contracts.enums import AgentName
from app.contracts.records import NormalizedRecord
from app.llm.base import LLMRequest
from app.llm.gateway import CallResult, LLMGateway

NARRATOR_SYSTEM = "You are the Narrator agent. Explain in one sentence what happened to this record."


class NarratorAgent(BaseAgent):
    def __init__(self, gateway: LLMGateway) -> None:
        self.contract = AgentContract(
            name=AgentName.NARRATOR, role="other", version="1.0.0", prompt_version="narrator-v1",
            models=["gpt-4o-mini"], allowed_downstream=[],
        )
        self._gw = gateway

    def narrate(
        self, run_id: str, n: NormalizedRecord, approvals: list[dict], model: str
    ) -> tuple[NarratorOutput, CallResult]:
        request = LLMRequest(
            task="narrator.summarize", prompt_version=self.contract.prompt_version, system=NARRATOR_SYSTEM,
            payload={"id": n.id, "owner": n.owner, "approvals": [a.get("state") for a in approvals]},
        )
        call = self._gw.invoke(request, model, agent=AgentName.NARRATOR.value)
        return NarratorOutput(**call.response.content), call
