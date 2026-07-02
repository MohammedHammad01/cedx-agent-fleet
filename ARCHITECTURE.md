# ARCHITECTURE

## Agent topology

```
                 ┌───────────────────────────────────────────┐
                 │              Orchestrator                    │
                 │  workflow · delegation · retry · budget ·    │
                 │  topology enforcement                        │
                 └───────┬───────────────────────┬─────────────┘
             can_call    │                       │  can_call
                         ▼                       ▼
                    ┌─────────┐   can_call   ┌──────────┐
                    │ Worker  │ ───────────▶ │ Verifier │  (can_call: none)
                    │ assemble│              │ overrule │
                    │ abstain │              │ verdict  │
                    └─────────┘              └──────────┘
```

- **Worker** may only call the **Verifier**. **Verifier** is terminal (independence).
- The Orchestrator enforces this at runtime via `AgentContract.allowed_downstream`
  (`OrchestratorAgent.enforce_topology`). Illegal delegation raises `TopologyViolation`.

## LangGraph pipeline (one node per stage/agent)

```
 START
   │
   ▼
 normalize ──(data reason codes)──▶ exception ──▶ END
   │ clean
   ▼
 worker ──(abstain / low-conf / budget / loop)──▶ exception ──▶ END
   │ ok
   ▼
 verifier ──(fail, not retryable)──▶ exception ──▶ END
   │ pass            │ fail, retryable
   ▼                 ▼
 approval          retry ──▶ worker   (escalated model)
   │
   ▼
 delivery ──▶ END
```

Typed state: `app/pipelines/state.py :: RecordState`. Conditional edges implement
the exception queue, retry-with-escalation, abstain, budget-exceeded, and verifier
rejection. Cross-record statistics (outlier/superseded) are computed once before
the per-record graph runs (`RunContext.build`).

## Layers (clean architecture)

| Layer | Package | Responsibility |
|-------|---------|----------------|
| Transport | `app/main.py` | FastAPI routes — no business logic |
| CLI | `app/cli.py` | Makefile-backed commands + control probes |
| Orchestration | `app/pipelines/` | LangGraph wiring + batch runner |
| Agents | `app/agents/` | Orchestrator / Worker / Verifier (+ base contract) |
| Services | `app/services/` | intake, normalization, detection, approval, delivery, audit, export, trace |
| LLM | `app/llm/` | client abstraction, deterministic/live providers, gateway (replay+transcripts), router |
| Contracts | `app/contracts/` | typed Pydantic I/O + enums |
| Persistence | `app/database/` | SQLAlchemy models + repository pattern |
| Shared | `app/utils/`, `app/schema_registry.py` | hashing, ids, parsing, canonical vocabulary |

## Data flow

1. **Intake** (`IntakeService`) parses JSON feed + emails + PDF into `RecordInput`
   envelopes with a content hash; persists raw rows idempotently.
2. **Normalize** (`NormalizationService`) maps raw → canonical `NormalizedRecord`
   deterministically and captures unmapped keys (drift).
3. **Detection** (`DetectionService`) applies generic rules using `RunContext`.
4. **Worker agent** assembles a branded draft via the **model router**; abstains
   on missing core fields; low confidence parks the record.
5. **Verifier agent** independently grounds the draft against the source of truth,
   catching hallucination / malformed / anomaly / injection, and can overrule.
6. **Approval** walks the server-enforced state machine (+ compliance step for
   high-value records).
7. **Delivery** renders the branded package only when state == DELIVERED.
8. **Audit** appends every event + agent trace; transcripts enable replay.

## LLM abstraction + replay

`LLMClient` is the single contract. `DeterministicLLMClient` is the offline brain
(default). `GeminiClient / OpenAIClient / ClaudeClient` are drop-in live providers.
All calls go through `LLMGateway`, which records a transcript (request, response,
both hashes, agent, model, prompt version) and, in `replay` mode, returns the
stored response for an identical request hash — bit-for-bit reproducibility.

## Persistence schema

`pipeline_runs`, `raw_records`, `normalized_records`, `approvals`, `audit_events`
(append-only), `agent_traces` (append-only), `transcripts`. The audit + trace
repositories expose only `append` — there is no update/delete path.
