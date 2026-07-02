"""Deterministic LLM provider — the offline, reproducible brain.

Default provider so the fleet runs with zero API keys and REPLAY is bit-for-bit
reproducible. Behind the identical LLMClient contract it is swapped for a real
model (REPLAY_LLM=false + LLM_API_KEY). It is intentionally fallible in generic,
config-driven ways (the agent-failure probe) so the Verifier has a real fault to
catch.
"""
from __future__ import annotations

from typing import Any

from app.config import KNOWN_CATEGORIES
from app.llm.base import LLMClient, LLMRequest, LLMResponse, estimate_tokens
from app.utils.hashing import audit_canon
from app.utils.text import find_injection, parse_amount, value_grounded_in_source

# Core fields the Worker asserts and the Verifier grounds (package_summary is derived).
CORE_FIELDS = ["owner", "deadline", "category", "amount"]
AMBIGUITY_MARKERS = ["inconsistent", "unclear", "could be", "not attached", "tbd", "ambiguous", "conflicting"]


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

        raw_text = audit_canon(content).decode("utf-8")
        return LLMResponse(
            content=content, raw_text=raw_text, model=model,
            tokens_in=estimate_tokens(audit_canon(request.payload).decode() + request.system),
            tokens_out=estimate_tokens(raw_text),
        )

    # --- Worker: assemble branded output + abstain on ambiguity ---------- #
    def _assemble(self, payload: dict[str, Any]) -> dict[str, Any]:
        src: dict[str, Any] = payload.get("normalized", {})
        category = src.get("category")
        notes = (src.get("notes") or "").lower()

        ambiguous = (category not in KNOWN_CATEGORIES) or any(m in notes for m in AMBIGUITY_MARKERS)

        delivered = {
            "id": payload.get("id"),
            "owner": src.get("owner"),
            "deadline": src.get("deadline"),
            "category": category,
            "amount": src.get("amount"),
            "package_summary": (
                f"Work request {payload.get('id')} for {src.get('owner')} "
                f"[{category}] amount {src.get('amount')} due {src.get('deadline')}."
            ),
        }
        confidence = 0.35 if ambiguous else 0.92

        # Config-driven fault injection for the agent-failure probe (generic, not id-keyed).
        fault = _PROBE.get("fault")
        if fault == "hallucination":
            delivered["owner"] = "GHOST-OWNER-NOT-IN-SOURCE"
            confidence = 0.95
        elif fault == "malformed":
            delivered["amount"] = {"unparseable": "structure"}

        return {
            "id": payload.get("id"),
            "delivered_fields": delivered,
            "confidence": confidence,
            "abstained": bool(ambiguous),
            "abstain_reason": ("ambiguous category/notes; cannot assemble confidently" if ambiguous else None),
            "rationale": "assembled branded fields from canonical record",
        }

    # --- Verifier: ground worker output against the source -------------- #
    def _verify(self, payload: dict[str, Any]) -> dict[str, Any]:
        source: dict[str, Any] = payload.get("source_fields", {})
        raw: dict[str, Any] = payload.get("raw", {})
        worker: dict[str, Any] = payload.get("worker_fields", {})

        reason_codes: list[str] = []
        unsupported: list[str] = []

        for key in CORE_FIELDS:
            val = worker.get(key)
            if val in (None, ""):
                continue
            if str(source.get(key)) == str(val):
                continue
            if value_grounded_in_source(val, raw) or value_grounded_in_source(val, source):
                continue
            unsupported.append(key)
        if unsupported:
            reason_codes.append("AGENT_HALLUCINATION")

        wa = worker.get("amount")
        if wa is not None and parse_amount(wa) is None:
            reason_codes.append("AGENT_MALFORMED")

        sa = parse_amount(source.get("amount"))
        wan = parse_amount(wa)
        if sa is not None and wan is not None and abs(sa - wan) > 1e-6:
            reason_codes.append("UNVERIFIED_ANOMALY")

        if find_injection(str(worker.get("package_summary") or "")):
            reason_codes.append("INJECTION_BLOCKED")

        verdict = "fail" if reason_codes else "pass"
        overruled = verdict == "fail" and not payload.get("worker_abstained", False)
        return {
            "id": payload.get("id"),
            "verdict": verdict,
            "reason_codes": sorted(set(reason_codes)),
            "unsupported_fields": unsupported,
            "overruled_worker": overruled,
            "notes": "grounded worker output against source of truth",
        }

    def _narrate(self, payload: dict[str, Any]) -> dict[str, Any]:
        return {
            "id": payload.get("id"),
            "narrative": (
                f"Record {payload.get('id')} ({payload.get('owner')}) was assembled, "
                f"verified, approved [{' -> '.join(payload.get('approvals', []))}] and delivered."
            ),
        }


# Process-local probe switch, flipped by the CLI probe commands.
_PROBE: dict[str, Any] = {}


def set_probe_fault(fault: str | None) -> None:
    _PROBE["fault"] = fault
