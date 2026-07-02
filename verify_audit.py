"""Validate an audit bundle.

Checks (beyond JSON-schema shape):
  * append-only integrity: event ``seq`` values are strictly increasing + unique
  * the CASE amendment is present with the correct id + threshold
  * every agent trace references a known agent
  * summary counts are internally consistent

Usage:  python verify_audit.py [out/audit.json] [audit.schema.json]
Exit 0 = valid, 1 = invalid.
"""
from __future__ import annotations

import json
import sys

CASE_ID = "CEDX-966BBB"
THRESHOLD = 52000


def verify(audit_path: str, schema_path: str) -> tuple[bool, list[str]]:
    errors: list[str] = []
    try:
        with open(audit_path, encoding="utf-8") as fh:
            audit = json.load(fh)
    except FileNotFoundError:
        return False, [f"audit file not found: {audit_path}"]

    # JSON-schema validation (optional dependency — degrade gracefully).
    try:
        import jsonschema

        with open(schema_path, encoding="utf-8") as fh:
            schema = json.load(fh)
        try:
            jsonschema.validate(audit, schema)
        except jsonschema.ValidationError as exc:
            errors.append(f"schema: {exc.message}")
    except ImportError:
        errors.append("note: jsonschema not installed; skipped schema validation")

    # CASE amendment.
    if audit.get("case_id") != CASE_ID:
        errors.append(f"case_id mismatch: {audit.get('case_id')} != {CASE_ID}")
    amendment = audit.get("amendment", {})
    if amendment.get("threshold") != THRESHOLD:
        errors.append(f"amendment threshold mismatch: {amendment.get('threshold')} != {THRESHOLD}")

    # Append-only integrity: strictly increasing, unique seq.
    events = audit.get("events", [])
    seqs = [e.get("seq") for e in events]
    if seqs != sorted(seqs):
        errors.append("audit events are not ordered by seq (append-only violated)")
    if len(set(seqs)) != len(seqs):
        errors.append("duplicate seq values (append-only violated)")

    # Traces reference known agents.
    known = {"orchestrator", "worker", "verifier", "router", "narrator"}
    for t in audit.get("agent_traces", []):
        if t.get("agent") not in known:
            errors.append(f"unknown agent in trace: {t.get('agent')}")

    # Multi-agent evidence: at least worker + verifier must have run.
    agents_seen = {t.get("agent") for t in audit.get("agent_traces", [])}
    for required in ("worker", "verifier"):
        if required not in agents_seen:
            errors.append(f"no trace found for required agent '{required}'")

    # Summary consistency.
    summary = audit.get("summary", {})
    if summary:
        delivered = summary.get("delivered", 0)
        exceptions = summary.get("exceptions", 0)
        records = summary.get("records", 0)
        if delivered + exceptions > records:
            errors.append("summary: delivered + exceptions exceeds records")

    hard_errors = [e for e in errors if not e.startswith("note:")]
    return (len(hard_errors) == 0), errors


def main(argv: list[str]) -> int:
    audit_path = argv[1] if len(argv) > 1 else "out/audit.json"
    schema_path = argv[2] if len(argv) > 2 else "audit.schema.json"
    ok, errors = verify(audit_path, schema_path)
    print(json.dumps({"ok": ok, "errors": errors}, indent=2))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))
