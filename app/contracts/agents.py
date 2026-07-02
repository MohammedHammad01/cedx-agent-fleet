"""Agent I/O contracts + the per-invocation trace span."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.contracts.enums import AgentName, ReasonCode, SpanStatus, Verdict


class WorkerOutput(BaseModel):
    """Structured branded draft produced by the Worker agent."""

    id: str
    delivered_fields: dict[str, Any]
    confidence: float = Field(ge=0.0, le=1.0)
    abstained: bool = False
    abstain_reason: str | None = None
    rationale: str = ""


class VerifierOutput(BaseModel):
    """Independent verdict produced by the Verifier agent."""

    id: str
    verdict: Verdict
    reason_codes: list[ReasonCode] = Field(default_factory=list)
    unsupported_fields: list[str] = Field(default_factory=list)
    overruled_worker: bool = False
    notes: str = ""


class AgentSpan(BaseModel):
    """One agent step on one record — the observability backbone (audit_trace)."""

    agent: AgentName
    status: SpanStatus
    model: str | None = None
    prompt_version: str | None = None
    tokens_in: int | None = None
    tokens_out: int | None = None
    cost_usd: float | None = None
    latency_ms: float | None = None
    retries: int | None = 0
    transcript_hash: str | None = None
    verdict: Verdict | None = None

    def to_json(self) -> dict:
        d = self.model_dump(mode="json")
        return d


class NarratorOutput(BaseModel):
    """Plain-language explanation of a record's journey (4th-agent extension)."""

    id: str
    narrative: str


class AgentContract(BaseModel):
    name: AgentName
    role: str                              # orchestrator|worker|verifier|router|operator|other
    version: str
    prompt_version: str
    models: list[str] = Field(default_factory=list)
    allowed_downstream: list[AgentName] = Field(default_factory=list)

    def roster_entry(self) -> dict:
        return {
            "name": self.name.value,
            "role": self.role,
            "models": self.models,
            "prompt_version": self.prompt_version,
            "can_call": [a.value for a in self.allowed_downstream],
        }
