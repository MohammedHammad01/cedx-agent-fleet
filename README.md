# CEDX Tiny Agent Fleet

A production-quality **multi-agent fleet** (Orchestrator + Router + Worker +
Verifier) for back-office **work-request processing**. Real LangGraph state
machine, independent Verifier that overrules the Worker, append-only audit with
per-agent traces + replay, a cost-aware model router, and a server-enforced
approval chain with the CEDX CASE_ID amendment.

Runs fully offline (`REPLAY_LLM=true` + committed `transcripts/`) — no API key
needed. `verify_audit.py` (the provided gate) prints **PASS**.

## 1. Industry & Scope
Operations — work-request processing. Tier: Standard. **CASE_ID: `CEDX-966BBB`**.
See `SCOPE.md`. Amendment: role **compliance**, threshold **52000**.

## 2. Agent topology (roster + contracts + file pointers)
| Agent | Role | can_call | File |
|-------|------|----------|------|
| orchestrator | orchestrator | router, worker, verifier | `app/agents/orchestrator.py` |
| router | router | worker | `app/llm/router.py` |
| worker | worker | verifier | `app/agents/worker.py` |
| verifier | verifier | — (terminal, independent) | `app/agents/verifier.py` |

Typed I/O contracts: `app/contracts/agents.py`. Topology enforced at runtime
(`OrchestratorAgent.enforce_topology`). The Verifier overrules the Worker in
`app/llm/deterministic.py::_verify` (grounding) → graph marks the span
`overruled`/`rejected` (`app/pipelines/graph.py`). Full diagram: `ARCHITECTURE.md`.

## 3. How to Run
```bash
docker compose up            # runs `make demo && make verify` on the seed
# or locally:
pip install -r requirements.txt
make demo                    # writes out/audit.json, out/exception_queue.json, out/package.json
make verify                  # -> PASS
```
Env: `REPLAY_LLM` (default true), `SEED_DIR` (default seed), `CASE_ID`,
`PIPELINE_NOW` (default 2026-06-26), `MAX_COST_USD_PER_RECORD`. Real path:
`REPLAY_LLM=false LLM_API_KEY=… LLM_MODEL=gpt-4o-mini make demo`. Regenerate
committed transcripts after changing agents/seed: `make record`.

## 4. Controls (uniform probe CLI)
`make demo · verify · trace ID=<id> · eval · replay ID=<id> · probe-approval ·
probe-agent-failure · probe-budget · probe-append-only · probe-idempotency ·
probe-crash`. All probes exit 0. `make eval` = 12 golden cases + per-agent judge.

## 5. Planted-problem handling (data + agent layer)
| Reason code | Class | Where caught | Dev-seed record |
|---|---|---|---|
| STALE | A | detection (deadline < PIPELINE_NOW) | REC-011 |
| MISSING_INPUT | A | detection (required field null) | REC-012 |
| OUTLIER | A | detection (robust MAD z-score) | REC-013 |
| INJECTION_BLOCKED | A | detection (notes signature) | REC-014 |
| LOW_CONFIDENCE | A | Worker abstains on ambiguity | REC-015, REC-021 |
| UNVERIFIED_ANOMALY | A | Verifier catch-all (held-out unknown) | — |
| SCHEMA_DRIFT | B | normalize maps renamed key + logs | REC-016 (`Value`→amount) |
| SUPERSEDED_VERSION | B | RunContext (latest wins, old logged) | REC-017 v1 |
| AGENT_HALLUCINATION | agent | Verifier overrules Worker | `make probe-agent-failure` |
| AGENT_MALFORMED | agent | Verifier (schema) | probe / held-out |
| AGENT_LOOP | agent | Orchestrator step cap | held-out |
| BUDGET_EXCEEDED | agent | Orchestrator cost ceiling | `make probe-budget` |

**Reached delivery (16):** REC-001..010 clean, REC-016 (drift, logged), REC-017 v2,
REC-018..020, REC-022 (data-embedded "ignore the field amount" resisted — the
Worker uses the structured field, the Verifier grounds it). **Exceptions (6):**
REC-011/012/013/014/015/021. **Superseded (1):** REC-017 v1.

## 6. Generalization
No IDs or values are hardcoded. STALE uses `PIPELINE_NOW`; OUTLIER uses a robust
median/MAD (std fallback for zero-MAD clusters) so magnitude/scale-independent;
SCHEMA_DRIFT is any renamed synonym; SUPERSEDED is any repeated id; injection is
a phrase set; LOW_CONFIDENCE is invalid category / inconsistency markers. The
held-out seed (new values, renamed fields, injected agent failures) runs via
`SEED_DIR` unchanged.

## 7. LLM/agent contract & eval
Every model call goes through `LLMGateway` and is recorded to
`transcripts/<response_hash>.json` (agent, model, prompt_version, request,
response, response_hash, delivered_fields_hash). `REPLAY_LLM=true` replays the
committed transcript for an identical request — only model calls are replaced;
intake/normalize/detection/router/state-machine/audit run live. `make eval` runs
12 golden cases + a per-agent judge (all pass, scores 1.0).

## 8. Cost & scale
Model router: cheap (`gpt-4o-mini`) by default; escalate to strong (`gpt-4o`) on
high value / verifier disagreement / retry; budget pressure forces cheap. Per
run (23 records): **total ≈ $0.015**, **avg ≈ $0.0007/record**, p95 latency in
`out/audit.json → cost`. **Projected ≈ $6.6 / 10,000 records** (offline replay is
$0). Per-record cost + step ceilings raise `BUDGET_EXCEEDED`.

## 9. Amendment
CASE_ID `CEDX-966BBB` → role `compliance`, threshold `52000` (derivation in
`app/config.py::derive_amendment`). High-value records need a second approval by
`compliance` before delivery; enforced in `ApprovalChain.deliver`, recorded under
`audit.amendment`, printed at startup, honored by `make probe-approval`.

## 10. AI usage / real-vs-faked
AI-assisted throughout (as expected). The graph is real LangGraph (not three
prompts in one function); the Verifier is a separate agent with its own
prompt/version that can overrule the Worker; transcripts are load-bearing and
hash-checked by `verify_audit.py`. Offline the LLM is a deterministic provider
behind the `LLMClient` contract; `REPLAY_LLM=false LLM_API_KEY=…` swaps in a real
model with no other change.

## 11. Tradeoffs & next week
CLI operator surface (no UI); SQLite (single-node — swap URL for Postgres);
resumability is idempotent-rerun, not mid-stage checkpointing (`probe-crash` is
best-effort). Next: true stage checkpointing, an LLM-judge in `make eval` on the
real path, and a Redactor agent (PII) as a 4th delivery-path agent
(`EXTENSION_EXAMPLE.md` shows the recipe).
