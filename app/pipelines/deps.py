"""Dependency bundle handed to the graph nodes (keeps wiring declarative + testable)."""
from __future__ import annotations

from dataclasses import dataclass

from app.agents.orchestrator import OrchestratorAgent
from app.agents.verifier import VerifierAgent
from app.agents.worker import WorkerAgent
from app.config import Settings
from app.contracts.records import NormalizedRecord
from app.llm.router import ModelRouter
from app.services.audit_service import AuditService
from app.services.detection_service import DetectionService, RunContext


@dataclass
class PipelineDeps:
    run_id: str
    settings: Settings
    orchestrator: OrchestratorAgent
    router: ModelRouter
    worker: WorkerAgent
    verifier: VerifierAgent
    detection: DetectionService
    audit: AuditService
    run_ctx: RunContext
    normalized_by_id: dict[tuple[str, int], NormalizedRecord]
    narrator: object | None = None
