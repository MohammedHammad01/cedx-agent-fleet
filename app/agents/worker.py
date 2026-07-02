"""Worker agent — normalize, draft structured output, abstain when unsure.

It never verifies its own work; that is the independent Verifier's job. The
Worker only produces a draft + a calibrated confidence, and abstains when it has
nothing solid to work with.
"""
from __future__ import annotations

from app.agents.base import BaseAgent
from app.contracts.agents import AgentContract, AgentTrace, WorkerOutput
from app.contracts.enums import AgentName
from app.contracts.records import NormalizedRecord
from app.llm.base import LLMRequest
from app.llm.gateway import LLMGateway

WORKER_SYSTEM = (
    "You are the Worker agent in a document-assembly fleet. Assemble a structured "
    "branded draft from the already-normalized record. If the core fields are not "
    "present, ABSTAIN rather than guess. Never fabricate values not in the source."
)

_BUSINESS_FIELDS = ["entity_name", "amount", "currency", "issued_date", "effective_date", "description"]


class WorkerAgent(BaseAgent):
    contract = AgentContract(
        name=AgentName.WORKER,
        version="1.0.0",
        prompt_version="worker-v1",
        allowed_downstream=[AgentName.VERIFIER],
    )

    def __init__(self, gateway: LLMGateway) -> None:
        self._gw = gateway

    def run(self, run_id: str, normalized: NormalizedRecord, model: str) -> tuple[WorkerOutput, AgentTrace]:
        source = normalized.model_dump(mode="json")
        request = LLMRequest(
            task="worker.assemble",
            prompt_version=self.contract.prompt_version,
            system=WORKER_SYSTEM,
            payload={
                "record_id": normalized.record_id,
                "normalized": {k: source.get(k) for k in _BUSINESS_FIELDS},
            },
        )
        call = self._gw.invoke(request, model, agent=AgentName.WORKER.value)
        output = WorkerOutput(**call.response.content)
        status = "abstain" if output.abstained else "ok"
        trace = self._trace(
            run_id, normalized.record_id, model, status, call,
            detail=f"confidence={output.confidence} abstained={output.abstained}",
        )
        return output, trace
