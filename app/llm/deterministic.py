"""Deterministic LLM provider — the default, offline "model".

Why this exists: the system must run end-to-end with ``docker compose up`` and
zero API keys, and replay must be bit-for-bit reproducible. This provider is a
real, self-contained extraction/verification brain. In ``live`` mode it is
swapped for Gemini/GPT/Claude behind the identical :class:`LLMClient` contract,
so nothing downstream changes.

It is intentionally fallible in generic, data-driven ways (it can be told to
fabricate for the agent-failure probe) so the independent Verifier has something
real to catch.
"""
from __future__ import annotations

from typing import Any

from app.llm.base import LLMClient, LLMRequest, LLMResponse, estimate_tokens
from app.utils.hashing import canonical_json
from app.utils.text import find_injection, parse_amount, value_grounded_in_source

# Business fields the Worker assembles and the Verifier grounds.
BUSINESS_FIELDS = ["entity_name", "amount", "currency", "issued_date", "effective_date", "description"]


class DeterministicLLMClient(LLMClient):
    name = "deterministic"

    def complete(self, request: LLMRequest, model: str) -> LLMResponse:
        if request.task == "worker.assemble":
            content = self._assemble(request.payload)
        elif request.task == "verifier.verify":
            content = self._verify(request.payload)
        elif request.task == "narrator.summarize":
            content = self._narrate(request.payload)
        else:
            content = {"error": f"unknown task {request.task}"}

        raw_text = canonical_json(content)
        tokens_in = estimate_tokens(canonical_json(request.payload) + request.system)
        tokens_out = estimate_tokens(raw_text)
        return LLMResponse(
            content=content, raw_text=raw_text, model=model,
            tokens_in=tokens_in, tokens_out=tokens_out,
        )

    # ------------------------------------------------------------------ #
    # Worker: assemble a draft from the normalized record + abstain
    # ------------------------------------------------------------------ #
    def _assemble(self, payload: dict[str, Any]) -> dict[str, Any]:
        source: dict[str, Any] = payload.get("normalized", {})
        fields = {k: source.get(k) for k in BUSINESS_FIELDS}

        # Confidence reflects how completely the source populated the draft.
        weights = {"entity_name": 0.3, "amount": 0.3, "issued_date": 0.2, "description": 0.2}
        confidence = round(sum(w for k, w in weights.items() if fields.get(k) is not None), 3)

        core_present = sum(1 for k in ("entity_name", "amount") if fields.get(k) is not None)
        abstained = core_present == 0
        abstain_reason = "no core fields (entity_name/amount) to assemble from" if abstained else None
        if abstained:
            confidence = 0.2

        # Generic, config-driven fault injection for the agent-failure probe.
        # NOT keyed to any record id — flips the whole run so the independent
        # Verifier has a real fabrication/malformation to catch.
        fault = _PROBE.get("fault")
        if fault == "hallucination":
            fields["entity_name"] = "GHOST-ENTITY-NOT-IN-SOURCE"
            confidence = 0.95  # over-confident fabrication — exactly the failure mode
        elif fault == "malformed":
            fields["amount"] = {"unparseable": "structure"}  # not a clean scalar

        return {
            "record_id": payload.get("record_id"),
            "fields": fields,
            "confidence": confidence,
            "abstained": abstained,
            "abstain_reason": abstain_reason,
            "rationale": f"assembled draft from {core_present}/2 core normalized fields",
        }

    # ------------------------------------------------------------------ #
    # Verifier: ground the Worker draft against the source + schema check
    # ------------------------------------------------------------------ #
    def _verify(self, payload: dict[str, Any]) -> dict[str, Any]:
        source: dict[str, Any] = payload.get("source_fields", {})
        raw: dict[str, Any] = payload.get("raw", {})
        worker_fields: dict[str, Any] = payload.get("worker_fields", {})

        reason_codes: list[str] = []
        unsupported: list[str] = []

        # 1. Grounding: each Worker value must match the normalized source of
        #    truth or trace back to the raw source. Otherwise it is fabricated.
        for key, value in worker_fields.items():
            if key in ("currency",) or value in (None, ""):
                continue
            src_val = source.get(key)
            if src_val is not None and str(src_val) == str(value):
                continue
            if value_grounded_in_source(value, raw):
                continue
            unsupported.append(key)
        if unsupported:
            reason_codes.append("AGENT_HALLUCINATION")

        # 2. Malformed: Worker amount that is not a clean scalar number.
        wa = worker_fields.get("amount")
        if wa is not None and parse_amount(wa) is None:
            reason_codes.append("AGENT_MALFORMED")

        # 3. Material disagreement on the numeric value vs the source of truth.
        sa = parse_amount(source.get("amount"))
        wa_num = parse_amount(wa)
        if sa is not None and wa_num is not None and abs(sa - wa_num) > 1e-6:
            reason_codes.append("UNVERIFIED_ANOMALY")

        # 4. Injection that survived into a draft text field.
        if find_injection(str(worker_fields.get("description") or "")):
            reason_codes.append("INJECTION_BLOCKED")

        verdict = "fail" if reason_codes else "pass"
        overruled = verdict == "fail" and not payload.get("worker_abstained", False)
        return {
            "record_id": payload.get("record_id"),
            "verdict": verdict,
            "reason_codes": sorted(set(reason_codes)),
            "unsupported_fields": unsupported,
            "overruled_worker": overruled,
            "notes": "grounded worker draft against source of truth + schema check",
        }


    # ------------------------------------------------------------------ #
    # Narrator (4th-agent extension example): explain the record journey.
    # ------------------------------------------------------------------ #
    def _narrate(self, payload: dict[str, Any]) -> dict[str, Any]:
        entity = payload.get("entity_name")
        amount = payload.get("amount")
        approvals = payload.get("approvals", [])
        chain = " -> ".join(approvals) if approvals else "n/a"
        narrative = (
            f"Record {payload.get('record_id')} for {entity} (amount {amount}) was "
            f"assembled by the worker, verified independently, and cleared the "
            f"approval chain [{chain}] before delivery."
        )
        return {"record_id": payload.get("record_id"), "narrative": narrative}


# Process-local probe switch, flipped by the CLI probe commands.
_PROBE: dict[str, Any] = {}


def set_probe_fault(fault: str | None) -> None:
    _PROBE["fault"] = fault
