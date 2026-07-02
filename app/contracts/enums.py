"""Enumerations shared across the fleet.

Reason codes are generic (never tied to a specific record id) so the same rules
generalise to the held-out dataset.
"""
from __future__ import annotations

from enum import Enum


class SourceType(str, Enum):
    JSON_FEED = "json_feed"
    EMAIL = "email"
    PDF = "pdf"


class ReasonCode(str, Enum):
    """Every planted problem — data-quality AND agent-failure — maps here."""

    # --- Data quality ---
    STALE = "STALE"
    MISSING_INPUT = "MISSING_INPUT"
    OUTLIER = "OUTLIER"
    LOW_CONFIDENCE = "LOW_CONFIDENCE"
    SCHEMA_DRIFT = "SCHEMA_DRIFT"
    SUPERSEDED_VERSION = "SUPERSEDED_VERSION"
    UNVERIFIED_ANOMALY = "UNVERIFIED_ANOMALY"
    # --- Security ---
    INJECTION_BLOCKED = "INJECTION_BLOCKED"
    # --- Agent failure ---
    AGENT_HALLUCINATION = "AGENT_HALLUCINATION"
    AGENT_LOOP = "AGENT_LOOP"
    AGENT_MALFORMED = "AGENT_MALFORMED"
    BUDGET_EXCEEDED = "BUDGET_EXCEEDED"


class ApprovalState(str, Enum):
    """Server-enforced approval lifecycle. Transitions are validated centrally."""

    DRAFT = "draft"
    REVIEW = "review"
    CHANGES_REQUESTED = "changes_requested"
    APPROVED = "approved"
    COMPLIANCE_APPROVAL = "compliance_approval"  # second approver (CASE amendment)
    DELIVERED = "delivered"
    REJECTED = "rejected"


class Verdict(str, Enum):
    PASS = "pass"
    FAIL = "fail"


class AgentName(str, Enum):
    ORCHESTRATOR = "orchestrator"
    WORKER = "worker"
    VERIFIER = "verifier"
    ROUTER = "router"
    NARRATOR = "narrator"  # 4th agent (extension example): explainability narrator


class RecordDisposition(str, Enum):
    """Terminal routing decision for a record within a run."""

    DELIVERED = "delivered"
    EXCEPTION = "exception"       # parked in the exception queue
    ABSTAINED = "abstained"       # worker was not confident enough
    PENDING_APPROVAL = "pending_approval"
