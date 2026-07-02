"""Trace service — reconstruct a record's or run's full history from the audit
spine. Powers ``make trace`` and the API trace endpoints. Read-only.
"""
from __future__ import annotations

from sqlalchemy import select

from app.database.engine import session_scope
from app.database.models import AgentTraceRow, AuditEventRow, Transcript


def run_history(run_id: str) -> dict:
    with session_scope() as s:
        events = list(s.execute(
            select(AuditEventRow).where(AuditEventRow.run_id == run_id).order_by(AuditEventRow.seq)
        ).scalars())
        traces = list(s.execute(
            select(AgentTraceRow).where(AgentTraceRow.run_id == run_id)
        ).scalars())
        return {
            "run_id": run_id,
            "events": [_event(e) for e in events],
            "agent_traces": [_trace(t) for t in traces],
        }


def record_history(record_id: str) -> dict:
    with session_scope() as s:
        events = list(s.execute(
            select(AuditEventRow).where(AuditEventRow.record_id == record_id).order_by(AuditEventRow.seq)
        ).scalars())
        traces = list(s.execute(
            select(AgentTraceRow).where(AgentTraceRow.record_id == record_id)
        ).scalars())
        return {
            "record_id": record_id,
            "events": [_event(e) for e in events],
            "agent_traces": [_trace(t) for t in traces],
        }


def transcript(transcript_id: str) -> dict | None:
    with session_scope() as s:
        row = s.execute(select(Transcript).where(Transcript.transcript_id == transcript_id)).scalars().first()
        if row is None:
            return None
        return {
            "transcript_id": row.transcript_id,
            "agent": row.agent,
            "model": row.model,
            "prompt_version": row.prompt_version,
            "request_hash": row.request_hash,
            "response_hash": row.response_hash,
            "request": row.request,
            "response": row.response,
        }


def _event(e: AuditEventRow) -> dict:
    return {"seq": e.seq, "actor": e.actor, "action": e.action, "record_id": e.record_id,
            "timestamp": e.timestamp, "payload": e.payload}


def _trace(t: AgentTraceRow) -> dict:
    return {"agent": t.agent, "model": t.model, "status": t.status, "record_id": t.record_id,
            "cost_usd": t.cost_usd, "latency_ms": t.latency_ms, "tokens_in": t.tokens_in,
            "tokens_out": t.tokens_out, "transcript_id": t.transcript_id, "detail": t.detail}
