"""Audit service — the append-only spine.

Wraps the append-only repositories. There is deliberately no update or delete
path: history is written once and only ever read back. Both workflow events and
per-agent traces flow through here so a record's full story is reconstructable.
"""
from __future__ import annotations

from app.contracts.agents import AgentTrace
from app.contracts.audit import AuditEvent
from app.database.repositories import AuditRepository, TraceRepository
from app.utils.ids import new_id, seq, utcnow_iso


class AuditService:
    def __init__(self, audit_repo: AuditRepository, trace_repo: TraceRepository, run_id: str) -> None:
        self._audit = audit_repo
        self._traces = trace_repo
        self._run_id = run_id

    def event(self, actor: str, action: str, record_id: str | None = None, **payload) -> AuditEvent:
        evt = AuditEvent(
            seq=seq(),
            event_id=new_id("evt"),
            run_id=self._run_id,
            record_id=record_id,
            actor=actor,
            action=action,
            timestamp=utcnow_iso(),
            payload=payload,
        )
        self._audit.append(evt)
        return evt

    def trace(self, trace: AgentTrace) -> None:
        self._traces.append(trace)
