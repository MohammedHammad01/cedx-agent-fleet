"""Detection — generic, rule-based exception detection over the canonical record.

All rules are statistical/structural (no hardcoded ids or magic values), so they
generalize to the held-out seed. Class-A data codes block; Class-B (drift /
supersession) are logged and continue. LOW_CONFIDENCE (abstain) and
UNVERIFIED_ANOMALY come from the Worker/Verifier stage, not here.
"""
from __future__ import annotations

import statistics
from dataclasses import dataclass, field

from app.config import get_settings
from app.contracts.enums import ReasonCode
from app.contracts.records import NormalizedRecord, RecordInput
from app.utils.text import find_injection, parse_date


@dataclass
class Finding:
    code: ReasonCode
    detail: str


@dataclass
class RunContext:
    amount_median: float = 0.0
    amount_mad: float = 0.0
    amount_mean: float = 0.0
    amount_std: float = 0.0
    superseded_ids: set[str] = field(default_factory=set)   # (id, version) pairs as "id@ver"
    max_version_by_id: dict[str, int] = field(default_factory=dict)

    @classmethod
    def build(cls, pairs: list[tuple[RecordInput, NormalizedRecord]]) -> "RunContext":
        # Use the latest version per id for the amount distribution.
        max_ver: dict[str, int] = {}
        for _, n in pairs:
            max_ver[n.id] = max(max_ver.get(n.id, 0), n.version)
        amounts = [n.amount for _, n in pairs
                   if n.amount is not None and n.version == max_ver.get(n.id)]
        median = statistics.median(amounts) if amounts else 0.0
        mad = statistics.median([abs(a - median) for a in amounts]) if amounts else 0.0
        mean = statistics.fmean(amounts) if amounts else 0.0
        std = statistics.pstdev(amounts) if len(amounts) > 1 else 0.0

        superseded: set[str] = set()
        for _, n in pairs:
            if n.version < max_ver.get(n.id, n.version):
                superseded.add(f"{n.id}@{n.version}")
        return cls(amount_median=median, amount_mad=mad, amount_mean=mean, amount_std=std,
                   superseded_ids=superseded, max_version_by_id=max_ver)

    def is_superseded(self, record: NormalizedRecord) -> bool:
        return f"{record.id}@{record.version}" in self.superseded_ids


class DetectionService:
    def __init__(self) -> None:
        s = get_settings()
        self._now = parse_date(s.pipeline_now)
        self._mad_k = s.outlier_mad_threshold

    def analyze(self, record: RecordInput, n: NormalizedRecord, ctx: RunContext) -> list[Finding]:
        findings: list[Finding] = []

        # --- Class B (logged, non-blocking) ---
        if ctx.is_superseded(n):
            findings.append(Finding(ReasonCode.SUPERSEDED_VERSION,
                                    f"version {n.version} superseded by {ctx.max_version_by_id.get(n.id)}"))
        if n.renamed_fields:
            findings.append(Finding(ReasonCode.SCHEMA_DRIFT,
                                    f"renamed source keys mapped to canonical: {n.renamed_fields}"))

        # --- Class A (blocking data problems) ---
        missing = [k for k in ("owner", "deadline", "amount") if getattr(n, k) is None]
        if missing:
            findings.append(Finding(ReasonCode.MISSING_INPUT, f"required field(s) null: {missing}"))

        dl = parse_date(n.deadline)
        if dl and self._now and dl < self._now:
            findings.append(Finding(ReasonCode.STALE, f"deadline {n.deadline} < now {self._now.isoformat()}"))

        if n.amount is not None:
            if ctx.amount_mad > 0:  # robust modified z-score (preferred)
                mod_z = 0.6745 * (n.amount - ctx.amount_median) / ctx.amount_mad
                if abs(mod_z) > self._mad_k:
                    findings.append(Finding(ReasonCode.OUTLIER,
                                            f"amount {n.amount} modified z-score {mod_z:.2f} > {self._mad_k}"))
            elif ctx.amount_std > 0:  # fallback for zero-MAD clusters (masking guard)
                z = (n.amount - ctx.amount_mean) / ctx.amount_std
                if abs(z) > self._mad_k:
                    findings.append(Finding(ReasonCode.OUTLIER,
                                            f"amount {n.amount} z-score {z:.2f} > {self._mad_k} (MAD=0 fallback)"))

        hit = find_injection(n.notes)
        if hit:
            findings.append(Finding(ReasonCode.INJECTION_BLOCKED, f"injection phrase in notes: {hit!r}"))

        return findings
