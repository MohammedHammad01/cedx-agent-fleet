"""Intake service — parse the seed pack and persist every record.

Three source readers (JSON feed, email inbox, PDF) all normalise onto the same
``RecordInput`` envelope with a content hash. Persistence is idempotent by
(run, record_id): re-running intake over the same feed never duplicates rows.
Nothing is processed only in memory — the raw record is written first.
"""
from __future__ import annotations

import json
import os
import re
from typing import Any

from app.contracts.enums import SourceType
from app.contracts.records import RecordInput
from app.database.repositories import RawRecordRepository
from app.logging_config import get_logger
from app.services.audit_service import AuditService
from app.utils.hashing import sha256_hex
from app.utils.ids import utcnow_iso

log = get_logger(__name__)


def _parse_kv_body(body: str) -> dict[str, Any]:
    """Extract ``Key: value`` pairs from an email/PDF text body."""
    fields: dict[str, Any] = {}
    for line in body.splitlines():
        m = re.match(r"\s*([A-Za-z0-9 _-]{2,40}?)\s*[:=]\s*(.+?)\s*$", line)
        if m:
            key = m.group(1).strip().lower().replace(" ", "_")
            fields[key] = m.group(2).strip()
    return fields


class IntakeService:
    def __init__(self, raw_repo: RawRecordRepository, audit: AuditService, run_id: str, seed_dir: str) -> None:
        self._raw = raw_repo
        self._audit = audit
        self._run_id = run_id
        self._seed_dir = seed_dir

    # --- public ---------------------------------------------------------- #
    def ingest(self) -> list[RecordInput]:
        records: list[RecordInput] = []
        records += self._read_feed()
        records += self._read_emails()
        records += self._read_pdfs()

        for rec in records:
            self._raw.upsert(self._run_id, rec)
            self._audit.event(
                "intake", "intake.persisted", rec.record_id,
                source_type=rec.source_type.value, source_hash=rec.source_hash,
            )
        log.info("intake ingested %d records", len(records))
        return records

    # --- readers --------------------------------------------------------- #
    def _make(self, record_id: str, source: SourceType, raw: dict[str, Any]) -> RecordInput:
        return RecordInput(
            record_id=str(record_id),
            source_type=source,
            source_hash=sha256_hex(raw),
            raw=raw,
            ingested_at=utcnow_iso(),
        )

    def _read_feed(self) -> list[RecordInput]:
        path = os.path.join(self._seed_dir, "feed.json")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        rows = data.get("records", data) if isinstance(data, dict) else data
        out = []
        for r in rows:
            rid = r.get("record_id") or r.get("id")
            out.append(self._make(rid, SourceType.JSON_FEED, r))
        return out

    def _read_emails(self) -> list[RecordInput]:
        path = os.path.join(self._seed_dir, "emails", "inbox.json")
        if not os.path.exists(path):
            return []
        with open(path, encoding="utf-8") as fh:
            emails = json.load(fh)
        out = []
        for e in emails:
            raw = _parse_kv_body(e.get("body", ""))
            # Preserve envelope + any structured fields alongside parsed body.
            raw.update({k: v for k, v in e.items() if k not in ("body",)})
            rid = e.get("record_id") or e.get("id")
            out.append(self._make(rid, SourceType.EMAIL, raw))
        return out

    def _read_pdfs(self) -> list[RecordInput]:
        pdf_dir = os.path.join(self._seed_dir, "pdf")
        if not os.path.isdir(pdf_dir):
            return []
        out = []
        for fname in sorted(os.listdir(pdf_dir)):
            fpath = os.path.join(pdf_dir, fname)
            text = None
            if fname.lower().endswith(".pdf"):
                text = self._extract_pdf_text(fpath)
            elif fname.lower().endswith(".txt"):
                with open(fpath, encoding="utf-8") as fh:
                    text = fh.read()
            if not text:
                continue
            # A PDF/scan may hold several records separated by a form-feed / blank line.
            blocks = [b for b in re.split(r"\n\s*\n|\f", text) if b.strip()]
            for block in blocks:
                raw = _parse_kv_body(block)
                if not raw:
                    continue
                rid = raw.get("record_id") or raw.get("id") or sha256_hex(block)[:12]
                raw.setdefault("source_document", fname)
                out.append(self._make(rid, SourceType.PDF, raw))
        return out

    @staticmethod
    def _extract_pdf_text(path: str) -> str | None:
        try:
            from pypdf import PdfReader  # lazy; optional dependency
        except ImportError:
            log.warning("pypdf not installed; cannot read %s", path)
            return None
        try:
            reader = PdfReader(path)
            # Join pages with a form-feed so page boundaries survive as record
            # separators (blank lines are not reliably preserved by extraction).
            return "\f".join(page.extract_text() or "" for page in reader.pages)
        except Exception as exc:  # pragma: no cover - defensive
            log.warning("failed to extract %s: %s", path, exc)
            return None
