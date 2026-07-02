"""Detection service — generic, data-driven exception rules.

Every rule is computed from the record + a run-level statistical context; none
are keyed to specific ids or seed values, so they generalise to unseen data.
Agent-failure codes (HALLUCINATION / MALFORMED / LOOP / BUDGET) originate in the
Verifier and Orchestrator; this service owns the data-quality + security codes.
"""
from __future__ import annotations

import datetime as _dt
import statistics
from dataclasses import dataclass, field

from app.config import get_settings
from app.contracts.enums import ReasonCode
from app.contracts.records import NormalizedRecord, RecordInput
from app.utils.text import find_injection


@dataclass
class Finding:
    code: ReasonCode
    detail: str


@dataclass
class RunContext:
    """Run-level statistics needed by cross-record rules (outlier / superseded)."""

    amount_mean: float = 0.0
    amount_std: float = 0.0
    superseded_ids: set[str] = field(default_factory=set)

    @classmethod
    def build(cls, pairs: list[tuple[RecordInput, NormalizedRecord]]) -> "RunContext":
        amounts = [n.amount for _, n in pairs if n.amount is not None]
        mean = statistics.fmean(amounts) if amounts else 0.0
        std = statistics.pstdev(amounts) if len(amounts) > 1 else 0.0

        # Version supersession: group by a logical key, keep the max version.
        by_key: dict[str, int] = {}
        superseded: set[str] = set()
        explicit: set[str] = set()
        for raw_rec, norm in pairs:
            key = str(raw_rec.raw.get("doc_id") or norm.entity_name or raw_rec.record_id).lower()
            by_key[key] = max(by_key.get(key, 0), norm.version)
            sup = raw_rec.raw.get("supersedes")
            if sup:
                explicit.add(str(sup))
        for raw_rec, norm in pairs:
            key = str(raw_rec.raw.get("doc_id") or norm.entity_name or raw_rec.record_id).lower()
            if norm.version < by_key.get(key, norm.version):
                superseded.add(raw_rec.record_id)
        superseded |= explicit
        return cls(amount_mean=mean, amount_std=std, superseded_ids=superseded)


class DetectionService:
    def __init__(self) -> None:
        s = get_settings()
        self._stale_days = s.stale_after_days
        self._zscore = s.outlier_zscore

    def analyze(self, record: RecordInput, normalized: NormalizedRecord, ctx: RunContext) -> list[Finding]:
        findings: list[Finding] = []

        # MISSING_INPUT — a core field could not be sourced.
        missing = [k for k in ("entity_name", "amount") if getattr(normalized, k) is None]
        if missing:
            findings.append(Finding(ReasonCode.MISSING_INPUT, f"missing core fields: {missing}"))

        # STALE — issued too long ago.
        if normalized.issued_date:
            age = (_dt.date.today() - normalized.issued_date).days
            if age > self._stale_days:
                findings.append(Finding(ReasonCode.STALE, f"issued {age}d ago (> {self._stale_days})"))

        # OUTLIER — amount far from the run's distribution.
        if normalized.amount is not None and ctx.amount_std > 0:
            z = abs(normalized.amount - ctx.amount_mean) / ctx.amount_std
            if z > self._zscore:
                findings.append(Finding(ReasonCode.OUTLIER, f"amount z-score {z:.2f} > {self._zscore}"))

        # SCHEMA_DRIFT — unexpected source keys outside the known vocabulary.
        if normalized.unmapped_fields:
            findings.append(
                Finding(ReasonCode.SCHEMA_DRIFT, f"unknown source keys: {sorted(normalized.unmapped_fields)}")
            )

        # SUPERSEDED_VERSION — a newer version of this record exists.
        if record.record_id in ctx.superseded_ids:
            findings.append(Finding(ReasonCode.SUPERSEDED_VERSION, "a newer version supersedes this record"))

        # INJECTION_BLOCKED — prompt-injection signature in any source text.
        for key, value in record.raw.items():
            hit = find_injection(str(value))
            if hit:
                findings.append(Finding(ReasonCode.INJECTION_BLOCKED, f"injection in '{key}': {hit!r}"))
                break

        return findings
