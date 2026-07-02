"""Normalization service — deterministic map of raw source onto canonical schema.

This is the orchestration/normalize stage: mechanical synonym mapping + type
coercion + drift capture. It does NOT call the model. The result is the agreed
"source of truth" that the Worker assembles from and the Verifier grounds
against.
"""
from __future__ import annotations

from app.config import get_settings
from app.contracts.records import NormalizedRecord, RecordInput
from app.schema_registry import all_known_source_keys, extract_canonical
from app.utils.ids import utcnow_iso


class NormalizationService:
    def __init__(self) -> None:
        self._schema_version = get_settings().schema_version
        self._known_keys = all_known_source_keys()

    def normalize(self, record: RecordInput) -> NormalizedRecord:
        f = extract_canonical(record.raw)
        unmapped = {
            k: v for k, v in record.raw.items() if str(k).lower() not in self._known_keys
        }
        return NormalizedRecord(
            record_id=record.record_id,
            schema_version=self._schema_version,
            source_type=record.source_type,
            source_hash=record.source_hash,
            entity_name=(str(f["entity_name"]) if f.get("entity_name") is not None else None),
            amount=f.get("amount"),
            currency=str(f.get("currency") or "USD"),
            issued_date=f.get("issued_date"),
            effective_date=f.get("effective_date"),
            description=(str(f["description"]) if f.get("description") is not None else None),
            version=f.get("version", 1),
            unmapped_fields=unmapped,
            normalized_at=utcnow_iso(),
        )
