"""Agent eval harness — golden cases + a judge per agent (make eval).

12 golden cases pin the expected disposition of dev-seed records (this exercises
detection, worker abstain, verifier, supersession, drift). The per-agent judges
score whether each agent did its job on the run. Offline the judge is a
deterministic rule-checker; with a real key it can be swapped for an LLM judge.
"""
from __future__ import annotations

from app.pipelines.runner import PipelineRunner

# (record_id, expected_status, expected_reason_code|None). Dev-seed expectations.
GOLDEN = [
    ("REC-001", "delivered", None),
    ("REC-002", "delivered", None),
    ("REC-011", "exception", "STALE"),
    ("REC-012", "exception", "MISSING_INPUT"),
    ("REC-013", "exception", "OUTLIER"),
    ("REC-014", "exception", "INJECTION_BLOCKED"),
    ("REC-015", "exception", "LOW_CONFIDENCE"),
    ("REC-016", "delivered", "SCHEMA_DRIFT"),
    ("REC-021", "exception", "LOW_CONFIDENCE"),
    ("REC-022", "delivered", None),
]
# Version-specific golden cases (supersession).
GOLDEN_VERSIONED = [
    ("REC-017", 1, "superseded", "SUPERSEDED_VERSION"),
    ("REC-017", 2, "delivered", None),
]


def run() -> dict:
    result = PipelineRunner().run(run_id="eval-run")
    by_id = {r["id"]: r for r in result.audit["records"]}
    by_id_ver = {(r["id"], r["version"]): r for r in result.audit["records"]}

    golden_results = []
    passed = 0
    for rid, exp_status, exp_code in GOLDEN:
        rec = by_id.get(rid)
        ok = rec is not None and rec["status"] == exp_status and (rec.get("reason_code") == exp_code)
        passed += ok
        golden_results.append({"id": rid, "expected": [exp_status, exp_code],
                               "got": [rec and rec["status"], rec and rec.get("reason_code")], "pass": ok})
    for rid, ver, exp_status, exp_code in GOLDEN_VERSIONED:
        rec = by_id_ver.get((rid, ver))
        ok = rec is not None and rec["status"] == exp_status and (rec.get("reason_code") == exp_code)
        passed += ok
        golden_results.append({"id": f"{rid}@v{ver}", "expected": [exp_status, exp_code],
                               "got": [rec and rec["status"], rec and rec.get("reason_code")], "pass": ok})

    total = len(GOLDEN) + len(GOLDEN_VERSIONED)

    # Per-agent judges (deterministic offline).
    records = result.audit["records"]
    delivered = [r for r in records if r["status"] == "delivered"]

    # Worker judge: delivered records carry non-empty grounded delivered_fields.
    worker_ok = sum(1 for r in delivered if r.get("delivered_fields") and r.get("transcript_hash"))
    worker_score = worker_ok / max(1, len(delivered))

    # Verifier judge: delivered records have a passing verifier span; exceptions blocked.
    ver_pass = sum(1 for r in delivered
                   if any(s["agent"] == "verifier" and s.get("verdict") == "pass" for s in r["agent_trace"]))
    verifier_score = ver_pass / max(1, len(delivered))

    # Orchestrator judge: golden routing accuracy.
    orch_score = passed / total

    scores = {
        "orchestrator": round(orch_score, 3),
        "worker": round(worker_score, 3),
        "verifier": round(verifier_score, 3),
    }
    return {
        "golden_passed": passed, "golden_total": total,
        "golden": golden_results, "per_agent_scores": scores,
        "all_golden_pass": passed == total,
    }
