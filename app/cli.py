"""Command-line entrypoint backing the Makefile targets.

    python -m app.cli demo | verify | trace | replay | eval
                      | probe-approval | probe-agent-failure | probe-budget
                      | probe-idempotency | probe-append-only
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from app.config import Settings, get_settings
from app.logging_config import get_logger
from app.main import startup_banner

log = get_logger(__name__)


def _reset_settings(**env: str):
    for k, v in env.items():
        os.environ[k] = v
    get_settings.cache_clear()


def _print(title: str, payload) -> None:
    print(f"\n=== {title} ===")
    print(json.dumps(payload, indent=2, default=str) if not isinstance(payload, str) else payload)


# --------------------------------------------------------------------------- #
# Core commands
# --------------------------------------------------------------------------- #
def cmd_demo(_args) -> int:
    from app.pipelines.runner import PipelineRunner

    print(startup_banner())
    result = PipelineRunner().run()
    _print("RUN SUMMARY", result.summary)
    _print("OUTPUT PATHS", result.out_paths)
    return 0


def cmd_verify(_args) -> int:
    import verify_audit

    out = get_settings().out_path
    ok, errors = verify_audit.verify(
        os.path.join(out, "audit.json"), os.path.join(os.getcwd(), "audit.schema.json")
    )
    _print("VERIFY", {"ok": ok, "errors": errors})
    return 0 if ok else 1


def cmd_trace(args) -> int:
    from app.services import trace_service

    if args.record:
        _print(f"RECORD TRACE {args.record}", trace_service.record_history(args.record))
    elif args.run:
        _print(f"RUN TRACE {args.run}", trace_service.run_history(args.run))
    else:
        print("provide --run <id> or --record <id>")
        return 1
    return 0


def cmd_replay(_args) -> int:
    """Run once (records transcripts), then re-run in replay mode; prove identity."""
    from app.pipelines.runner import PipelineRunner

    live = PipelineRunner(get_settings()).run()
    replay_settings = Settings(**{**get_settings().model_dump(), "llm_mode": "replay"})
    replay = PipelineRunner(replay_settings).run()

    identical = live.summary["dispositions"] == replay.summary["dispositions"]
    _print("REPLAY", {
        "original_run": live.run_id,
        "replay_run": replay.run_id,
        "dispositions_match": identical,
        "original": live.summary["dispositions"],
        "replay": replay.summary["dispositions"],
    })
    return 0 if identical else 1


def cmd_eval(_args) -> int:
    rc = cmd_demo(_args)
    return rc or cmd_verify(_args)


# --------------------------------------------------------------------------- #
# Probes (control demonstrations)
# --------------------------------------------------------------------------- #
def cmd_probe_approval(_args) -> int:
    """Prove the approval chain cannot be bypassed server-side."""
    from app.contracts.enums import ApprovalState
    from app.database.engine import init_db, session_scope
    from app.database.repositories import ApprovalRepository
    from app.services.approval_service import ApprovalError, ApprovalService

    init_db()
    with session_scope() as s:
        svc = ApprovalService(ApprovalRepository(s), run_id="probe")
        svc.open("probe-hi", business_value=90000)  # above threshold
        svc.transition("probe-hi", "u", "system", ApprovalState.REVIEW)
        svc.transition("probe-hi", "u", "approver", ApprovalState.APPROVED)
        blocked = False
        try:
            svc.transition("probe-hi", "u", "approver", ApprovalState.DELIVERED)  # skip compliance
        except ApprovalError as exc:
            blocked = True
            msg = str(exc)
        role_blocked = False
        try:
            svc.transition("probe-hi", "u", "approver", ApprovalState.COMPLIANCE_APPROVAL)  # wrong role
        except ApprovalError:
            role_blocked = True
    _print("PROBE approval", {
        "high_value_delivery_without_compliance_blocked": blocked,
        "compliance_step_requires_compliance_role": role_blocked,
        "message": msg if blocked else None,
    })
    return 0 if (blocked and role_blocked) else 1


def cmd_probe_agent_failure(_args) -> int:
    """Force the Worker to hallucinate; prove the Verifier overrules it."""
    from app.llm.deterministic import set_probe_fault
    from app.pipelines.runner import PipelineRunner
    from app.services import trace_service

    set_probe_fault("hallucination")
    try:
        result = PipelineRunner().run()
    finally:
        set_probe_fault(None)

    with open(result.out_paths["exceptions"], encoding="utf-8") as fh:
        exceptions = json.load(fh)["exceptions"]
    caught = [e for e in exceptions if "AGENT_HALLUCINATION" in e["reason_codes"]]
    _print("PROBE agent-failure", {
        "records_with_hallucination_caught": len(caught),
        "sample": caught[:2],
        "delivered": result.summary["delivered"],
    })
    return 0 if caught else 1


def cmd_probe_budget(_args) -> int:
    """Shrink the budget; prove BUDGET_EXCEEDED trips and blocks records."""
    from app.pipelines.runner import PipelineRunner

    _reset_settings(CEDX_RUN_BUDGET_USD="0.0000001")
    try:
        result = PipelineRunner(get_settings()).run()
    finally:
        _reset_settings(CEDX_RUN_BUDGET_USD="1.00")

    with open(result.out_paths["exceptions"], encoding="utf-8") as fh:
        exceptions = json.load(fh)["exceptions"]
    budget_hits = [e for e in exceptions if "BUDGET_EXCEEDED" in e["reason_codes"]]
    _print("PROBE budget", {
        "budget_exceeded_records": len(budget_hits),
        "sample": budget_hits[:2],
    })
    return 0 if budget_hits else 1


def cmd_probe_idempotency(_args) -> int:
    """Run twice; prove raw intake does not duplicate and dispositions are stable."""
    from sqlalchemy import func, select

    from app.database.engine import session_scope
    from app.database.models import RawRecord
    from app.pipelines.runner import PipelineRunner

    fixed_run = "idempotency-probe"
    r1 = PipelineRunner().run(run_id=fixed_run)
    r2 = PipelineRunner().run(run_id=fixed_run)  # same run_id -> upsert, no dupes
    with session_scope() as s:
        raw_count = s.execute(
            select(func.count()).select_from(RawRecord).where(RawRecord.run_id == fixed_run)
        ).scalar_one()
    _print("PROBE idempotency", {
        "raw_rows_after_two_runs": raw_count,
        "records_per_run": r1.summary["records"],
        "no_duplicates": raw_count == r1.summary["records"],
        "dispositions_stable": r1.summary["dispositions"] == r2.summary["dispositions"],
    })
    return 0 if raw_count == r1.summary["records"] else 1


def cmd_probe_append_only(_args) -> int:
    """Prove the audit is append-only: strictly increasing seq, no repo mutators."""
    from app.database import repositories

    result_ok = True
    audit_path = os.path.join(get_settings().out_path, "audit.json")
    if not os.path.exists(audit_path):
        from app.pipelines.runner import PipelineRunner

        PipelineRunner().run()
    with open(audit_path, encoding="utf-8") as fh:
        events = json.load(fh)["events"]
    seqs = [e["seq"] for e in events]
    monotonic = all(b > a for a, b in zip(seqs, seqs[1:]))
    mutators = [m for m in dir(repositories.AuditRepository) if m in ("update", "delete", "remove")]
    _print("PROBE append-only", {
        "seq_strictly_increasing": monotonic,
        "audit_repo_has_no_mutators": mutators == [],
        "event_count": len(events),
    })
    return 0 if (monotonic and not mutators) else 1


COMMANDS = {
    "demo": cmd_demo,
    "verify": cmd_verify,
    "trace": cmd_trace,
    "replay": cmd_replay,
    "eval": cmd_eval,
    "probe-approval": cmd_probe_approval,
    "probe-agent-failure": cmd_probe_agent_failure,
    "probe-budget": cmd_probe_budget,
    "probe-idempotency": cmd_probe_idempotency,
    "probe-append-only": cmd_probe_append_only,
}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="cedx", description="CEDX Tiny Agent Fleet CLI")
    parser.add_argument("command", choices=list(COMMANDS))
    parser.add_argument("--run", help="run id (trace)")
    parser.add_argument("--record", help="record id (trace)")
    args = parser.parse_args(argv)
    return COMMANDS[args.command](args)


if __name__ == "__main__":
    sys.exit(main())
