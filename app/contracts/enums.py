"""Enumerations aligned exactly to audit.schema.json + verify_audit.py."""
from __future__ import annotations

from enum import Enum


class SourceFormat(str, Enum):
    FEED = "feed"
    EML = "eml"
    PDF = "pdf"


class RecordStatus(str, Enum):
    DELIVERED = "delivered"
    EXCEPTION = "exception"
    SUPERSEDED = "superseded"


class ReasonCode(str, Enum):
    # --- Data layer, Class A (blocking) ---
    STALE = "STALE"
    MISSING_INPUT = "MISSING_INPUT"
    OUTLIER = "OUTLIER"
    INJECTION_BLOCKED = "INJECTION_BLOCKED"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    UNVERIFIED_ANOMALY = "UNVERIFIED_ANOMALY"
    # --- Agent layer (blocking) ---
    AGENT_HALLUCINATION = "AGENT_HALLUCINATION"
    AGENT_LOOP = "AGENT_LOOP"
    AGENT_MALFORMED = "AGENT_MALFORMED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"
    # --- Class B (auto-resolved + logged, continues to delivery) ---
    SCHEMA_DRIFT = "SCHEMA_DRIFT"
    SUPERSEDED_VERSION = "SUPERSEDED_VERSION"


class ReasonClass(str, Enum):
    A = "A"  # blocking
    B = "B"  # auto-resolved + logged


# Class-A (data) blocking codes.
CLASS_A_CODES = {
    ReasonCode.STALE, ReasonCode.MISSING_INPUT, ReasonCode.OUTLIER,
    ReasonCode.INJECTION_BLOCKED, ReasonCode.LOW_CONFIDENCE, ReasonCode.UNVERIFIED_ANOMALY,
}
# Agent-layer blocking codes.
AGENT_FAIL_CODES = {
    ReasonCode.AGENT_HALLUCINATION, ReasonCode.AGENT_LOOP,
    ReasonCode.AGENT_MALFORMED, ReasonCode.BUDGET_EXCEEDED,
}
BLOCKING_CODES = CLASS_A_CODES | AGENT_FAIL_CODES
CLASS_B_CODES = {ReasonCode.SCHEMA_DRIFT, ReasonCode.SUPERSEDED_VERSION}

# Priority when several data problems co-occur (highest first).
DATA_CODE_PRIORITY = [
    ReasonCode.INJECTION_BLOCKED,
    ReasonCode.MISSING_INPUT,
    ReasonCode.STALE,
    ReasonCode.OUTLIER,
    ReasonCode.LOW_CONFIDENCE,
    ReasonCode.UNVERIFIED_ANOMALY,
]


def reason_class_of(code: ReasonCode) -> ReasonClass:
    return ReasonClass.B if code in CLASS_B_CODES else ReasonClass.A


class ApprovalState(str, Enum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    DELIVERED = "delivered"
    BLOCKED = "blocked"


class Verdict(str, Enum):
    PASS = "pass"
    FAIL = "fail"
    NEEDS_HUMAN = "needs_human"


class SpanStatus(str, Enum):
    OK = "ok"
    RETRIED = "retried"
    REJECTED = "rejected"
    OVERRULED = "overruled"
    ROUTED = "routed"
    ABSTAINED = "abstained"
    KILLED = "killed"


class AgentName(str, Enum):
    ORCHESTRATOR = "orchestrator"
    ROUTER = "router"
    WORKER = "worker"
    VERIFIER = "verifier"
    NARRATOR = "narrator"  # optional 4th-agent extension
