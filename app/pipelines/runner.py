"""Pipeline runner — batch orchestration around the per-record LangGraph.

1) persist run  2) intake all sources  3) normalize batch + build RunContext
4) emit superseded records directly; run every latest record through the graph
5) assemble the schema-exact audit bundle + branded package + exception queue.
"""
from __future__ import annotations

from dataclasses import dataclass

from app.agents.orchestrator import OrchestratorAgent
from app.agents.verifier import VerifierAgent
from app.agents.worker import WorkerAgent
from app.config import Settings, get_settings
from app.database.engine import init_db, session_scope
from app.database.repositories import (
    AuditRepository,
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
from app.services.audit_service import AuditService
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
    audit: dict


class PipelineRunner:
    def __init__(self, settings: Settings | None = None) -> None:
        self._s = settings or get_settings()

    def run(self, run_id: str | None = None) -> RunResult:
        init_db()
        s = self._s
        run_id = run_id or new_id("run")

        with session_scope() as session:
            run_repo = RunRepository(session)
            raw_repo = RawRecordRepository(session)
            audit_repo = AuditRepository(session)
            trace_repo = TraceRepository(session)
            txn_repo = TranscriptRepository(session)

            run_repo.create(run_id, utcnow_iso(), "replay" if s.replay_llm else "record", s.case_id)
            audit = AuditService(audit_repo, trace_repo, run_id)
            amd = s.amendment
            audit.event("system", "run.started", None, case_id=s.case_id,
                        amendment_role=amd.role, amendment_threshold=amd.threshold,
                        replay=s.replay_llm, seed_dir=s.seed_dir)

            # Intake + normalize whole batch.
            records = IntakeService(raw_repo, audit, run_id, s.seed_dir).ingest()
            normalizer = NormalizationService()
            normalized_by_id = {}
            pairs = []
            for rec in records:
                n = normalizer.normalize(rec)
                normalized_by_id[(rec.id, rec.version)] = n
                pairs.append((rec, n))
            ctx = RunContext.build(pairs)

            client = build_client(s)
            gateway = LLMGateway(client, s, txn_repo, run_id)
            narrator = None
            if s.enable_narrator:
                from app.agents.narrator import NarratorAgent
                narrator = NarratorAgent(gateway)
            deps = PipelineDeps(
                run_id=run_id, settings=s,
                orchestrator=OrchestratorAgent(), router=ModelRouter(),
                worker=WorkerAgent(gateway), verifier=VerifierAgent(gateway),
                detection=DetectionService(), audit=audit, run_ctx=ctx,
                normalized_by_id=normalized_by_id, narrator=narrator,
            )
            graph = build_graph(deps)

            audit_records: list[dict] = []
            for rec in records:
                n = normalized_by_id[(rec.id, rec.version)]
                if ctx.is_superseded(n):
                    audit.event("orchestrator", "record.superseded", rec.id, version=rec.version)
                    audit_records.append(_superseded_record(rec))
                    continue
                final = graph.invoke({"record": rec}, config={"recursion_limit": 50})
                audit_records.append(_build_record(rec, final))

            # Branded package + hashes.
            package = [r["delivered_fields"] for r in audit_records
                       if r["status"] == "delivered" and r.get("delivered_fields")]
            oph = export_service.output_package_hash(package)

            delivered = [r for r in audit_records if r["status"] == "delivered"]
            exceptions = [r for r in audit_records if r["status"] == "exception"]
            spans = [sp for r in audit_records for sp in r.get("agent_trace", [])]
            total_cost = round(sum(sp.get("cost_usd") or 0.0 for sp in spans), 8)
            latencies = [sp.get("latency_ms") or 0.0 for sp in spans if sp.get("latency_ms")]

            audit.event("system", "run.finished", None,
                        records=len(audit_records), delivered=len(delivered), exceptions=len(exceptions))

            events = _renumber_events(audit_repo.list_for_run(run_id))
            cost = {
                "total_usd": total_cost,
                "avg_usd_per_record": round(total_cost / max(1, len(audit_records)), 8),
                "p95_latency_ms": _p95(latencies),
                "records": len(audit_records),
                "projected_usd_per_10k": round(total_cost / max(1, len(audit_records)) * 10000, 4),
            }
            audit_bundle = {
                "case_id": s.case_id,
                "pipeline_version": s.pipeline_version,
                "generated_at": utcnow_iso(),
                "seed_dir": s.seed_dir,
                "pipeline_now": s.pipeline_now,
                "amendment": {"role": amd.role, "threshold": amd.threshold},
                "agents": _roster(deps),
                "cost": cost,
                "output_package_hash": oph,
                "records": audit_records,
                "events": events,
            }

            out_paths = export_service.write_outputs(s.out_dir, audit_bundle, audit_records, package)
            run_repo.finish(run_id, utcnow_iso(), "completed", total_cost, cost)

            summary = {"records": len(audit_records), "delivered": len(delivered),
                       "exceptions": len(exceptions),
                       "reason_codes": sorted({r.get("reason_code") for r in audit_records if r.get("reason_code")}),
                       "total_cost_usd": total_cost, "p95_latency_ms": cost["p95_latency_ms"]}
            log.info("run %s complete: %s", run_id, summary)
            return RunResult(run_id=run_id, summary=summary, out_paths=out_paths, audit=audit_bundle)


def _build_record(rec, final: dict) -> dict:
    return {
        "id": rec.id,
        "version": rec.version,
        "source_format": rec.source_format.value,
        "source_version_hash": rec.source_version_hash,
        "status": final.get("status", "exception"),
        "reason_code": final.get("reason_code"),
        "reason_class": final.get("reason_class"),
        "transcript_hash": final.get("transcript_hash"),
        "delivered_fields": final.get("delivered_fields"),
        "delivered_fields_hash": final.get("delivered_fields_hash"),
        "agent_trace": final.get("spans", []),
        "approval_trail": final.get("approval_trail", []),
    }


def _superseded_record(rec) -> dict:
    return {
        "id": rec.id, "version": rec.version, "source_format": rec.source_format.value,
        "source_version_hash": rec.source_version_hash, "status": "superseded",
        "reason_code": "SUPERSEDED_VERSION", "reason_class": "B",
        "transcript_hash": None, "delivered_fields": None, "delivered_fields_hash": None,
        "agent_trace": [], "approval_trail": [],
    }


def _roster(deps: PipelineDeps) -> list[dict]:
    roster = [
        deps.orchestrator.contract.roster_entry(),
        deps.router.contract.roster_entry(),
        deps.worker.contract.roster_entry(),
        deps.verifier.contract.roster_entry(),
    ]
    if deps.narrator is not None:
        roster.append(deps.narrator.contract.roster_entry())
    return roster


def _renumber_events(rows) -> list[dict]:
    out = []
    for i, e in enumerate(rows):
        out.append({"seq": i, "ts": e.timestamp, "actor": e.actor,
                    "action": e.action, "record_id": e.record_id, "payload": e.payload})
    return out


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))
    return round(ordered[idx], 3)
