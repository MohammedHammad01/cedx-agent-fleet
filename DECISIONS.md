# DECISIONS

Rationale for the choices the live-extension interview will probe.

### Why LangGraph?
The workflow is a graph with real conditional branching (retry loops, exception
sinks, abstain, budget cut-offs), not a linear script. LangGraph gives typed
state, explicit nodes = agents/stages, and declarative conditional edges, so the
control flow is inspectable and the retry cycle is a first-class edge rather than
hidden `while` logic. We did not fake it — see `app/pipelines/graph.py`.

### Why is the Verifier independent?
A Worker that grades its own output cannot catch its own hallucinations. The
Verifier re-derives fields from the source of truth (never from the Worker's
draft), so a fabricated or malformed value has nowhere to hide. Its contract has
`allowed_downstream = []`, making independence structural, not just conventional.

### Why append-only audit?
Governance requires that history cannot be rewritten. The audit + trace
repositories expose only `append`; `verify_audit.py` proves `seq` is strictly
increasing. Any record's full story is reconstructable (`make trace`).

### Why replay mode?
Reproducibility and cost control. Every LLM call is hashed by its inputs and its
response stored; replay returns the recorded response for an identical request, so
a run can be re-executed deterministically with zero model spend and identical
outputs — essential for debugging and for grading on held-out data.

### Why a model router?
Most records are easy; paying for the expensive model on all of them wastes
budget and P95 latency. The router defaults to the cheap model and escalates only
on ambiguity, verifier disagreement, high value, or retry — and budget pressure
forces cheap. Purely signal-driven, no hardcoding.

### Why typed contracts?
Each agent has Pydantic input/output schemas + version + prompt version + allowed
downstream. This makes the fleet composable and testable, enforces topology, and
means a malformed agent output fails fast at the boundary (→ AGENT_MALFORMED).

### Why SQLite + SQLAlchemy?
Zero-ops, file-backed, perfect for a self-contained container that must run with
`docker compose up`. The repository pattern hides the engine, so swapping to
Postgres is a one-line URL change; no service code touches SQLAlchemy directly.

### Why a deterministic default LLM?
The system must run end-to-end offline with no API keys, and replay must be
reproducible. The deterministic provider is a real extraction/verification brain
behind the identical `LLMClient` contract; switching to Gemini/GPT/Claude is a
config change (`CEDX_LLM_MODE=live`).

---

## Live-extension cheat-sheet

**Add a fourth agent** (e.g. a Router or Audit agent):
1. Subclass `BaseAgent`, declare an `AgentContract` (name, versions, `allowed_downstream`).
2. Implement one method that calls the LLM via the gateway and returns a typed output + trace.
3. Add a node + edges in `app/pipelines/graph.py`. Done in minutes.

**Add a new reason code:** add it to `ReasonCode` (`app/contracts/enums.py`) and
emit it from the relevant rule in `DetectionService` or the Verifier. It flows to
the exception queue automatically.

**Change approval policy:** edit the `_TRANSITIONS` table and the guard clauses in
`ApprovalService`. The threshold/second-approver role are config
(`CEDX_COMPLIANCE_THRESHOLD`, `CEDX_SECOND_APPROVER_ROLE`).

**Change routing policy:** edit `ModelRouter.choose` / `RoutingSignals`. No agent
code changes.

**Support another industry:** the canonical schema + synonyms live in
`app/schema_registry.py`. Add source synonyms / canonical fields there; the agents,
rules, and pipeline are industry-agnostic.
