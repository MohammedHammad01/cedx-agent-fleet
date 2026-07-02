"""Record contracts — raw intake envelope + canonical work-request schema."""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict

from app.contracts.enums import SourceFormat


class RecordInput(BaseModel):
    """A raw work-request exactly as it arrived, plus provenance."""

    model_config = ConfigDict(extra="allow")

    id: str
    source_format: SourceFormat
    source_version_hash: str
    version: int = 1
    raw: dict[str, Any]
    ingested_at: str


class NormalizedRecord(BaseModel):
    """Canonical, versioned work-request. Everything downstream maps onto this."""

    model_config = ConfigDict(extra="forbid")

    id: str
    schema_version: str
    source_format: SourceFormat
    source_version_hash: str

    owner: str | None = None
    deadline: str | None = None          # ISO date string (JSON-safe for hashing)
    category: str | None = None
    amount: float | None = None
    notes: str | None = None
    version: int = 1

    renamed_fields: dict[str, str] = {}  # canonical -> source key (drift evidence)
    unmapped_fields: dict[str, Any] = {}
    normalized_at: str

    def business_value(self) -> float:
        return float(self.amount or 0.0)
