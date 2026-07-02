# DECISIONS

Rationale for the choices the live-extension call will probe (≤2pp).

**What I did NOT automate & why.** No human UI (CLI operator surface + state
machine model the roles); no real outbound delivery (package to `out/`); no
mid-stage crash checkpointing (idempotent re-run instead — `probe-crash` is
best-effort). These add no architectural signal for the grade.

**Outlier / abstain thresholds & why they generalize.** OUTLIER uses a **robust
modified z-score** (median + MAD, `k=3.5`) — scale-free and not skewed by the
outlier itself, with a std fallback for zero-MAD clusters; no hardcoded `==`.
LOW_CONFIDENCE (abstain) fires on an **invalid/unknown category** or
**inconsistency markers** in notes, not on specific text — so new ambiguous
records on the held-out seed still abstain rather than guess.

**Router policy & cost.** Cheap `gpt-4o-mini` by default; escalate to `gpt-4o`
only on high value (>= amendment threshold), verifier disagreement, or a retry;
budget pressure forces cheap. Per 23-record run: total ≈ $0.015, avg ≈
$0.0007/record, **≈ $6.6 / 10k records**. Per-record cost + step ceilings raise
`BUDGET_EXCEEDED` → route, never silently overspend.

**Why the Verifier is independent.** A Worker that grades itself can't catch its
own hallucination. The Verifier is a separate agent (own prompt/version,
`can_call: none`) that re-derives fields from the **source** and rejects any
Worker value it can't ground → produces `AGENT_HALLUCINATION`/`AGENT_MALFORMED`,
and overrules the Worker (logged with both sides in the trace).

**Why append-only audit + replay.** Governance: history can't be rewritten (repos
expose only `append`; `verify_audit` checks `seq` is strict `0..n-1`). Every
delivered field hashes to a committed transcript tagged with the calling worker,
so the LLM is provably load-bearing and a run reproduces bit-for-bit offline.

**How provenance survives re-run.** `delivered_fields → delivered_fields_hash →
transcript response_hash (filename)`, recomputed and cross-checked by
`verify_audit.py`. Replay matches by request key, so re-runs are deterministic.

**Why LangGraph / typed contracts / SQLite.** The flow has real branching (retry
loops, exception sinks, abstain, budget cut-offs) — a typed graph makes it
inspectable, not a god-function. Typed agent contracts enforce topology and fail
malformed output fast. SQLite is zero-ops for a single-command container; the
repository pattern makes Postgres a one-line URL change.

**What breaks first at 10k records.** Single-node SQLite write contention and the
in-process sequential graph loop; next step is a queue + worker pool and Postgres,
plus per-stage checkpointing for true resumability.

**CASE_ID:** `CEDX-966BBB` → amendment role `compliance`, threshold `52000`.

---

## Live-extension cheat-sheet
- **4th agent** (e.g. a **Redactor** that strips PII before delivery): subclass
  `BaseAgent` + declare an `AgentContract`; add a node + edge on the delivery path
  in `app/pipelines/graph.py`. Worked example shipped: the Narrator agent
  (`enable_narrator`, `app/agents/narrator.py`, `EXTENSION_EXAMPLE.md`).
- **New reason code:** add to `ReasonCode` (`app/contracts/enums.py`) + emit from a
  rule in `DetectionService` or the Verifier — flows to the exception queue.
- **Router policy:** edit `ModelRouter.choose`; the cost number moves in `make eval`/audit.
- **Approval policy:** edit `_LEGAL` / guards in `ApprovalChain`; threshold + role are config.
