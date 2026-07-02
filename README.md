# CEDX Tiny Agent Fleet

A production-quality **multi-agent AI pipeline** for settlement-document processing.
Three collaborating agents (Orchestrator, Worker, Verifier) with typed contracts,
a real LangGraph state machine, an append-only audit with replay, a cost-aware
model router, and a server-enforced approval chain with the CEDX CASE amendment.

- **CASE_ID:** `CEDX-966BBB` · second approver: **compliance** · threshold: **52000**

> Runs fully offline by default (deterministic LLM provider) — no API keys needed.

## Quick start

```bash
docker compose up --build          # runs the pipeline once, then serves the API
# artifacts land in ./out (audit.json, exception_queue.json, delivery/)
```

Or locally:

```bash
python -m venv .venv && . .venv/bin/activate   # (Windows: .venv\Scripts\activate)
pip install -r requirements.txt
make eval                          # run pipeline + validate the audit bundle
```

## Commands (Makefile)

| Command | What it does |
|---------|--------------|
| `make demo` | Run the full 5-stage pipeline once |
| `make verify` | Validate `out/audit.json` against `audit.schema.json` |
| `make eval` | `demo` + `verify` (grader entrypoint) |
| `make trace RUN=<id>` / `RECORD=<id>` | Reconstruct full history |
| `make replay` | Run, then re-run in replay mode; prove identical output |
| `make test` | Run the test suite |
| `make probe-approval` | Prove high-value delivery cannot skip compliance |
| `make probe-agent-failure` | Force a Worker hallucination; prove the Verifier catches it |
| `make probe-budget` | Shrink the budget; prove BUDGET_EXCEEDED trips |
| `make probe-idempotency` | Run twice; prove no duplication |
| `make probe-append-only` | Prove the audit is append-only |
| `make probe-all` | Run every probe |

## API

- `GET  /health`
- `POST /runs` → run the pipeline, return summary + output paths
- `GET  /runs/{run_id}/trace` → run history (events + agent traces)
- `GET  /records/{record_id}/trace` → per-record history
- `GET  /transcripts/{transcript_id}` → the saved LLM request/response

## Using a real LLM

Set `CEDX_LLM_MODE=live` and a provider key (`CEDX_GEMINI_API_KEY`,
`CEDX_OPENAI_API_KEY`, or `CEDX_ANTHROPIC_API_KEY`). Everything else is unchanged —
that is the point of the `LLMClient` abstraction. See `.env.example`.

## Layout

```
app/
  agents/       orchestrator, worker, verifier (+ base contract)
  contracts/    typed Pydantic I/O + enums
  database/     SQLAlchemy models + repositories (audit/trace are append-only)
  llm/          client abstraction, deterministic/live providers, gateway, router
  pipelines/    LangGraph graph + typed state + batch runner
  services/     intake, normalization, detection, approval, delivery, audit, export, trace
  utils/        hashing, ids, parsing/security helpers
  schema_registry.py   canonical vocabulary (single source of truth)
seed/           feed.json + emails/ + pdf/  (the seed pack)
out/            generated artifacts
tests/          unit + integration + replay + idempotency
```

See `ARCHITECTURE.md` (topology + graph), `DECISIONS.md` (rationale + live-extension
cheat-sheet), and `SCOPE.md` (CASE amendment + industry).

## Live extension (interview)

Adding a fourth agent, a new reason code, or a policy change each touches one or
two files — see the cheat-sheet in `DECISIONS.md`.

## Extension method shipped

`GET /records/{record_id}/trace` + `trace_service.record_history` is a worked
example of the "reconstruct a record's full history" extension — see the bottom of
this README's companion `DECISIONS.md` for how the next one would be added.
