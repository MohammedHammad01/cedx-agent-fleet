"""Agent I/O contracts and the per-invocation trace.

Every agent declares its input schema, output schema, version, prompt version
and the set of downstream agents it is allowed to call. The orchestrator uses
``allowed_downstream`` to enforce topology at runtime.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from app.contracts.enums import AgentName, ReasonCode, Verdict


class WorkerOutput(BaseModel):
    """Structured draft produced by the Worker agent."""

    record_id: str
    # The canonical fields the worker extracted/normalized (mirrors NormalizedRecord).
    fields: dict[str, Any]
    confidence: float = Field(ge=0.0, le=1.0)
    abstained: bool = False
    abstain_reason: str | None = None
    # Free-text rationale, saved to the transcript for explainability.
    rationale: str = ""


class VerifierOutput(BaseModel):
    """Independent verdict produced by the Verifier agent."""

    record_id: str
    verdict: Verdict
    reason_codes: list[ReasonCode] = Field(default_factory=list)
    # Fields the verifier could NOT ground in the source (hallucinations).
    unsupported_fields: list[str] = Field(default_factory=list)
    overruled_worker: bool = False
    notes: str = ""


class AgentTrace(BaseModel):
    """One agent invocation. Persisted for observability / cost accounting."""

    trace_id: str
    run_id: str
    record_id: str | None
    agent: AgentName
    model: str
    prompt_version: str
    status: str  # ok | error | abstain | overruled
    tokens_in: int = 0
    tokens_out: int = 0
    cost_usd: float = 0.0
    latency_ms: float = 0.0
    transcript_id: str | None = None
    detail: str = ""


class NarratorOutput(BaseModel):
    """Plain-language explanation of a record's journey (extension example)."""

    record_id: str
    narrative: str


class AgentContract(BaseModel):
    """Static description of an agent — used for topology enforcement + docs."""

    name: AgentName
    version: str
    prompt_version: str
    allowed_downstream: list[AgentName] = Field(default_factory=list)
