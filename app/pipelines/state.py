"""Typed LangGraph state — one record's journey through the fleet."""
from __future__ import annotations

from typing import Any, TypedDict

from app.contracts.agents import VerifierOutput, WorkerOutput
from app.contracts.approval import DeliveryPackage
from app.contracts.enums import RecordDisposition
from app.contracts.records import NormalizedRecord, RecordInput


class RecordState(TypedDict, total=False):
    run_id: str
    record: RecordInput
    normalized: NormalizedRecord
    reason_codes: list[str]          # accumulated reason-code values
    detail: list[str]                # human-readable reasons
    worker: WorkerOutput
    verifier: VerifierOutput
    attempt: int
    model: str
    disposition: str                 # RecordDisposition value
    delivery: DeliveryPackage
    scratch: dict[str, Any]
