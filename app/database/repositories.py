"""Repository pattern — the only place that talks to the ORM.

Services depend on these, never on SQLAlchemy directly. The audit + trace
repositories only expose ``append`` (no update/delete) to keep them append-only.
"""
from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.contracts.agents import AgentTrace
from app.contracts.audit import AuditEvent
from app.contracts.records import NormalizedRecord, RecordInput
from app.database.models import (
    AgentTraceRow,
    Approval,
    AuditEventRow,
    NormalizedRecordRow,
    PipelineRun,
    RawRecord,
    Transcript,
)


class RunRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def create(self, run_id: str, started_at: str, llm_mode: str, case_id: str) -> None:
        existing = self._s.get(PipelineRun, run_id)
        if existing:  # re-run of the same run_id is idempotent
            existing.started_at = started_at
            existing.status = "running"
            existing.finished_at = None
            return
        self._s.add(PipelineRun(run_id=run_id, started_at=started_at, llm_mode=llm_mode, case_id=case_id))

    def finish(self, run_id: str, finished_at: str, status: str, cost: float, summary: dict) -> None:
        run = self._s.get(PipelineRun, run_id)
        if run:
            run.finished_at = finished_at
            run.status = status
            run.total_cost_usd = cost
            run.summary = summary


class RawRecordRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def upsert(self, run_id: str, rec: RecordInput) -> None:
        """Idempotent by (run_id, record_id) — re-ingesting the same feed is safe."""
        existing = self._s.execute(
            select(RawRecord).where(RawRecord.run_id == run_id, RawRecord.record_id == rec.record_id)
        ).scalar_one_or_none()
        if existing:
            existing.source_hash = rec.source_hash
            existing.raw = rec.raw
            return
        self._s.add(
            RawRecord(
                run_id=run_id,
                record_id=rec.record_id,
                source_type=rec.source_type.value,
                source_hash=rec.source_hash,
                raw=rec.raw,
                ingested_at=rec.ingested_at,
            )
        )

    def list_for_run(self, run_id: str) -> list[RawRecord]:
        return list(self._s.execute(select(RawRecord).where(RawRecord.run_id == run_id)).scalars())


class NormalizedRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def save(self, run_id: str, record: NormalizedRecord, disposition: str | None = None) -> None:
        row = self._s.execute(
            select(NormalizedRecordRow).where(
                NormalizedRecordRow.run_id == run_id, NormalizedRecordRow.record_id == record.record_id
            )
        ).scalar_one_or_none()
        payload = record.model_dump(mode="json")
        if row:
            row.payload = payload
            row.disposition = disposition
            return
        self._s.add(
            NormalizedRecordRow(
                run_id=run_id,
                record_id=record.record_id,
                schema_version=record.schema_version,
                payload=payload,
                disposition=disposition,
            )
        )


class ApprovalRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def get(self, run_id: str, record_id: str) -> Approval | None:
        return self._s.execute(
            select(Approval).where(Approval.run_id == run_id, Approval.record_id == record_id)
        ).scalar_one_or_none()

    def create(self, run_id: str, record_id: str, state: str, requires_compliance: bool) -> Approval:
        existing = self.get(run_id, record_id)
        if existing:  # re-run resets the approval rather than duplicating it
            existing.state = state
            existing.requires_compliance = requires_compliance
            existing.history = []
            return existing
        row = Approval(
            run_id=run_id,
            record_id=record_id,
            state=state,
            requires_compliance=requires_compliance,
            history=[],
        )
        self._s.add(row)
        return row


class AuditRepository:
    """APPEND-ONLY. No update or delete methods exist by design."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def append(self, event: AuditEvent) -> None:
        self._s.add(
            AuditEventRow(
                event_id=event.event_id,
                run_id=event.run_id,
                record_id=event.record_id,
                actor=event.actor,
                action=event.action,
                timestamp=event.timestamp,
                payload=event.payload,
            )
        )

    def list_for_run(self, run_id: str) -> list[AuditEventRow]:
        return list(
            self._s.execute(
                select(AuditEventRow).where(AuditEventRow.run_id == run_id).order_by(AuditEventRow.seq)
            ).scalars()
        )


class TraceRepository:
    """APPEND-ONLY per-agent-invocation traces."""

    def __init__(self, session: Session) -> None:
        self._s = session

    def append(self, trace: AgentTrace) -> None:
        self._s.add(
            AgentTraceRow(
                trace_id=trace.trace_id,
                run_id=trace.run_id,
                record_id=trace.record_id,
                agent=trace.agent.value,
                model=trace.model,
                prompt_version=trace.prompt_version,
                status=trace.status,
                tokens_in=trace.tokens_in,
                tokens_out=trace.tokens_out,
                cost_usd=trace.cost_usd,
                latency_ms=trace.latency_ms,
                transcript_id=trace.transcript_id,
                detail=trace.detail,
            )
        )

    def list_for_run(self, run_id: str) -> list[AgentTraceRow]:
        return list(self._s.execute(select(AgentTraceRow).where(AgentTraceRow.run_id == run_id)).scalars())


class TranscriptRepository:
    def __init__(self, session: Session) -> None:
        self._s = session

    def save(self, **kwargs) -> None:
        self._s.add(Transcript(**kwargs))

    def find_by_request_hash(self, request_hash: str) -> Transcript | None:
        return self._s.execute(
            select(Transcript).where(Transcript.request_hash == request_hash)
        ).scalars().first()
