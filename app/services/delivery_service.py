"""Delivery service — render the branded package after sign-off.

Delivery is gated on the approval state being DELIVERED; the service refuses to
render otherwise, so there is no path to output that skips the approval chain.
"""
from __future__ import annotations

from app.config import get_settings
from app.contracts.approval import ApprovalDecision, DeliveryPackage
from app.contracts.enums import ApprovalState
from app.contracts.records import NormalizedRecord
from app.utils.ids import utcnow_iso


class DeliveryService:
    def __init__(self) -> None:
        self._case_id = get_settings().case_id

    def build(
        self,
        normalized: NormalizedRecord,
        approval_state: ApprovalState,
        approvals: list[ApprovalDecision],
    ) -> DeliveryPackage:
        if approval_state != ApprovalState.DELIVERED:
            raise RuntimeError(f"refusing to deliver record in state {approval_state.value}")

        rendered = (
            f"===== CEDX SETTLEMENT PACKAGE =====\n"
            f"CASE_ID: {self._case_id}\n"
            f"Record: {normalized.record_id}\n"
            f"Entity: {normalized.entity_name}\n"
            f"Amount: {normalized.amount} {normalized.currency}\n"
            f"Issued: {normalized.issued_date}\n"
            f"Effective: {normalized.effective_date}\n"
            f"Summary: {normalized.description or '(none)'}\n"
            f"Approvals: {' -> '.join(d.to_state.value for d in approvals)}\n"
            f"==================================="
        )
        return DeliveryPackage(
            record_id=normalized.record_id,
            case_id=self._case_id,
            entity_name=normalized.entity_name,
            amount=normalized.amount,
            currency=normalized.currency,
            rendered=rendered,
            approvals=approvals,
            delivered_at=utcnow_iso(),
        )
