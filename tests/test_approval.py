"""Approval state machine + CASE_ID amendment enforcement."""
from __future__ import annotations
import pytest
from app.config import get_settings
from app.services.approval_service import ApprovalChain, ApprovalError
#all the exports are above and code below

def test_deliver_requires_approval():
    c = ApprovalChain(amount=100)
    c.submit() #with is similar as using
    with pytest.raises(ApprovalError):
        c.deliver()


def test_low_value_delivers():
    c = ApprovalChain(amount=100)
    c.drive_to_delivery()
    assert c.state.value == "delivered"


def test_high_value_requires_amendment_role():
    thr = get_settings().amendment.threshold
    c = ApprovalChain(amount=thr + 1)
    c.submit()
    c.approve("operator-bot", "operator")
    with pytest.raises(ApprovalError):
        c.deliver()  # missing the amendment role approval


def test_high_value_delivers_with_amendment_role():
    s = get_settings()
    c = ApprovalChain(amount=s.amendment.threshold + 1)
    trail = c.drive_to_delivery()
    assert c.state.value == "delivered"
    assert any(t.get("role") == s.amendment.role for t in trail)


def test_illegal_transition():
    c = ApprovalChain(amount=100)
    with pytest.raises(ApprovalError):
        c.approve("x", "operator")  # cannot approve straight from draft (must submit first)
