# Extension Example — Adding a Fourth Agent

Worked answer to the live-extension question *"add a 4th agent (e.g. a Redactor
that strips PII) and wire it into the contract + trace."* A **Narrator agent** is
shipped as the template — config-gated (`ENABLE_NARRATOR=true`) so default
behavior is unchanged. Adding a Redactor follows the identical recipe.

## What it took (localized changes)

| # | Change | File |
|---|--------|------|
| 1 | Add `NARRATOR` to the agent enum | `app/contracts/enums.py` |
| 2 | Typed output contract `NarratorOutput` | `app/contracts/agents.py` |
| 3 | Teach the model a `narrator.summarize` task | `app/llm/deterministic.py` |
| 4 | The agent: `AgentContract` + one `narrate()` method | `app/agents/narrator.py` |
| 5 | Construct it in the runner; add to the roster | `app/pipelines/runner.py` |
| 6 | Splice a `narrate` node onto the delivery path (guarded) | `app/pipelines/graph.py` |

No change to intake, normalize, detection, approval, Worker, or Verifier.

## Why it's a real agent
Own `AgentContract` (name, role, prompt_version, `can_call`); the Orchestrator
enforces topology before delegating; it calls the LLM through the **same
gateway**, so it gets a transcript, replay, cost, and latency for free — its span
appears in `agent_trace` and `make trace` automatically.

## Run it
```bash
ENABLE_NARRATOR=true REPLAY_LLM=false make demo   # record its transcripts
ENABLE_NARRATOR=true make demo                    # replay; delivered records get a narrator span
```

## A Redactor (the actual live prompt), same recipe
1. `REDACTOR` enum + `RedactorOutput{redacted_fields}`.
2. `redactor.redact` task: strip PII (emails/owner) from `delivered_fields`.
3. `RedactorAgent.redact()` via the gateway.
4. Node on the delivery path **before** `approval` (so redacted output is what
   gets approved + hashed). Add `redactor` to the roster with `can_call: []`.
5. `verify_audit.py` still passes — delivered_fields now hash to the redactor's
   (or worker's) transcript per how you wire the load-bearing call.

## Other extension prompts
- **New reason code:** `ReasonCode` + a rule in `DetectionService`/Verifier.
- **Router policy:** edit `ModelRouter.choose`; watch the cost move in `make eval`.
- **Two-pass verifier for high value:** in `after_verifier`, require two passing
  Verifier spans when `amount >= amendment.threshold` before routing to approval.
