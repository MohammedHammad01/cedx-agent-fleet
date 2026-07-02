"""Audit + exception contracts (the append-only record of everything)."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.contracts.enums import ReasonCode


class AuditEvent(BaseModel):
    """Append-only audit event. Never mutated after write."""

    seq: int
    event_id: str
    run_id: str
    record_id: str | None
    actor: str          # agent name, service name, or human role
    action: str         # e.g. intake.persisted, verifier.failed, approval.transition
    timestamp: str
    payload: dict[str, Any] = Field(default_factory=dict)


class ExceptionItem(BaseModel):
    """A blocked record parked in the exception queue with its reason codes."""

    record_id: str
    run_id: str
    reason_codes: list[ReasonCode]
    detail: str = ""
    source_hash: str | None = None
    created_at: str
