"""Narrator agent — FOURTH-AGENT EXTENSION EXAMPLE.

Demonstrates how little it takes to add a new agent to the fleet:
  1. subclass BaseAgent + declare an AgentContract (done here)
  2. implement one method that calls the gateway and returns a typed output + trace
  3. add a node + one edge in app/pipelines/graph.py (guarded by settings.enable_narrator)

It produces a plain-language explanation of a delivered record's journey for the
audit trail (explainability). It is terminal — it calls no downstream agent.
See EXTENSION_EXAMPLE.md.
"""
from __future__ import annotations

from app.agents.base import BaseAgent
from app.contracts.agents import AgentContract, AgentTrace, NarratorOutput
from app.contracts.approval import ApprovalDecision
from app.contracts.enums import AgentName
from app.contracts.records import NormalizedRecord
from app.llm.base import LLMRequest
from app.llm.gateway import LLMGateway

NARRATOR_SYSTEM = (
    "You are the Narrator agent. In one or two sentences, explain in plain "
    "language what happened to this record so a human auditor understands it."
)


class NarratorAgent(BaseAgent):
    contract = AgentContract(
        name=AgentName.NARRATOR,
        version="1.0.0",
        prompt_version="narrator-v1",
        allowed_downstream=[],
    )

    def __init__(self, gateway: LLMGateway) -> None:
        self._gw = gateway

    def narrate(
        self, run_id: str, normalized: NormalizedRecord, approvals: list[ApprovalDecision], model: str
    ) -> tuple[NarratorOutput, AgentTrace]:
        request = LLMRequest(
            task="narrator.summarize",
            prompt_version=self.contract.prompt_version,
            system=NARRATOR_SYSTEM,
            payload={
                "record_id": normalized.record_id,
                "entity_name": normalized.entity_name,
                "amount": normalized.amount,
                "approvals": [d.to_state.value for d in approvals],
            },
        )
        call = self._gw.invoke(request, model, agent=AgentName.NARRATOR.value)
        output = NarratorOutput(**call.response.content)
        trace = self._trace(run_id, normalized.record_id, model, "ok", call, detail="narrated journey")
        return output, trace
