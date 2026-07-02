"""The LangGraph pipeline — one node per agent/stage, real conditional edges.

    START -> normalize -> worker -> verifier -> approval -> delivery -> END
                  |          |          |  \\__ retry __/
                  v          v          v
               exception  exception  exception

Conditional edges implement: exception queue, worker retry (escalated model),
abstain, budget-exceeded, and verifier rejection. State is the typed
:class:`RecordState`.
"""
from __future__ import annotations

from app.contracts.enums import ApprovalState, RecordDisposition, ReasonCode
from app.llm.router import RoutingSignals
from app.logging_config import get_logger
from app.pipelines.deps import PipelineDeps
from app.pipelines.state import RecordState

log = get_logger(__name__)


def build_graph(deps: PipelineDeps):
    from langgraph.graph import END, START, StateGraph

    # ------------------------------------------------------------------ #
    # Nodes
    # ------------------------------------------------------------------ #
    def normalize(state: RecordState) -> dict:
        record = state["record"]
        normalized = deps.normalized_by_id[record.record_id]
        deps.normalized_repo.save(deps.run_id, normalized)
        findings = deps.detection.analyze(record, normalized, deps.run_ctx)
        deps.approval.open(record.record_id, normalized.business_value())
        deps.audit.event("orchestrator", "normalize.completed", record.record_id,
                         reason_codes=[f.code.value for f in findings])
        return {
            "normalized": normalized,
            "reason_codes": [f.code.value for f in findings],
            "detail": [f.detail for f in findings],
            "attempt": 0,
        }

    def worker(state: RecordState) -> dict:
        record = state["record"]
        normalized = state["normalized"]
        attempt = state.get("attempt", 0)
        reasons = list(state.get("reason_codes", []))
        detail = list(state.get("detail", []))

        # Guardrails before spending anything.
        if deps.orchestrator.is_loop(attempt):
            reasons.append(ReasonCode.AGENT_LOOP.value)
            detail.append(f"exceeded max agent loops at attempt {attempt}")
            return {"reason_codes": reasons, "detail": detail}
        if deps.orchestrator.budget_exceeded(deps.spent_usd):
            reasons.append(ReasonCode.BUDGET_EXCEEDED.value)
            detail.append(f"run budget exceeded (spent ${deps.spent_usd:.4f})")
            return {"reason_codes": reasons, "detail": detail}

        decision = deps.router.choose(
            RoutingSignals(
                amount=normalized.amount,
                worker_confidence=(state.get("worker").confidence if state.get("worker") else None),
                verifier_disagreed=attempt > 0,
                attempt=attempt,
                budget_remaining=deps.orchestrator.budget_remaining_fraction(deps.spent_usd),
            )
        )
        deps.orchestrator.enforce_topology(deps.orchestrator, deps.worker.contract.name)
        output, trace = deps.worker.run(deps.run_id, normalized, decision.model)
        deps.audit.trace(trace)
        deps.spent_usd += trace.cost_usd
        deps.audit.event("worker", "worker.assembled", record.record_id,
                         model=decision.model, tier=decision.tier, route_reason=decision.reason,
                         confidence=output.confidence, abstained=output.abstained)

        if output.confidence < deps.settings.low_confidence_threshold and not output.abstained:
            reasons.append(ReasonCode.LOW_CONFIDENCE.value)
            detail.append(f"worker confidence {output.confidence} < {deps.settings.low_confidence_threshold}")

        return {"worker": output, "model": decision.model, "attempt": attempt,
                "reason_codes": reasons, "detail": detail}

    def verifier(state: RecordState) -> dict:
        record = state["record"]
        normalized = state["normalized"]
        worker_out = state["worker"]
        reasons = list(state.get("reason_codes", []))
        detail = list(state.get("detail", []))

        deps.orchestrator.enforce_topology(deps.orchestrator, deps.verifier.contract.name)
        vout, trace = deps.verifier.verify(deps.run_id, record, normalized, worker_out, state["model"])
        deps.audit.trace(trace)
        deps.spent_usd += trace.cost_usd

        for rc in vout.reason_codes:
            if rc.value not in reasons:
                reasons.append(rc.value)
        if vout.overruled_worker:
            detail.append("verifier OVERRULED worker")
        deps.audit.event("verifier", "verifier.verdict", record.record_id,
                         verdict=vout.verdict.value, reason_codes=[r.value for r in vout.reason_codes],
                         overruled=vout.overruled_worker)
        return {"verifier": vout, "reason_codes": reasons, "detail": detail}

    def retry(state: RecordState) -> dict:
        """Bump the attempt and clear agent reason codes for a fresh escalated pass."""
        attempt = state.get("attempt", 0) + 1
        deps.audit.event("orchestrator", "worker.retry", state["record"].record_id, attempt=attempt)
        return {"attempt": attempt, "reason_codes": [], "detail": []}

    def approval(state: RecordState) -> dict:
        rid = state["record"].record_id
        decisions = deps.approval.drive_to_delivery(rid)
        deps.approvals_by_id[rid] = decisions
        for d in decisions:
            deps.audit.event("approval", "approval.transition", rid,
                             from_state=d.from_state.value, to_state=d.to_state.value, role=d.role)
        return {"scratch": {"approvals": [d.model_dump(mode="json") for d in decisions]}}

    def delivery(state: RecordState) -> dict:
        rid = state["record"].record_id
        normalized = state["normalized"]
        pkg = deps.delivery.build(normalized, ApprovalState.DELIVERED, deps.approvals_by_id[rid])
        deps.normalized_repo.save(deps.run_id, normalized, RecordDisposition.DELIVERED.value)
        deps.audit.event("delivery", "delivery.completed", rid, amount=normalized.amount)
        return {"delivery": pkg, "disposition": RecordDisposition.DELIVERED.value}

    def narrate(state: RecordState) -> dict:
        """4th-agent extension node (only wired when settings.enable_narrator)."""
        rid = state["record"].record_id
        normalized = state["normalized"]
        deps.orchestrator.enforce_topology(deps.orchestrator, deps.narrator.contract.name)
        output, trace = deps.narrator.narrate(
            deps.run_id, normalized, deps.approvals_by_id[rid], state.get("model", deps.settings.cheap_model)
        )
        deps.audit.trace(trace)
        deps.spent_usd += trace.cost_usd
        deps.audit.event("narrator", "narrator.summarized", rid, narrative=output.narrative)
        return {}

    def exception(state: RecordState) -> dict:
        rid = state["record"].record_id
        worker_out = state.get("worker")
        disposition = (
            RecordDisposition.ABSTAINED.value
            if worker_out is not None and worker_out.abstained
            else RecordDisposition.EXCEPTION.value
        )
        deps.normalized_repo.save(deps.run_id, state["normalized"], disposition)
        deps.audit.event("orchestrator", "exception.queued", rid,
                         disposition=disposition, reason_codes=state.get("reason_codes", []),
                         detail=state.get("detail", []))
        return {"disposition": disposition}

    # ------------------------------------------------------------------ #
    # Routers (conditional edges)
    # ------------------------------------------------------------------ #
    def after_normalize(state: RecordState) -> str:
        return "exception" if state.get("reason_codes") else "worker"

    def after_worker(state: RecordState) -> str:
        reasons = state.get("reason_codes", [])
        # Guardrail failures, hard abstain, or low-confidence (soft abstain) all
        # park the record rather than deliver uncertain output.
        blocking = {ReasonCode.AGENT_LOOP.value, ReasonCode.BUDGET_EXCEEDED.value, ReasonCode.LOW_CONFIDENCE.value}
        if blocking & set(reasons):
            return "exception"
        if state["worker"].abstained:
            return "exception"
        return "verifier"

    def after_verifier(state: RecordState) -> str:
        vout = state["verifier"]
        if vout.verdict.value == "pass":
            return "approval"
        if deps.orchestrator.should_retry(vout, state.get("attempt", 0)):
            return "retry"
        return "exception"

    # ------------------------------------------------------------------ #
    # Wiring
    # ------------------------------------------------------------------ #
    g = StateGraph(RecordState)
    g.add_node("normalize", normalize)
    g.add_node("worker", worker)
    g.add_node("verifier", verifier)
    g.add_node("retry", retry)
    g.add_node("approval", approval)
    g.add_node("delivery", delivery)
    g.add_node("exception", exception)

    g.add_edge(START, "normalize")
    g.add_conditional_edges("normalize", after_normalize, {"worker": "worker", "exception": "exception"})
    g.add_conditional_edges("worker", after_worker, {"verifier": "verifier", "exception": "exception"})
    g.add_conditional_edges("verifier", after_verifier,
                            {"approval": "approval", "retry": "retry", "exception": "exception"})
    g.add_edge("retry", "worker")
    g.add_edge("approval", "delivery")
    g.add_edge("exception", END)

    # Extension point: splice the Narrator agent onto the delivery path when enabled.
    if deps.settings.enable_narrator and deps.narrator is not None:
        g.add_node("narrate", narrate)
        g.add_edge("delivery", "narrate")
        g.add_edge("narrate", END)
    else:
        g.add_edge("delivery", END)
    return g.compile()
