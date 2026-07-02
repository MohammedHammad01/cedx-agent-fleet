"""Intake — parse feed.json + inbox/ (.eml + .pdf); persist every record.

Idempotent by (run, id, version). Nothing is processed only in memory: the raw
record is written first with a content hash for provenance.
"""
from __future__ import annotations

import json
import os
import re

from app.contracts.enums import SourceFormat
from app.contracts.records import RecordInput
from app.database.repositories import RawRecordRepository
from app.logging_config import get_logger
from app.services.audit_service import AuditService
from app.utils.hashing import audit_sha
from app.utils.ids import utcnow_iso

log = get_logger(__name__)

_KV = re.compile(r"^\s*([A-Za-z0-9 _-]{1,40}?)\s*[:=]\s*(.+?)\s*$")
_VER_IN_NAME = re.compile(r"_v(\d+)", re.IGNORECASE)


def parse_kv(text: str) -> dict:
    fields: dict = {}
    for line in text.splitlines():
        m = _KV.match(line)
        if m:
            fields[m.group(1).strip().lower().replace(" ", "_")] = m.group(2).strip()
    return fields


class IntakeService:
    def __init__(self, raw_repo: RawRecordRepository, audit: AuditService, run_id: str, seed_dir: str) -> None:
        self._raw = raw_repo
        self._audit = audit
        self._run_id = run_id
        self._seed_dir = seed_dir

    def ingest(self) -> list[RecordInput]:
        records = self._read_feed() + self._read_inbox()
        for rec in records:
            self._raw.upsert(self._run_id, rec)
            self._audit.event("intake", "intake.persisted", rec.id,
                              source_format=rec.source_format.value, version=rec.version,
                              source_version_hash=rec.source_version_hash)
        log.info("intake ingested %d records", len(records))
        return records

    # --- helpers --------------------------------------------------------- #
    def _make(self, rid: str, fmt: SourceFormat, raw: dict, version: int) -> RecordInput:
        return RecordInput(
            id=str(rid), source_format=fmt, version=int(version),
            source_version_hash=audit_sha(raw), raw=raw, ingested_at=utcnow_iso(),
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
            rid = r.get("id") or r.get("record_id")
            out.append(self._make(rid, SourceFormat.FEED, r, r.get("version", 1)))
        return out

    def _read_inbox(self) -> list[RecordInput]:
        inbox = os.path.join(self._seed_dir, "inbox")
        if not os.path.isdir(inbox):
            return []
        out = []
        for fname in sorted(os.listdir(inbox)):
            fpath = os.path.join(inbox, fname)
            low = fname.lower()
            if low.endswith(".eml"):
                raw = self._parse_eml(fpath)
                fmt = SourceFormat.EML
            elif low.endswith(".pdf"):
                raw = self._parse_pdf(fpath)
                fmt = SourceFormat.PDF
            else:
                continue
            if not raw:
                continue
            rid = raw.get("id") or raw.get("record_id")
            m = _VER_IN_NAME.search(fname)
            version = int(raw.get("version") or (m.group(1) if m else 1))
            raw.setdefault("source_file", fname)
            out.append(self._make(rid, fmt, raw, version))
        return out

    @staticmethod
    def _parse_eml(path: str) -> dict:
        with open(path, encoding="utf-8") as fh:
            content = fh.read()
        # Split RFC822 headers from the body; the work-request fields live in the body.
        parts = re.split(r"\r?\n\r?\n", content, maxsplit=1)
        body = parts[1] if len(parts) > 1 else content
        return parse_kv(body)

    @staticmethod
    def _parse_pdf(path: str) -> dict:
        try:
            from pypdf import PdfReader
        except ImportError:
            log.warning("pypdf not installed; cannot read %s", path)
            return {}
        try:
            reader = PdfReader(path)
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
            return parse_kv(text)
        except Exception as exc:  # pragma: no cover
            log.warning("failed to extract %s: %s", path, exc)
            return {}
