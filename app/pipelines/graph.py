"""The LangGraph pipeline — one node per stage/agent, real conditional edges.

  START -> normalize -> worker -> verifier -> approval -> END
                 |          |          |  \\__ retry __/
                 v          v          v
              exception  exception  exception  -> END

Conditional edges implement: exception queue, worker retry (escalated model),
abstain (LOW_CONFIDENCE), budget/loop guardrails, and verifier rejection.
"""
from __future__ import annotations

from app.agents.orchestrator import OrchestratorAgent
from app.contracts.agents import AgentSpan
from app.contracts.enums import (
    CLASS_A_CODES,
    DATA_CODE_PRIORITY,
    AgentName,
    ReasonClass,
    ReasonCode,
    SpanStatus,
    Verdict,
    reason_class_of,
)
from app.llm.router import RoutingSignals
from app.pipelines.deps import PipelineDeps
from app.pipelines.state import RecordState
from app.services.approval_service import ApprovalChain


def _span(agent: AgentName, status: SpanStatus, **kw) -> dict:
    return AgentSpan(agent=agent, status=status, **kw).to_json()


def _pick_primary(codes: list[ReasonCode]) -> ReasonCode:
    for c in DATA_CODE_PRIORITY:
        if c in codes:
            return c
    return codes[0]


