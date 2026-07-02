"""Normalization — deterministic map of a raw work-request onto the canonical,
versioned schema. Records renamed keys (SCHEMA_DRIFT evidence) and unmapped keys.
No model calls here; this is the orchestration/normalize stage.
"""
from __future__ import annotations

from app.config import get_settings
from app.contracts.records import NormalizedRecord, RecordInput
from app.schema_registry import all_known_source_keys, extract_canonical
from app.utils.ids import utcnow_iso

_ENVELOPE = {"source_file", "from", "to", "subject", "content-type", "record_id"}


class NormalizationService:
    def __init__(self) -> None:
        self._schema_version = get_settings().pipeline_version
        self._known = all_known_source_keys() | _ENVELOPE

    def normalize(self, record: RecordInput) -> NormalizedRecord:
        fields, renamed = extract_canonical(record.raw)
        unmapped = {k: v for k, v in record.raw.items() if str(k).lower() not in self._known}
        return NormalizedRecord(
            id=record.id,
            schema_version=self._schema_version,
            source_format=record.source_format,
            source_version_hash=record.source_version_hash,
            owner=fields.get("owner"),
            deadline=fields.get("deadline"),
            category=fields.get("category"),
            amount=fields.get("amount"),
            notes=fields.get("notes"),
            version=(fields.get("version") if fields.get("version") is not None else record.version),
            renamed_fields=renamed,
            unmapped_fields=unmapped,
            normalized_at=utcnow_iso(),
        )
