"""Approval + delivery contracts."""
from __future__ import annotations

from pydantic import BaseModel, Field

from app.contracts.enums import ApprovalState


class ApprovalDecision(BaseModel):
    """A single sign-off action against a record's approval record."""

    record_id: str
    actor: str
    role: str  # reviewer | approver | compliance
    from_state: ApprovalState
    to_state: ApprovalState
    note: str = ""


class DeliveryPackage(BaseModel):
    """Branded output emitted only after the approval chain completes."""

    record_id: str
    case_id: str
    entity_name: str | None
    amount: float | None
    currency: str
    brand: str = "CEDX"
    document_type: str = "settlement_package"
    rendered: str = ""  # human-readable branded body
    approvals: list[ApprovalDecision] = Field(default_factory=list)
    delivered_at: str | None = None
