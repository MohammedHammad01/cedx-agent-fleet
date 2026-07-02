"""Pipeline runner — batch orchestration around the per-record LangGraph.

Flow:
  1. persist the run
  2. intake all sources
  3. normalize the whole batch (needed for cross-record stats) + build RunContext
  4. run each record through the compiled graph
  5. collect deliveries + exceptions, finalize the run, write the out/ bundle
"""
from __future__ import annotations

from dataclasses import dataclass

from app.agents.narrator import NarratorAgent
from app.agents.orchestrator import OrchestratorAgent
from app.agents.verifier import VerifierAgent
from app.agents.worker import WorkerAgent
from app.config import Settings, get_settings
from app.contracts.audit import ExceptionItem
from app.contracts.enums import RecordDisposition, ReasonCode
from app.database.engine import init_db, session_scope
from app.database.repositories import (
    ApprovalRepository,
    AuditRepository,
    NormalizedRepository,
    RawRecordRepository,
    RunRepository,
    TraceRepository,
    TranscriptRepository,
)
from app.llm.factory import build_client
from app.llm.gateway import LLMGateway
from app.llm.router import ModelRouter
from app.logging_config import get_logger
from app.pipelines.deps import PipelineDeps
from app.pipelines.graph import build_graph
from app.services import export_service
from app.services.approval_service import ApprovalService
from app.services.audit_service import AuditService
from app.services.delivery_service import DeliveryService
from app.services.detection_service import DetectionService, RunContext
from app.services.intake_service import IntakeService
from app.services.normalization_service import NormalizationService
from app.utils.ids import new_id, utcnow_iso

log = get_logger(__name__)


@dataclass
class RunResult:
    run_id: str
    summary: dict
    out_paths: dict[str, str]


class PipelineRunner:
    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings or get_settings()

    def run(self, run_id: str | None = None) -> RunResult:
        init_db()
        run_id = run_id or new_id("run")
        s = self._settings

        with session_scope() as session:
            run_repo = RunRepository(session)
            raw_repo = RawRecordRepository(session)
            norm_repo = NormalizedRepository(session)
            appr_repo = ApprovalRepository(session)
            audit_repo = AuditRepository(session)
            trace_repo = TraceRepository(session)
            txn_repo = TranscriptRepository(session)

            run_repo.create(run_id, utcnow_iso(), s.llm_mode, s.case_id)
            audit = AuditService(audit_repo, trace_repo, run_id)
            audit.event("system", "run.started", None, llm_mode=s.llm_mode, case_id=s.case_id)

            # 1-2. Intake.
            intake = IntakeService(raw_repo, audit, run_id, s.seed_dir)
            records = intake.ingest()

            # 3. Normalize whole batch + build cross-record context.
            normalizer = NormalizationService()
            normalized_by_id = {}
            pairs = []
            for rec in records:
                n = normalizer.normalize(rec)
                normalized_by_id[rec.record_id] = n
                pairs.append((rec, n))
            run_ctx = RunContext.build(pairs)

            # 4. Assemble dependencies + graph.
            client = build_client(s)
            gateway = LLMGateway(client, s, txn_repo, run_id)
            deps = PipelineDeps(
                run_id=run_id,
                settings=s,
                worker=WorkerAgent(gateway),
                verifier=VerifierAgent(gateway),
                orchestrator=OrchestratorAgent(),
                detection=DetectionService(),
                approval=ApprovalService(appr_repo, run_id),
                delivery=DeliveryService(),
                audit=audit,
                normalized_repo=norm_repo,
                router=ModelRouter(),
                run_ctx=run_ctx,
                normalized_by_id=normalized_by_id,
                narrator=(NarratorAgent(gateway) if s.enable_narrator else None),
            )
            graph = build_graph(deps)

            # 5. Drive every record through the graph.
            deliveries = []
            exceptions = []
            counts = {d.value: 0 for d in RecordDisposition}
            for rec in records:
                final = graph.invoke(
                    {"run_id": run_id, "record": rec, "scratch": {}},
                    config={"recursion_limit": 50},
                )
                disposition = final.get("disposition", RecordDisposition.EXCEPTION.value)
                counts[disposition] = counts.get(disposition, 0) + 1
                if final.get("delivery") is not None:
                    deliveries.append(final["delivery"])
                if disposition in (RecordDisposition.EXCEPTION.value, RecordDisposition.ABSTAINED.value):
                    exceptions.append(
                        ExceptionItem(
                            record_id=rec.record_id,
                            run_id=run_id,
                            reason_codes=[ReasonCode(rc) for rc in final.get("reason_codes", [])],
                            detail="; ".join(final.get("detail", [])),
                            source_hash=rec.source_hash,
                            created_at=utcnow_iso(),
                        )
                    )

            # 6. Finalize + export.
            traces = trace_repo.list_for_run(run_id)
            summary = {
                "records": len(records),
                "dispositions": counts,
                "delivered": len(deliveries),
                "exceptions": len(exceptions),
                "total_cost_usd": round(deps.spent_usd, 6),
                "agent_invocations": len(traces),
                "p95_latency_ms": _p95([t.latency_ms for t in traces]),
                "avg_cost_usd": round(deps.spent_usd / max(1, len(traces)), 8),
            }
            audit.event("system", "run.finished", None, **summary)
            run_repo.finish(run_id, utcnow_iso(), "completed", deps.spent_usd, summary)

            events = audit_repo.list_for_run(run_id)
            traces = trace_repo.list_for_run(run_id)
            out_paths = export_service.write_bundle(
                s.out_path, run_id, s.case_id, summary, events, traces, exceptions, deliveries
            )
            log.info("run %s complete: %s", run_id, summary)
            return RunResult(run_id=run_id, summary=summary, out_paths=out_paths)


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))
    return round(ordered[idx], 3)
