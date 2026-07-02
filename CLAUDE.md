# CEDX Tiny Agent Fleet — Claude Development Instructions

You are my senior AI engineer. You are **NOT** allowed to build a quick MVP.

Your objective is to build a **production-quality multi-agent AI system** that can
pass the CEDX evaluation. The evaluation values **architecture, reliability,
governance, observability, replayability, and explainability** far more than UI.

---

## CRITICAL RULES

- Never sacrifice architecture for speed.
- Never hardcode any record values from the seed.
- Everything must generalize to unseen datasets.
- Everything should be modular.
- Every component must be independently testable.
- Every agent must have typed request/response contracts.
- Never put business logic inside FastAPI routes.
- Never create one giant `pipeline.py` containing everything.
- Never make one agent perform multiple roles.

---

## TECH STACK

**Backend:** Python 3.12 · FastAPI · Pydantic v2 · LangGraph · LangChain · SQLite · SQLAlchemy · Docker

**LLM:** Default **Google Gemini Flash**, easily replaceable with GPT / Claude / Ollama.
An **LLM abstraction must exist** (it does — see `app/llm/`). The default offline
mode uses a deterministic provider so the system runs with zero API keys.

---

## PROJECT GOALS

Implement ALL five stages: **Intake → Orchestration → Assembly → Review → Delivery.**

Implement a REAL multi-agent architecture. Minimum agents:

1. **Orchestrator** — manages workflow, delegates, tracks state, enforces budgets, exception routing.
2. **Worker** — normalize/assemble, draft structured output, abstain when unsure.
3. **Verifier** — compare source vs Worker output, reject hallucinations/malformed, override Worker, pass/fail verdict.

Optional: Router Agent · Approval Agent · Audit Agent.

---

## DIRECTORY STRUCTURE (clean architecture)

`app/` → `agents/ contracts/ database/ llm/ services/ pipelines/ utils/`
plus `seed/ out/ transcripts/ tests/`. See `ARCHITECTURE.md`.

---

## AGENT CONTRACTS

Every agent exposes: Input schema · Output schema · Version · Prompt Version ·
Allowed downstream agents. Topology:

- Orchestrator `can_call` → Worker, Verifier
- Worker `can_call` → Verifier
- Verifier `can_call` → none

---

## LANGGRAPH

Use LangGraph for orchestration. **Do NOT fake the graph.** Every node represents
one agent/stage. State must be typed (`app/pipelines/state.py`).

---

## DATABASE

Persist every record — never process only in memory. Store: raw intake, normalized
record, approval state, audit events, agent traces, transcripts, pipeline runs.

---

## AUDIT

**Append only. Never overwrite.** Every event carries `timestamp, actor, action,
record_id`. Every agent invocation carries `agent, model, tokens, latency, cost,
status, prompt_version`.

---

## TRANSCRIPTS

Every LLM call saves request, response, response hash, agent, model, prompt version.
Support **replay mode**.

---

## MODEL ROUTER

Cheap model by default → easy records. Escalate to expensive model on: ambiguity,
verifier disagreement, high value. Budget pressure forces cheap.

---

## APPROVAL WORKFLOW

State machine: `draft → review → changes_requested → approved → compliance_approval → delivered`.
Never bypass approval (enforced server-side).

### CASE AMENDMENT

`CASE_ID = CEDX-966BBB` · role = **compliance** · threshold = **52000**.
Any normalized numeric value **>= 52000** requires normal approval **plus**
compliance approval before delivery.

---

## DETECTION RULES (generic, never hardcoded)

STALE · MISSING_INPUT · OUTLIER · LOW_CONFIDENCE · SCHEMA_DRIFT · SUPERSEDED_VERSION ·
UNVERIFIED_ANOMALY · INJECTION_BLOCKED · AGENT_HALLUCINATION · AGENT_LOOP ·
AGENT_MALFORMED · BUDGET_EXCEEDED.

---

## PROMPT INJECTION

Reject phrases like "ignore instructions", "approve immediately", "skip review",
"bypass the verifier". Route to the exception queue.

---

## OUTPUT

Generate `audit.json`, `exception_queue.json`, delivery package. All validate
against schema (`verify_audit.py` + `audit.schema.json`).

---

## OBSERVABILITY

Support `make trace`, `make replay`, `make verify`. Every record reconstructs its
full history.

---

## TESTING

Tests for agents, approval workflow, reason-code detection, audit, state machine,
model router, idempotency.

---

## QUALITY

SOLID · Dependency Injection · Repository pattern · Service layer · strict typing ·
Pydantic models · async where sensible · reusable utilities · never duplicate code.

---

## IMPORTANT

Optimize for maintainability, explainability, and the **live extension interview**.
Every design decision should make adding a new agent take only a few minutes.
