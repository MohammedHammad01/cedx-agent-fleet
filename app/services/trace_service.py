"""Trace / lineage reconstruction from the audit bundle (out/audit.json).

Powers `make trace ID=<id>` and `make replay ID=<id>` — a record's full agent
decision path and data lineage rebuilt from the log alone. Read-only.
"""
from __future__ import annotations

import json
import os

from app.config import get_settings


def _load_audit() -> dict:
    path = os.path.join(get_settings().out_dir, "audit.json")
    if not os.path.exists(path):
        raise FileNotFoundError(f"{path} not found — run `make demo` first")
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def record_trace(record_id: str) -> dict | None:
    audit = _load_audit()
    rec = next((r for r in audit["records"] if r["id"] == record_id), None)
    if rec is None:
        return None
    events = [e for e in audit["events"] if e.get("record_id") == record_id]
    return {
        "id": record_id,
        "status": rec["status"],
        "reason_code": rec.get("reason_code"),
        "reason_class": rec.get("reason_class"),
        "source_format": rec["source_format"],
        "agent_trace": rec["agent_trace"],
        "approval_trail": rec["approval_trail"],
        "transcript_hash": rec.get("transcript_hash"),
        "delivered_fields": rec.get("delivered_fields"),
        "events": events,
    }


def record_lineage(record_id: str) -> dict | None:
    """Data lineage: source -> transcript -> delivered fields, from the log alone."""
    audit = _load_audit()
    rec = next((r for r in audit["records"] if r["id"] == record_id), None)
    if rec is None:
        return None
    return {
        "id": record_id,
        "source_format": rec["source_format"],
        "source_version_hash": rec.get("source_version_hash"),
        "transcript_hash": rec.get("transcript_hash"),
        "delivered_fields_hash": rec.get("delivered_fields_hash"),
        "delivered_fields": rec.get("delivered_fields"),
        "worker_and_verifier": [
            {"agent": s["agent"], "model": s.get("model"), "verdict": s.get("verdict"),
             "transcript_hash": s.get("transcript_hash"), "status": s["status"]}
            for s in rec["agent_trace"] if s["agent"] in ("worker", "verifier")
        ],
        "approval_chain": [t["state"] for t in rec["approval_trail"]],
    }
