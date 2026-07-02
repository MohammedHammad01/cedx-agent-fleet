"""Record contracts — raw intake and the canonical normalized schema.

The canonical schema is versioned; the normalization service maps arbitrary
source shapes onto it and records the schema version so drift is detectable.
"""
from __future__ import annotations

import datetime as _dt
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from app.contracts.enums import SourceType


class RecordInput(BaseModel):
    """A raw record exactly as it arrived from a source, plus provenance."""

    model_config = ConfigDict(extra="allow")  # keep unexpected fields for drift detection

    record_id: str
    source_type: SourceType
    source_hash: str
    raw: dict[str, Any]
    ingested_at: str


class NormalizedRecord(BaseModel):
    """Canonical, downstream-facing shape. Everything maps onto this."""

    model_config = ConfigDict(extra="forbid")

    record_id: str
    schema_version: str
    source_type: SourceType
    source_hash: str

    # Canonical business fields (generic on purpose).
    entity_name: str | None = None
    amount: float | None = None
    currency: str = "USD"
    issued_date: _dt.date | None = None
    effective_date: _dt.date | None = None
    description: str | None = None
    version: int = 1

    # Provenance / quality.
    unmapped_fields: dict[str, Any] = Field(default_factory=dict)
    normalized_at: str

    def business_value(self) -> float:
        """Numeric value used by the CASE compliance-threshold check."""
        return float(self.amount or 0.0)
