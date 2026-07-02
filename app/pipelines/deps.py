"""Dependency bundle handed to the graph nodes.

Bundling the collaborators (agents + services + run-level context) keeps the
graph wiring declarative and makes the whole pipeline trivially testable — swap
any dependency in a test.
"""
from __future__ import annotations

from dataclasses import dataclass, field

from app.agents.narrator import NarratorAgent
from app.agents.orchestrator import OrchestratorAgent
from app.agents.verifier import VerifierAgent
from app.agents.worker import WorkerAgent
from app.config import Settings
from app.contracts.records import NormalizedRecord
from app.database.repositories import NormalizedRepository
from app.llm.router import ModelRouter
from app.services.approval_service import ApprovalService
from app.services.audit_service import AuditService
from app.services.delivery_service import DeliveryService
from app.services.detection_service import DetectionService, RunContext


@dataclass
class PipelineDeps:
    run_id: str
    settings: Settings
    worker: WorkerAgent
    verifier: VerifierAgent
    orchestrator: OrchestratorAgent
    detection: DetectionService
    approval: ApprovalService
    delivery: DeliveryService
    audit: AuditService
    normalized_repo: NormalizedRepository
    router: ModelRouter
    run_ctx: RunContext
    normalized_by_id: dict[str, NormalizedRecord]
    narrator: NarratorAgent | None = None        # 4th-agent extension (optional)
    spent_usd: float = 0.0                       # cumulative cost, mutated in place
    approvals_by_id: dict[str, list] = field(default_factory=dict)
