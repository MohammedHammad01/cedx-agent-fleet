"""Verifier agent — independent grounding check that can OVERRULE the Worker."""
from __future__ import annotations

from app.agents.base import BaseAgent
from app.contracts.agents import AgentContract, VerifierOutput, WorkerOutput
from app.contracts.enums import AgentName
from app.contracts.records import NormalizedRecord, RecordInput
from app.config import get_settings
from app.llm.base import LLMRequest
from app.llm.gateway import CallResult, LLMGateway

VERIFIER_SYSTEM = (
    "You are the independent Verifier agent. You did not produce the draft. "
    "Re-derive fields from the SOURCE, reject any Worker value you cannot ground "
    "(hallucination), reject malformed output, and return a strict pass/fail verdict "
    "with reason codes. You may overrule the Worker."
)


class VerifierAgent(BaseAgent):
    def __init__(self, gateway: LLMGateway) -> None:
        s = get_settings()
        self.contract = AgentContract(
            name=AgentName.VERIFIER, role="verifier", version="1.0.0", prompt_version="verifier-v1",
            models=[s.strong_model], allowed_downstream=[],
        )
        self._gw = gateway

    def verify(
        self, run_id: str, record: RecordInput, n: NormalizedRecord, worker: WorkerOutput, model: str
    ) -> tuple[VerifierOutput, CallResult]:
        request = LLMRequest(
            task="verifier.verify", prompt_version=self.contract.prompt_version, system=VERIFIER_SYSTEM,
            payload={
                "id": record.id,
                "source_fields": {"owner": n.owner, "deadline": n.deadline,
                                  "category": n.category, "amount": n.amount},
                "raw": record.raw,
                "worker_fields": worker.delivered_fields,
                "worker_abstained": worker.abstained,
            },
        )
        call = self._gw.invoke(request, model, agent=AgentName.VERIFIER.value)
        return VerifierOutput(**call.response.content), call
