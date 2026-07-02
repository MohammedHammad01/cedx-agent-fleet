"""Approval state machine + CASE amendment enforcement."""
from __future__ import annotations

import pytest

from app.contracts.enums import ApprovalState
from app.database.engine import session_scope
from app.database.repositories import ApprovalRepository
from app.services.approval_service import ApprovalError, ApprovalService


def _svc(session, run_id):
    return ApprovalService(ApprovalRepository(session), run_id)


def test_low_value_delivers_without_compliance():
    with session_scope() as s:
        svc = _svc(s, "t-approval-low")
        svc.open("r-low", business_value=100)
        decisions = svc.drive_to_delivery("r-low")
        assert svc.state("r-low") == ApprovalState.DELIVERED
        assert ApprovalState.COMPLIANCE_APPROVAL not in {d.to_state for d in decisions}


def test_high_value_requires_compliance():
    with session_scope() as s:
        svc = _svc(s, "t-approval-high")
        svc.open("r-high", business_value=90000)
        decisions = svc.drive_to_delivery("r-high")
        assert ApprovalState.COMPLIANCE_APPROVAL in {d.to_state for d in decisions}
        assert svc.state("r-high") == ApprovalState.DELIVERED


def test_high_value_cannot_skip_compliance():
    with session_scope() as s:
        svc = _svc(s, "t-approval-skip")
        svc.open("r-skip", business_value=90000)
        svc.transition("r-skip", "u", "system", ApprovalState.REVIEW)
        svc.transition("r-skip", "u", "approver", ApprovalState.APPROVED)
        with pytest.raises(ApprovalError):
            svc.transition("r-skip", "u", "approver", ApprovalState.DELIVERED)


def test_illegal_transition_rejected():
    with session_scope() as s:
        svc = _svc(s, "t-approval-illegal")
        svc.open("r-x", business_value=100)
        with pytest.raises(ApprovalError):
            svc.transition("r-x", "u", "system", ApprovalState.DELIVERED)  # draft -> delivered


def test_compliance_step_requires_compliance_role():
    with session_scope() as s:
        svc = _svc(s, "t-approval-role")
        svc.open("r-role", business_value=90000)
        svc.transition("r-role", "u", "system", ApprovalState.REVIEW)
        svc.transition("r-role", "u", "approver", ApprovalState.APPROVED)
        with pytest.raises(ApprovalError):
            svc.transition("r-role", "u", "approver", ApprovalState.COMPLIANCE_APPROVAL)