def build_graph(deps: PipelineDeps):
    from langgraph.graph import END, START, StateGraph

    orch: OrchestratorAgent = deps.orchestrator

    # ------------------------------------------------------------------ #
    def normalize(state: RecordState) -> dict:
        rec = state["record"]
        n = deps.normalized_by_id[(rec.id, rec.version)]
        findings = deps.detection.analyze(rec, n, deps.run_ctx)
        codes = [f.code for f in findings]
        notes = [f"{f.code.value}: {f.detail}" for f in findings]
        drift = ReasonCode.SCHEMA_DRIFT in codes
        class_a = [c for c in codes if c in CLASS_A_CODES]
        deps.audit.event("orchestrator", "normalize.completed", rec.id,
                         reason_codes=[c.value for c in codes])

        base = {"normalized": n, "notes": notes, "attempt": 0, "steps": 0, "spent_usd": 0.0,
                "reason_codes": [c.value for c in codes], "drift": drift}
        if class_a:
            primary = _pick_primary(class_a)
            chain = ApprovalChain(n.amount)
            chain.block(primary.value)
            deps.audit.event("orchestrator", "exception.queued", rec.id, reason_code=primary.value)
            base.update({
                "spans": [_span(AgentName.ORCHESTRATOR, SpanStatus.ROUTED)],
                "status": "exception", "reason_code": primary.value,
                "reason_class": reason_class_of(primary).value, "approval_trail": chain.trail,
            })
        else:
            base["spans"] = [_span(AgentName.ORCHESTRATOR, SpanStatus.OK)]
        return base

    def worker(state: RecordState) -> dict:
        rec, n = state["record"], state["normalized"]
        spans = list(state["spans"])
        reason_codes = list(state.get("reason_codes", []))
        attempt, steps, spent = state.get("attempt", 0), state.get("steps", 0) + 1, state.get("spent_usd", 0.0)

        if orch.is_loop(steps):
            spans.append(_span(AgentName.WORKER, SpanStatus.KILLED, retries=attempt))
            chain = ApprovalChain(n.amount); chain.block("AGENT_LOOP")
            deps.audit.event("orchestrator", "agent.loop_killed", rec.id, steps=steps)
            return {"spans": spans, "steps": steps, "status": "exception", "reason_code": "AGENT_LOOP",
                    "reason_class": "A", "approval_trail": chain.trail,
                    "reason_codes": reason_codes + ["AGENT_LOOP"]}
        if orch.over_budget(spent):
            spans.append(_span(AgentName.WORKER, SpanStatus.ROUTED, retries=attempt))
            chain = ApprovalChain(n.amount); chain.block("BUDGET_EXCEEDED")
            deps.audit.event("orchestrator", "budget.exceeded", rec.id, spent=spent)
            return {"spans": spans, "steps": steps, "status": "exception", "reason_code": "BUDGET_EXCEEDED",
                    "reason_class": "A", "approval_trail": chain.trail,
                    "reason_codes": reason_codes + ["BUDGET_EXCEEDED"]}

        dec = deps.router.choose(RoutingSignals(
            amount=n.amount,
            worker_confidence=(state["worker"].confidence if state.get("worker") else None),
            verifier_disagreed=attempt > 0, attempt=attempt,
            budget_remaining=orch.budget_remaining_fraction(spent),
        ))
        orch.enforce_topology(orch, AgentName.WORKER)
        out, call = deps.worker.run(deps.run_id, n, dec.model)
        spent += call.cost_usd
        deps.audit.event("worker", "worker.assembled", rec.id, model=call.response.model,
                         tier=dec.tier, route_reason=dec.reason, abstained=out.abstained,
                         confidence=out.confidence)

        span_status = SpanStatus.ABSTAINED if out.abstained else SpanStatus.OK
        spans.append(_span(AgentName.WORKER, span_status, model=call.response.model,
                           tokens_in=call.response.tokens_in, tokens_out=call.response.tokens_out,
                           cost_usd=call.cost_usd, latency_ms=call.latency_ms,
                           transcript_hash=call.transcript_hash, retries=attempt))

        upd = {"worker": out, "spans": spans, "spent_usd": spent, "steps": steps, "attempt": attempt}
        if out.abstained:
            chain = ApprovalChain(n.amount); chain.block("LOW_CONFIDENCE")
            deps.audit.event("orchestrator", "exception.queued", rec.id, reason_code="LOW_CONFIDENCE")
            upd.update({"status": "exception", "reason_code": "LOW_CONFIDENCE", "reason_class": "A",
                        "approval_trail": chain.trail, "reason_codes": reason_codes + ["LOW_CONFIDENCE"]})
        else:
            upd.update({"delivered_fields": out.delivered_fields,
                        "transcript_hash": call.transcript_hash,
                        "delivered_fields_hash": call.delivered_fields_hash})
        return upd

    def verifier(state: RecordState) -> dict:
        rec, n, w = state["record"], state["normalized"], state["worker"]
        spans = list(state["spans"])
        reason_codes = list(state.get("reason_codes", []))
        spent = state.get("spent_usd", 0.0)

        orch.enforce_topology(orch, AgentName.VERIFIER)
        vout, call = deps.verifier.verify(deps.run_id, rec, n, w, deps.settings.strong_model)
        spent += call.cost_usd
        if vout.verdict == Verdict.PASS:
            status = SpanStatus.OK
        elif vout.overruled_worker:
            status = SpanStatus.OVERRULED
        else:
            status = SpanStatus.REJECTED
        spans.append(_span(AgentName.VERIFIER, status, model=call.response.model,
                           tokens_in=call.response.tokens_in, tokens_out=call.response.tokens_out,
                           cost_usd=call.cost_usd, latency_ms=call.latency_ms, verdict=vout.verdict.value))
        for rc in vout.reason_codes:
            if rc.value not in reason_codes:
                reason_codes.append(rc.value)
        deps.audit.event("verifier", "verifier.verdict", rec.id, verdict=vout.verdict.value,
                         reason_codes=[r.value for r in vout.reason_codes], overruled=vout.overruled_worker)
        return {"verifier": vout, "spans": spans, "spent_usd": spent, "reason_codes": reason_codes}

    def retry(state: RecordState) -> dict:
        attempt = state.get("attempt", 0) + 1
        deps.audit.event("orchestrator", "worker.retry", state["record"].id, attempt=attempt)
        return {"attempt": attempt, "reason_codes": []}

    def approval(state: RecordState) -> dict:
        n = state["normalized"]
        chain = ApprovalChain(n.amount)
        trail = chain.drive_to_delivery()
        for t in trail:
            deps.audit.event("approval", "approval.transition", n.id, state=t["state"], role=t.get("role"))
        deps.audit.event("delivery", "delivery.completed", n.id, amount=n.amount)
        drift = state.get("drift")
        return {"status": "delivered", "approval_trail": trail,
                "reason_code": (ReasonCode.SCHEMA_DRIFT.value if drift else None),
                "reason_class": (ReasonClass.B.value if drift else None)}

    def narrate(state: RecordState) -> dict:
        n = state["normalized"]
        out, call = deps.narrator.narrate(  # type: ignore[union-attr]
            deps.run_id, n, state.get("approval_trail", []), deps.settings.cheap_model)
        spans = list(state["spans"])
        spans.append(_span(AgentName.NARRATOR, SpanStatus.OK, model=call.response.model,
                           tokens_in=call.response.tokens_in, tokens_out=call.response.tokens_out,
                           cost_usd=call.cost_usd, latency_ms=call.latency_ms))
        deps.audit.event("narrator", "narrator.summarized", n.id, narrative=out.narrative)
        return {"spans": spans}

    def exception(state: RecordState) -> dict:
        n = state["normalized"]
        rc = state.get("reason_code")
        if rc is None:  # verifier-driven failure
            for cand in ("AGENT_HALLUCINATION", "AGENT_MALFORMED", "UNVERIFIED_ANOMALY", "INJECTION_BLOCKED"):
                if cand in state.get("reason_codes", []):
                    rc = cand
                    break
            rc = rc or "UNVERIFIED_ANOMALY"
        trail = state.get("approval_trail")
        if not trail:
            chain = ApprovalChain(n.amount); chain.block(rc); trail = chain.trail
        deps.audit.event("orchestrator", "exception.finalized", n.id, reason_code=rc)
        return {"status": "exception", "reason_code": rc, "reason_class": "A", "approval_trail": trail}

    # ------------------------------------------------------------------ #
    def after_normalize(state): return "exception" if state.get("status") == "exception" else "worker"
    def after_worker(state): return "exception" if state.get("status") == "exception" else "verifier"

    def after_verifier(state):
        v = state["verifier"]
        if v.verdict == Verdict.PASS:
            return "approval"
        if orch.should_retry(v, state.get("attempt", 0)):
            return "retry"
        return "exception"

    g = StateGraph(RecordState)
    for name, fn in [("normalize", normalize), ("worker", worker), ("verifier", verifier),
                     ("retry", retry), ("approval", approval), ("exception", exception)]:
        g.add_node(name, fn)
    g.add_edge(START, "normalize")
    g.add_conditional_edges("normalize", after_normalize, {"worker": "worker", "exception": "exception"})
    g.add_conditional_edges("worker", after_worker, {"verifier": "verifier", "exception": "exception"})
    g.add_conditional_edges("verifier", after_verifier,
                            {"approval": "approval", "retry": "retry", "exception": "exception"})
    g.add_edge("retry", "worker")
    g.add_edge("exception", END)

    if deps.settings.enable_narrator and deps.narrator is not None:
        g.add_node("narrate", narrate)
        g.add_edge("approval", "narrate")
        g.add_edge("narrate", END)
    else:
        g.add_edge("approval", END)
    return g.compile()
