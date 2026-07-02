# ARCHITECTURE

## Agent topology

```
                    ┌─────────────────────────────────────────────┐
                    │              Orchestrator                     │
                    │  run control · delegation · retry · budget ·  │
                    │  step cap · topology enforcement              │
                    └───┬───────────────┬───────────────┬──────────┘
              can_call  │               │               │  can_call
                        ▼               ▼               ▼
                   ┌────────┐      ┌─────────┐     ┌──────────┐
                   │ Router │─────▶│ Worker  │────▶│ Verifier │  can_call: none
                   │ cheap/ │ pick │ assemble│     │ grounds  │  (independent,
                   │ strong │      │ abstain │     │ overrules│   terminal)
                   └────────┘      └─────────┘     └──────────┘
```

Typed contracts in `app/contracts/agents.py` (`AgentContract`: name, role,
version, prompt_version, models, `allowed_downstream`). `OrchestratorAgent.
enforce_topology` refuses illegal delegations at runtime. The roster + `can_call`
graph is emitted into `out/audit.json → agents` and checked by `verify_audit.py`.

## LangGraph pipeline (`app/pipelines/graph.py`)

```
 START → normalize ─(Class-A data problem)─────────────▶ exception → END
            │ clean
            ▼
          worker ─(abstain=LOW_CONFIDENCE / budget / loop)─▶ exception → END
            │ ok
            ▼
         verifier ─(fail, not retryable)──────────────────▶ exception → END
            │ pass          │ fail & retryable
            ▼                ▼
         approval          retry ─▶ worker (escalated model)
            │
            ▼  (+ narrate node if enable_narrator)
           END
```

Typed state: `RecordState` (`app/pipelines/state.py`). Conditional edges implement
the exception queue, bounded retry-with-escalation, abstain, budget/loop
guardrails, and verifier rejection. Cross-record stats (robust outlier stats,
version supersession) are computed once (`RunContext.build`) before per-record
graph runs. Superseded old versions are emitted directly (status `superseded`)
without re-processing.

## Layers

| Layer | Package | Responsibility |
|-------|---------|----------------|
| Transport | `app/main.py` | FastAPI — no business logic |
| CLI / probes | `app/cli.py`, `Makefile` | uniform probe interface |
| Orchestration | `app/pipelines/` | LangGraph graph + typed state + batch runner |
| Agents | `app/agents/` | orchestrator, worker, verifier (+ narrator ext) |
| Services | `app/services/` | intake, normalization, detection, approval, audit, export, trace |
| LLM | `app/llm/` | client abstraction, deterministic/real providers, gateway (transcripts+replay), router |
| Contracts | `app/contracts/` | typed Pydantic I/O + enums (aligned to audit.schema.json) |
| Persistence | `app/database/` | SQLAlchemy models + repositories (audit/trace append-only) |
| Shared | `app/utils/`, `app/schema_registry.py` | hashing (verify-exact), ids, parsing, canonical vocabulary |

## Data flow (5 stages)

1. **Intake** (`IntakeService`) — parse `feed.json` + `inbox/*.eml|*.pdf` into a
   `RecordInput` with a `source_version_hash`; persist idempotently by (id, version).
2. **Orchestration/Normalize** (`NormalizationService`) — map raw → canonical
   versioned schema; record renamed keys (SCHEMA_DRIFT). `DetectionService` applies
   generic rules using `RunContext`.
3. **Assembly** (`WorkerAgent`) — model router picks a tier; the Worker assembles
   `delivered_fields` or abstains (LOW_CONFIDENCE).
4. **Review** (`VerifierAgent` + `ApprovalChain`) — the Verifier grounds the draft
   against the source (catches hallucination/malformed/anomaly) and can overrule;
   the approval state machine enforces sign-off + the CASE amendment.
5. **Delivery + Audit** — branded package written to `out/`; `output_package_hash`
   over it; append-only `audit.json` with per-agent `agent_trace`, cost, replay.

## Provenance / replay

Each delivered record's `delivered_fields` hashes (`verify_audit`'s exact
`sha256:` canon, `app/utils/hashing.py::audit_sha`) to a committed
`transcripts/<hash>.json` produced by the **worker** agent. `LLMGateway` matches
replay by request key (model excluded) so replay does not depend on the router
picking the identical tier.
