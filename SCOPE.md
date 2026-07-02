# SCOPE

- **Candidate name:** _(fill in)_
- **CASE_ID (assigned live):** `CEDX-966BBB`
- **Industry chosen (cedxsystems.com/workflows):** Operations — back-office **work-request processing**
- **Tier:** Standard
- **Stack / language:** Python 3.11 · FastAPI · Pydantic v2 · LangGraph · SQLAlchemy/SQLite · Docker

## Amendment (computed from CASE_ID)

```
H = sha256("CEDX-966BBB") = ac00e2b1...
role R      = ["risk_officer","legal_counsel","compliance","finance_controller"][ int(H[0],16) % 4 ]
threshold T = 10000 + (int(H[1:3],16) % 50) * 1000
```

- **My role R:** `compliance`
- **My threshold T:** `52000`

Any record whose normalized numeric field (`amount`) is **>= 52000** requires a
recorded approval by the **compliance** role, in addition to normal approval,
before delivery. Enforced server-side in `app/services/approval_service.py`
(`ApprovalChain.deliver`), printed at startup, and recorded under `amendment` in
`out/audit.json`. `make probe-approval` proves it cannot be bypassed.

## The 5 governed stages (built)

- [x] Sources/Intake — parse `feed.json` + `inbox/` (`.eml` + `.pdf`); persist each record with a content hash.
- [x] Orchestration — declarative normalize onto a versioned canonical schema + exception queue (all reason codes, correct class).
- [x] Assembly — Worker agent drafts branded structured output via a model router; abstains on ambiguity.
- [x] Review — independent Verifier agent (can overrule Worker) + approval state machine + the CASE_ID amendment.
- [x] Delivery — branded package + append-only audit with per-agent traces, cost, and replay.

## What I deliberately did NOT build (and why)

- **No human UI** — the operator surface is a CLI/state-machine; the task grades controls, not UI.
- **No real outbound delivery** — the branded package is written to `out/`; wiring a real channel adds no architectural signal.
- **No multi-tenant / auth** — out of scope for a single-run fleet; the approval roles model the separation instead.
