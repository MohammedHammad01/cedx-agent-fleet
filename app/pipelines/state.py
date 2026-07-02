"""Typed LangGraph state — one record's journey through the fleet."""
from __future__ import annotations

from typing import Any, TypedDict

from app.contracts.agents import VerifierOutput, WorkerOutput
from app.contracts.records import NormalizedRecord, RecordInput


class RecordState(TypedDict, total=False):
    record: RecordInput
    normalized: NormalizedRecord
    spans: list[dict]              # agent_trace (list of AgentSpan dicts)
    reason_codes: list[str]
    notes: list[str]
    attempt: int
    steps: int
    spent_usd: float
    worker: WorkerOutput
    verifier: VerifierOutput
    status: str                    # delivered | exception
    reason_code: str | None
    reason_class: str | None
    delivered_fields: dict[str, Any] | None
    transcript_hash: str | None
    delivered_fields_hash: str | None
    approval_trail: list[dict]
    drift: bool
