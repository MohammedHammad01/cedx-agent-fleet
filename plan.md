# CEDX Tiny Agent Fleet — Implementation Plan

- **CASE_ID:** CEDX-966BBB
- **Second Approver:** Compliance
- **Threshold:** 52000

## Goal

Build a production-quality multi-agent AI workflow capable of passing both the
automated evaluator and the live extension interview.

---

## Phase 1 — Project Setup
FastAPI · Docker · SQLite · SQLAlchemy · LangGraph · LangChain · Pydantic · Logging · Config management.
**Deliverable:** project runs with `docker compose up`. ✅

## Phase 2 — Architecture
Clean architecture modules: `agents · contracts · database · audit · router · services · pipelines · state machine · tests`. ✅

## Phase 3 — Database
Tables: RawRecord · NormalizedRecord · Approval · AuditEvent · AgentTrace · Transcript · PipelineRun. ✅

## Phase 4 — Contracts
Typed Pydantic models: RecordInput · NormalizedRecord · WorkerOutput · VerifierOutput · ApprovalDecision · AuditEvent · AgentTrace · DeliveryPackage. ✅

## Phase 5 — Agents
- **Orchestrator:** workflow · routing · retry · budget · delegation.
- **Worker:** normalize/assemble · structured output · abstain.
- **Verifier:** compare source · detect hallucinations · verify schema · approve/reject/override.
- Optional: Router / Approval / Audit agents. ✅

## Phase 6 — LangGraph
Nodes: Intake → Normalize → Worker → Verifier → Approval → Delivery → Audit.
Conditional edges: exception queue · retry · abstain · budget exceeded · verifier rejection. ✅

## Phase 7 — Intake
Read feed.json + emails + PDF; persist; store source hash. ✅

## Phase 8 — Normalization
Canonical schema · schema mapping · versioning · schema drift detection. ✅

## Phase 9 — Detection Rules
STALE · MISSING_INPUT · OUTLIER · LOW_CONFIDENCE · SCHEMA_DRIFT · SUPERSEDED_VERSION ·
UNVERIFIED_ANOMALY · INJECTION_BLOCKED · AGENT_HALLUCINATION · AGENT_LOOP ·
AGENT_MALFORMED · BUDGET_EXCEEDED. ✅

## Phase 10 — LLM Layer
Abstraction: LLMClient · Gemini · GPT · Claude · Replay · Router. ✅

## Phase 11 — Replay Mode
Save request / response / response hash / agent / model / prompt version; replay identical responses. ✅

## Phase 12 — Approval Workflow
State machine: draft → review → changes_requested → approved → compliance_approval → delivered.
Server-side enforcement; no bypass allowed. ✅

## Phase 13 — CASE Amendment
CASE_ID CEDX-966BBB; compliance approval required; threshold 52000.
Included in SCOPE.md, audit.json, delivery package, commit message, startup banner. ✅

## Phase 14 — Audit
Append only. Store events · agent traces · costs · latencies · tokens · transcripts · approval history. Replay support. ✅

## Phase 15 — Cost Router
Cheap model → easy record. Escalate on ambiguity / verifier disagreement / high value / budget.
Track average cost · P95 latency · projected cost. ✅

## Phase 16 — Output
Generate `out/` delivery package · audit.json · exception_queue.json. Validate with `verify_audit.py`. ✅

## Phase 17 — CLI
`make demo · verify · trace · replay · eval · probe-approval · probe-agent-failure · probe-budget · probe-idempotency · probe-append-only`. ✅

## Phase 18 — Testing
Unit · integration · replay · approval · verifier · state machine · idempotency · schema validation. ✅

## Phase 19 — Documentation
README · ARCHITECTURE.md · DECISIONS.md · SCOPE.md · API docs · diagrams · agent topology · state machine diagram. ✅

## Phase 20 — Interview Readiness
Be able to explain: why LangGraph · why the verifier is independent · why append-only audit ·
why replay mode · why a model router · why typed contracts · why SQLite · how to add a fourth
agent · how to add a new reason code · how to change approval/routing policy · how to support
another industry. See `DECISIONS.md` and the **Live Extension** section of `README.md`.
