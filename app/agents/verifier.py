"""Verifier agent — independent check that can OVERRULE the Worker.

It re-derives the fields from the source itself (not from the Worker's draft),
checks every Worker-asserted value is grounded in the source, validates schema,
and emits a pass/fail verdict plus reason codes. It calls no downstream agent.
"""
from __future__ import annotations

from app.agents.base import BaseAgent
from app.contracts.agents import AgentContract, AgentTrace, VerifierOutput, WorkerOutput
from app.contracts.enums import AgentName
from app.contracts.records import NormalizedRecord, RecordInput
from app.llm.base import LLMRequest
from app.llm.gateway import LLMGateway

_BUSINESS_FIELDS = ["entity_name", "amount", "currency", "issued_date", "effective_date", "description"]

VERIFIER_SYSTEM = (
    "You are the independent Verifier agent. You did not produce the draft. "
    "Re-derive fields from the SOURCE only, reject any Worker value you cannot "
    "ground in the source (hallucination), reject malformed output, and return a "
    "strict pass/fail verdict with reason codes. You may overrule the Worker."
)


class VerifierAgent(BaseAgent):
    contract = AgentContract(
        name=AgentName.VERIFIER,
        version="1.0.0",
        prompt_version="verifier-v1",
        allowed_downstream=[],  # terminal — a verifier that delegates isn't independent
    )

    def __init__(self, gateway: LLMGateway) -> None:
        self._gw = gateway

    def verify(
        self,
        run_id: str,
        record: RecordInput,
        normalized: NormalizedRecord,
        worker: WorkerOutput,
        model: str,
    ) -> tuple[VerifierOutput, AgentTrace]:
        source = normalized.model_dump(mode="json")
        request = LLMRequest(
            task="verifier.verify",
            prompt_version=self.contract.prompt_version,
            system=VERIFIER_SYSTEM,
            payload={
                "record_id": record.record_id,
                "raw": record.raw,
                "source_fields": {k: source.get(k) for k in _BUSINESS_FIELDS},
                "worker_fields": worker.fields,
                "worker_confidence": worker.confidence,
                "worker_abstained": worker.abstained,
            },
        )
        call = self._gw.invoke(request, model, agent=AgentName.VERIFIER.value)
        output = VerifierOutput(**call.response.content)
        status = "overruled" if output.overruled_worker else ("ok" if output.verdict.value == "pass" else "error")
        trace = self._trace(
            run_id, record.record_id, model, status, call,
            detail=f"verdict={output.verdict.value} reasons={[r.value for r in output.reason_codes]}",
        )
        return output, trace
