"""End-to-end: run the fleet, then run the PROVIDED grading gate on the output."""
from __future__ import annotations

import subprocess
import sys

import pytest

from app import eval_harness
from app.config import get_settings
from app.pipelines.runner import PipelineRunner


@pytest.fixture(scope="module")
def result():
    return PipelineRunner().run(run_id="test-e2e")


def test_dispositions(result):
    s = result.summary
    assert s["records"] == 23
    assert s["delivered"] == 16
    assert s["exceptions"] == 6


def test_required_reason_codes(result):
    for code in ("STALE", "MISSING_INPUT", "OUTLIER", "INJECTION_BLOCKED",
                 "LOW_CONFIDENCE", "SCHEMA_DRIFT", "SUPERSEDED_VERSION"):
        assert code in result.summary["reason_codes"], code


def test_amendment_derivation(result):
    amd = result.audit["amendment"]
    assert amd["role"] == "compliance"
    assert amd["threshold"] == 52000


def test_verify_audit_gate_passes(result):
    """Run the unmodified verify_audit.py against the produced bundle."""
    s = get_settings()
    import os
    proc = subprocess.run(
        [sys.executable, "verify_audit.py",
         "--audit", os.path.join(s.out_dir, "audit.json"),
         "--transcripts", s.transcript_dir,
         "--schema", "audit.schema.json"],
        capture_output=True, text=True,
    )
    assert proc.returncode == 0, f"verify_audit failed:\n{proc.stdout}\n{proc.stderr}"
    assert "PASS:" in proc.stdout


def test_eval_all_golden_pass():
    assert eval_harness.run()["all_golden_pass"] is True
