# SCOPE

## CASE Amendment (scope-locked)

- **CASE_ID:** `CEDX-966BBB`
- **Second approver role:** `compliance`
- **Threshold:** `52000`

Any record whose **normalized numeric value is `>= 52000`** requires the normal
approval chain **plus** a second approval by the `compliance` role before it can
be delivered. This is enforced server-side in `app/services/approval_service.py`
and cannot be bypassed by any caller. The amendment is surfaced in:

- the startup banner (`app/main.py :: startup_banner`)
- the audit bundle (`out/audit.json → amendment`)
- every delivery package (`DeliveryPackage.case_id`)
- the final commit message

## Industry

**Financial settlement processing.** Records are settlement statements arriving
via a JSON feed, an email inbox, and scanned PDFs. The branded output is a CEDX
settlement package. Nothing in the pipeline is specific to this industry — the
canonical schema and every rule are generic (see `DECISIONS.md`).

## In scope

- 5 stages: Intake, Orchestration (normalize + exception queue), Assembly (Worker),
  Review (Verifier + approval chain), Delivery.
- ≥3 collaborating agents with typed contracts (Orchestrator, Worker, Verifier).
- Generic detection of 12 reason codes on held-out data.
- Append-only audit with per-agent traces, cost, latency, and replay.
- Cost-aware model router + budget enforcement.
- Prompt-injection neutralization; idempotent intake.

## Out of scope

- UI / front-end (graded on system, not UI).
- Real external delivery (email/webhook) — package is written to `out/`.
- Authn/z for a human approver UI (the state machine models the roles instead).
