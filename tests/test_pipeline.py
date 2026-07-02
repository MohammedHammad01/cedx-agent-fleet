"""End-to-end pipeline integration over the seed pack."""
from __future__ import annotations

import json

import pytest

from app.pipelines.runner import PipelineRunner


@pytest.fixture(scope="module")
def result():
    return PipelineRunner().run(run_id="test-integration")


def test_all_records_accounted_for(result):
    s = result.summary
    assert s["records"] == 16
    assert s["delivered"] + s["exceptions"] == s["records"]


def test_expected_dispositions(result):
    assert result.summary["delivered"] == 7
    assert result.summary["exceptions"] == 9


def test_exception_reason_codes_present(result):
    with open(result.out_paths["exceptions"], encoding="utf-8") as fh:
        codes = {c for e in json.load(fh)["exceptions"] for c in e["reason_codes"]}
    for expected in {"STALE", "MISSING_INPUT", "OUTLIER", "SCHEMA_DRIFT",
                     "INJECTION_BLOCKED", "LOW_CONFIDENCE", "SUPERSEDED_VERSION"}:
        assert expected in codes, f"missing reason code {expected}: got {codes}"


def test_high_value_records_delivered_via_compliance(result):
    # F-1003 (60000) and E-2003 (74000) must be delivered.
    import os
    delivery_dir = result.out_paths["delivery_dir"]
    delivered = set(os.listdir(delivery_dir))
    assert "F-1003.json" in delivered
    assert "E-2003.json" in delivered


def test_audit_and_traces_written(result):
    with open(result.out_paths["audit"], encoding="utf-8") as fh:
        audit = json.load(fh)
    assert audit["case_id"] == "CEDX-966BBB"
    agents = {t["agent"] for t in audit["agent_traces"]}
    assert {"worker", "verifier"} <= agents
    assert len(audit["events"]) > 0
