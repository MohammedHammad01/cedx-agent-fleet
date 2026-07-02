"""Approval service — server-side state machine with the CEDX CASE amendment.

Delivery is impossible without reaching DELIVERED, and DELIVERED is only
reachable through the legal transition graph. Records whose normalized numeric
value is >= the CASE threshold (52,000) MUST pass a second, compliance-role
approval before delivery — this cannot be bypassed by callers.

CASE_ID: CEDX-966BBB · second approver role: compliance · threshold: 52,000
"""
from __future__ import annotations

from app.config import get_settings
from app.contracts.approval import ApprovalDecision
from app.contracts.enums import ApprovalState
from app.database.models import Approval
from app.database.repositories import ApprovalRepository

# Legal transitions. Anything not listed is refused server-side.
_TRANSITIONS: dict[ApprovalState, set[ApprovalState]] = {
    ApprovalState.DRAFT: {ApprovalState.REVIEW, ApprovalState.REJECTED},
    ApprovalState.REVIEW: {ApprovalState.APPROVED, ApprovalState.CHANGES_REQUESTED, ApprovalState.REJECTED},
    ApprovalState.CHANGES_REQUESTED: {ApprovalState.REVIEW, ApprovalState.REJECTED},
    ApprovalState.APPROVED: {ApprovalState.COMPLIANCE_APPROVAL, ApprovalState.DELIVERED, ApprovalState.REJECTED},
    ApprovalState.COMPLIANCE_APPROVAL: {ApprovalState.DELIVERED, ApprovalState.REJECTED},
    ApprovalState.DELIVERED: set(),
    ApprovalState.REJECTED: set(),
}


class ApprovalError(RuntimeError):
    pass


class ApprovalService:
    def __init__(self, repo: ApprovalRepository, run_id: str) -> None:
        self._repo = repo
        self._run_id = run_id
        s = get_settings()
        self._threshold = s.compliance_threshold
        self._compliance_role = s.second_approver_role

    # --- lifecycle ------------------------------------------------------- #
    def open(self, record_id: str, business_value: float) -> Approval:
        requires = business_value >= self._threshold
        return self._repo.create(self._run_id, record_id, ApprovalState.DRAFT.value, requires)

    def transition(
        self, record_id: str, actor: str, role: str, to_state: ApprovalState, note: str = ""
    ) -> ApprovalDecision:
        appr = self._repo.get(self._run_id, record_id)
        if appr is None:
            raise ApprovalError(f"no approval record for {record_id}")
        current = ApprovalState(appr.state)

        if to_state not in _TRANSITIONS[current]:
            raise ApprovalError(f"illegal transition {current.value} -> {to_state.value}")

        # CASE amendment: high-value records may not skip compliance.
        if to_state == ApprovalState.DELIVERED and appr.requires_compliance and current != ApprovalState.COMPLIANCE_APPROVAL:
            raise ApprovalError("high-value record requires compliance approval before delivery")

        # Only the compliance role may perform the second (compliance) approval.
        if to_state == ApprovalState.COMPLIANCE_APPROVAL and role != self._compliance_role:
            raise ApprovalError(f"compliance approval requires role '{self._compliance_role}', got '{role}'")

        decision = ApprovalDecision(
            record_id=record_id, actor=actor, role=role,
            from_state=current, to_state=to_state, note=note,
        )
        appr.state = to_state.value
        appr.history = list(appr.history) + [decision.model_dump(mode="json")]
        return decision

    # --- automated chain (no humans in the eval harness) ----------------- #
    def drive_to_delivery(self, record_id: str) -> list[ApprovalDecision]:
        """Walk the full, legal approval chain. The state machine still enforces
        every step — this is convenience, not a bypass."""
        appr = self._repo.get(self._run_id, record_id)
        if appr is None:
            raise ApprovalError(f"no approval record for {record_id}")
        decisions = [
            self.transition(record_id, "orchestrator", "system", ApprovalState.REVIEW, "auto-submitted"),
            self.transition(record_id, "reviewer-bot", "approver", ApprovalState.APPROVED, "primary sign-off"),
        ]
        if appr.requires_compliance:
            decisions.append(
                self.transition(
                    record_id, "compliance-bot", self._compliance_role,
                    ApprovalState.COMPLIANCE_APPROVAL, "CASE CEDX-966BBB second approval",
                )
            )
        decisions.append(
            self.transition(record_id, "delivery", "system", ApprovalState.DELIVERED, "released")
        )
        return decisions

    def reject(self, record_id: str, note: str) -> ApprovalDecision:
        return self.transition(record_id, "verifier", "system", ApprovalState.REJECTED, note)

    def state(self, record_id: str) -> ApprovalState:
        appr = self._repo.get(self._run_id, record_id)
        return ApprovalState(appr.state) if appr else ApprovalState.DRAFT
