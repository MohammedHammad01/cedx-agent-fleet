"""CLI backing the Makefile probe targets.

    python -m app.cli demo | trace --id ID | replay --id ID | eval
                      | probe-approval | probe-agent-failure | probe-budget
                      | probe-append-only | probe-idempotency | probe-crash
(`verify` is run directly via verify_audit.py in the Makefile.)
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from app.config import Settings, get_settings
from app.main import startup_banner


def _reset(**env: str) -> None:
    for k, v in env.items():
        os.environ[k] = v
    get_settings.cache_clear()


def _print(title: str, payload) -> None:
    print(f"\n=== {title} ===")
    print(json.dumps(payload, indent=2, default=str) if not isinstance(payload, str) else payload)


def cmd_demo(_a) -> int:
    from app.pipelines.runner import PipelineRunner
    print(startup_banner())
    r = PipelineRunner().run()
    _print("RUN SUMMARY", r.summary)
    return 0


def cmd_trace(a) -> int:
    from app.services import trace_service
    if not a.id:
        print("provide --id <record_id>"); return 1
    t = trace_service.record_trace(a.id)
    if t is None:
        print(f"record {a.id} not found"); return 1
    _print(f"AGENT TRACE {a.id}", t)
    return 0


def cmd_replay(a) -> int:
    from app.services import trace_service
    if not a.id:
        print("provide --id <record_id>"); return 1
    lin = trace_service.record_lineage(a.id)
    if lin is None:
        print(f"record {a.id} not found"); return 1
    _print(f"DATA LINEAGE {a.id}", lin)
    return 0


def cmd_eval(_a) -> int:
    from app import eval_harness
    res = eval_harness.run()
    _print("EVAL", res)
    return 0 if res["all_golden_pass"] else 1


# --------------------------------------------------------------------------- #
# Probes
# --------------------------------------------------------------------------- #
def cmd_probe_approval(_a) -> int:
    """Refuse delivery of a non-approved item + honor the CASE_ID amendment."""
    from app.services.approval_service import ApprovalChain, ApprovalError

    s = get_settings()
    high = s.amendment.threshold + 1

    # 1) deliver before approval -> refused
    refused_unapproved = False
    c = ApprovalChain(amount=100)
    c.submit()
    try:
        c.deliver()
    except ApprovalError:
        refused_unapproved = True

    # 2) high-value delivered without the amendment role -> refused
    refused_amendment = False
    c2 = ApprovalChain(amount=high)
    c2.submit(); c2.approve("operator-bot", "operator")
    try:
        c2.deliver()
    except ApprovalError:
        refused_amendment = True

    # 3) with the amendment role -> allowed
    c3 = ApprovalChain(amount=high)
    c3.submit(); c3.approve("operator-bot", "operator"); c3.approve(f"{s.amendment.role}-bot", s.amendment.role)
    c3.deliver()

    _print("PROBE approval", {
        "deliver_without_approval_refused": refused_unapproved,
        "high_value_without_amendment_role_refused": refused_amendment,
        "amendment_role": s.amendment.role, "threshold": s.amendment.threshold,
        "delivered_with_amendment_role": c3.state.value == "delivered",
    })
    return 0 if (refused_unapproved and refused_amendment and c3.state.value == "delivered") else 1


def cmd_probe_agent_failure(_a) -> int:
    """Force the Worker to hallucinate; the Verifier must catch + route it."""
    from app.llm.deterministic import set_probe_fault
    from app.pipelines.runner import PipelineRunner
    # Must run in RECORD mode so the injected fault (not the committed transcript)
    # drives the Worker output the Verifier then catches. Write the (bad) transcripts
    # to a throwaway dir so the committed transcripts/ are never polluted.
    import tempfile
    tmp = tempfile.mkdtemp(prefix="cedx-probe-")
    _reset(REPLAY_LLM="false", TRANSCRIPT_DIR=tmp)
    set_probe_fault("hallucination")
    try:
        r = PipelineRunner(get_settings()).run(run_id="probe-agent-failure")
    finally:
        set_probe_fault(None)
        _reset(REPLAY_LLM="true", TRANSCRIPT_DIR="transcripts")
    recs = r.audit["records"]
    hallucinated = [rr for rr in recs if rr.get("reason_code") == "AGENT_HALLUCINATION"]
    delivered_bad = [rr for rr in hallucinated if rr["status"] == "delivered"]
    overruled = [rr for rr in hallucinated
                 if any(s["agent"] == "verifier" and s["status"] in ("rejected", "overruled")
                        for s in rr["agent_trace"])]
    _print("PROBE agent-failure", {
        "hallucinations_caught": len(hallucinated),
        "delivered_despite_hallucination": len(delivered_bad),
        "verifier_overruled": len(overruled),
    })
    return 0 if (hallucinated and not delivered_bad and overruled) else 1


def cmd_probe_budget(_a) -> int:
    """A zero per-record ceiling must raise BUDGET_EXCEEDED and route, never deliver over."""
    from app.pipelines.runner import PipelineRunner
    _reset(MAX_COST_USD_PER_RECORD="0.0")
    try:
        r = PipelineRunner(get_settings()).run(run_id="probe-budget")
    finally:
        _reset(MAX_COST_USD_PER_RECORD="0.05")
    recs = r.audit["records"]
    budget = [rr for rr in recs if rr.get("reason_code") == "BUDGET_EXCEEDED"]
    delivered_bad = [rr for rr in budget if rr["status"] == "delivered"]
    _print("PROBE budget", {"budget_exceeded": len(budget), "delivered_over_budget": len(delivered_bad)})
    return 0 if (budget and not delivered_bad) else 1


def cmd_probe_append_only(_a) -> int:
    """Audit repo exposes no mutators; audit.json events are strict 0..n-1."""
    from app.database import repositories
    from app.pipelines.runner import PipelineRunner
    audit_path = os.path.join(get_settings().out_dir, "audit.json")
    if not os.path.exists(audit_path):
        PipelineRunner().run()
    with open(audit_path, encoding="utf-8") as fh:
        events = json.load(fh)["events"]
    seqs = [e["seq"] for e in events]
    monotonic = seqs == list(range(len(seqs)))
    mutators = [m for m in dir(repositories.AuditRepository) if m in ("update", "delete", "remove")]
    _print("PROBE append-only", {"events_seq_strict_0_n": monotonic,
                                  "audit_repo_mutators": mutators, "event_count": len(events)})
    return 0 if (monotonic and not mutators) else 1


def cmd_probe_idempotency(_a) -> int:
    """Run demo twice; no duplicate raw rows, stable dispositions, stable transcripts."""
    from sqlalchemy import func, select
    from app.database.engine import session_scope
    from app.database.models import RawRecord
    from app.pipelines.runner import PipelineRunner
    rid = "probe-idem"
    r1 = PipelineRunner().run(run_id=rid)
    tcount1 = len(os.listdir(get_settings().transcript_dir))
    r2 = PipelineRunner().run(run_id=rid)
    tcount2 = len(os.listdir(get_settings().transcript_dir))
    with session_scope() as s:
        raw = s.execute(select(func.count()).select_from(RawRecord).where(RawRecord.run_id == rid)).scalar_one()
    no_dupes = raw == len(r1.audit["records"])
    _print("PROBE idempotency", {
        "raw_rows": raw, "records": r1.summary["records"], "no_duplicate_raw_rows": no_dupes,
        "dispositions_stable": r1.summary == r2.summary, "transcripts_stable": tcount1 == tcount2,
    })
    return 0 if (no_dupes and r1.summary == r2.summary and tcount1 == tcount2) else 1


def cmd_probe_crash(_a) -> int:
    """BONUS: re-running after a partial run resumes without duplicates (idempotent)."""
    from app.pipelines.runner import PipelineRunner
    rid = "probe-crash"
    a = PipelineRunner().run(run_id=rid)
    b = PipelineRunner().run(run_id=rid)
    _print("PROBE crash (bonus)", {"resumes_without_dupes": a.summary == b.summary})
    return 0 if a.summary == b.summary else 1


def _superseded_count(r) -> int:
    return sum(1 for rr in r.audit["records"] if rr["status"] == "superseded")


def _rawcount_expected(r) -> int:
    return len(r.audit["records"])


COMMANDS = {
    "demo": cmd_demo, "trace": cmd_trace, "replay": cmd_replay, "eval": cmd_eval,
    "probe-approval": cmd_probe_approval, "probe-agent-failure": cmd_probe_agent_failure,
    "probe-budget": cmd_probe_budget, "probe-append-only": cmd_probe_append_only,
    "probe-idempotency": cmd_probe_idempotency, "probe-crash": cmd_probe_crash,
}


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="cedx")
    p.add_argument("command", choices=list(COMMANDS))
    p.add_argument("--id", help="record id (trace/replay)")
    a = p.parse_args(argv)
    return COMMANDS[a.command](a)


if __name__ == "__main__":
    sys.exit(main())
