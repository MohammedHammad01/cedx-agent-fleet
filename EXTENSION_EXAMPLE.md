# Extension Example — Adding a Fourth Agent (Narrator)

This is the worked answer to the live-extension question *"how would you add a
fourth agent?"* — a real, shipped, tested example you can point at and replicate.

The **Narrator agent** produces a plain-language explanation of each delivered
record's journey and appends it to the audit trail (explainability). It is
**config-gated** (`CEDX_ENABLE_NARRATOR=true`) so the default pipeline behaviour
is unchanged.

## What it took (6 small, localized changes)

| # | Change | File |
|---|--------|------|
| 1 | Add `NARRATOR` to the agent enum | `app/contracts/enums.py` |
| 2 | Add a typed output contract `NarratorOutput` | `app/contracts/agents.py` |
| 3 | Teach the (deterministic) model a `narrator.summarize` task | `app/llm/deterministic.py` |
| 4 | The agent itself: contract + one `narrate()` method | `app/agents/narrator.py` |
| 5 | Allow the Orchestrator to call it; construct it in the runner | `app/agents/orchestrator.py`, `app/pipelines/{deps,runner}.py` |
| 6 | Splice a `narrate` node onto the delivery path (guarded) | `app/pipelines/graph.py` |

No change to intake, normalization, detection, approval, delivery, the Worker,
or the Verifier. That is the point of the contracts + gateway + typed state:
a new agent is additive.

## Why it's a *real* agent, not a hook

- It has an `AgentContract` (name, version, prompt version, `allowed_downstream=[]`).
- The Orchestrator enforces topology before delegating to it.
- It calls the LLM through the **same gateway**, so it gets transcripts, replay,
  cost, and latency accounting for free — its traces show up in `audit.json` and
  in `make trace` automatically.

## Run it

```bash
CEDX_ENABLE_NARRATOR=true python -m app.cli demo
# every delivered record now has a `narrator.summarized` audit event with a
# human-readable narrative; a `narrator` agent trace carries its cost/latency.
python -m pytest tests/test_extension_narrator.py -q
```

## The same recipe for the other extension questions

- **New reason code:** add to `ReasonCode` (`app/contracts/enums.py`), emit it
  from a rule in `DetectionService` (or the Verifier). It flows to the exception
  queue with no other changes.
- **Change approval policy:** edit `_TRANSITIONS` / guards in `ApprovalService`;
  threshold + role are config.
- **Change routing policy:** edit `ModelRouter.choose`.
- **New industry:** extend `app/schema_registry.py` (synonyms / canonical fields).
