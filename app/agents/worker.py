"""Worker agent — assemble the branded output; abstain on ambiguity (LOW_CONFIDENCE)."""
from __future__ import annotations

from app.agents.base import BaseAgent
from app.contracts.agents import AgentContract, WorkerOutput
from app.contracts.enums import AgentName
from app.contracts.records import NormalizedRecord
from app.config import get_settings
from app.llm.base import LLMRequest
from app.llm.gateway import CallResult, LLMGateway

WORKER_SYSTEM = (
    "You are the Worker agent. Assemble a branded structured package from the "
    "already-normalized work-request. If the category/notes are too ambiguous to "
    "produce confident output, ABSTAIN. Never fabricate values absent from the source."
)


class WorkerAgent(BaseAgent):
    def __init__(self, gateway: LLMGateway) -> None:
        s = get_settings()
        self.contract = AgentContract(
            name=AgentName.WORKER, role="worker", version="1.0.0", prompt_version="worker-v1",
            models=[s.cheap_model, s.strong_model], allowed_downstream=[AgentName.VERIFIER],
        )
        self._gw = gateway

    def run(self, run_id: str, n: NormalizedRecord, model: str) -> tuple[WorkerOutput, CallResult]:
        request = LLMRequest(
            task="worker.assemble", prompt_version=self.contract.prompt_version, system=WORKER_SYSTEM,
            payload={"id": n.id, "normalized": {
                "owner": n.owner, "deadline": n.deadline, "category": n.category,
                "amount": n.amount, "notes": n.notes, "version": n.version,
            }},
        )
        call = self._gw.invoke(request, model, agent=AgentName.WORKER.value)
        return WorkerOutput(**call.response.content), call
