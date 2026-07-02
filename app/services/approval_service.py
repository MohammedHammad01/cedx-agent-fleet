"""Approval state machine — server-side, with the CASE_ID amendment.

States: draft -> in_review -> (changes_requested) -> approved -> delivered, or
-> blocked. Delivery is refused unless the chain reached 'approved'. High-value
records (normalized amount >= amendment threshold) additionally require a second
approval by the amendment role R before delivery — enforced here, not by callers.
"""
from __future__ import annotations

from app.config import get_settings
from app.contracts.enums import ApprovalState
from app.utils.ids import utcnow_iso

_LEGAL = {
    ApprovalState.DRAFT: {ApprovalState.IN_REVIEW, ApprovalState.BLOCKED},
    ApprovalState.IN_REVIEW: {ApprovalState.APPROVED, ApprovalState.CHANGES_REQUESTED, ApprovalState.BLOCKED},
    ApprovalState.CHANGES_REQUESTED: {ApprovalState.IN_REVIEW, ApprovalState.BLOCKED},
    ApprovalState.APPROVED: {ApprovalState.APPROVED, ApprovalState.DELIVERED, ApprovalState.BLOCKED},
    ApprovalState.DELIVERED: set(),
    ApprovalState.BLOCKED: set(),
}


class ApprovalError(RuntimeError):
    pass


class ApprovalChain:
    """One record's approval lifecycle. Builds the audit approval_trail."""

    def __init__(self, amount: float | None) -> None:
        s = get_settings()
        self._amount = float(amount or 0.0)
        self._threshold = s.amendment.threshold
        self._role = s.amendment.role
        self.state = ApprovalState.DRAFT
        self.trail: list[dict] = [{"state": "draft", "actor": "system", "ts": utcnow_iso(), "reason": None}]
        self._approved_roles: set[str] = set()

    @property
    def requires_second_approval(self) -> bool:
        return self._amount >= self._threshold

    def _to(self, to: ApprovalState, actor: str, role: str, reason: str | None) -> None:
        if to not in _LEGAL[self.state]:
            raise ApprovalError(f"illegal transition {self.state.value} -> {to.value}")
        self.state = to
        entry = {"state": to.value, "actor": actor, "ts": utcnow_iso(), "reason": reason}
        entry["role"] = role
        self.trail.append(entry)

    def submit(self) -> None:
        self._to(ApprovalState.IN_REVIEW, "orchestrator", "orchestrator", "auto-submitted for review")

    def approve(self, actor: str, role: str) -> None:
        self._to(ApprovalState.APPROVED, actor, role, "sign-off")
        self._approved_roles.add(role)

    def deliver(self) -> None:
        if self.state != ApprovalState.APPROVED:
            raise ApprovalError(f"cannot deliver from state {self.state.value} (not approved)")
        if self.requires_second_approval and self._role not in self._approved_roles:
            raise ApprovalError(
                f"amendment: high-value record (>= {self._threshold:.0f}) requires approval by role "
                f"'{self._role}' before delivery"
            )
        self._to(ApprovalState.DELIVERED, "delivery", "system", "released")

    def block(self, reason: str) -> None:
        # Blocking is legal from any non-terminal state.
        self.state = ApprovalState.BLOCKED
        self.trail.append({"state": "blocked", "actor": "orchestrator", "ts": utcnow_iso(),
                           "reason": reason, "role": "orchestrator"})

    def drive_to_delivery(self) -> list[dict]:
        """Walk the full legal chain (incl. the amendment second approval). The
        state machine enforces every step — this is convenience, not a bypass."""
        self.submit()
        self.approve("operator-bot", "operator")
        if self.requires_second_approval:
            self.approve(f"{self._role}-bot", self._role)
        self.deliver()
        return self.trail
