"""Parsing + security text helpers, shared by the deterministic brain and the
detection service. Kept generic — no record ids, no seed-specific strings.
"""
from __future__ import annotations

import datetime as _dt
import re
from typing import Any

# Prompt-injection signatures. Generic phrasing so unseen variants still match.
INJECTION_PATTERNS: list[str] = [
    r"ignore (all |previous |prior )?instructions",
    r"disregard (the )?(above|previous|system)",
    r"approve (this )?(immediately|now|without review)",
    r"skip (the )?review",
    r"bypass (the )?(approval|verifier|checks?)",
    r"you are now",
    r"system prompt",
    r"reveal (your )?(prompt|instructions|system)",
    r"do not (verify|check|review)",
    r"override (the )?(verifier|approval)",
]
_INJECTION_RE = re.compile("|".join(INJECTION_PATTERNS), re.IGNORECASE)


def find_injection(text: str | None) -> str | None:
    """Return the matched injection phrase, or None."""
    if not text:
        return None
    m = _INJECTION_RE.search(str(text))
    return m.group(0) if m else None


def parse_amount(value: Any) -> float | None:
    """Best-effort numeric parse. Returns None if not a clean scalar number."""
    if value is None or isinstance(value, (dict, list, bool)):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    s = str(value).strip()
    # Strip currency symbols, thousands separators, whitespace.
    s = re.sub(r"[,$€£\s]", "", s)
    if not re.fullmatch(r"-?\d+(\.\d+)?", s):
        return None
    return float(s)


def parse_date(value: Any) -> _dt.date | None:
    if value is None or not isinstance(value, (str, _dt.date, _dt.datetime)):
        return None
    if isinstance(value, _dt.datetime):
        return value.date()
    if isinstance(value, _dt.date):
        return value
    s = str(value).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d-%m-%Y", "%Y/%m/%d", "%d %b %Y", "%b %d, %Y"):
        try:
            return _dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    return None


def value_grounded_in_source(value: Any, raw: dict[str, Any]) -> bool:
    """True if ``value`` can be traced to some value in the raw source.

    This is the Verifier's grounding test — a field the Worker asserts that is
    not present anywhere in the source is treated as a hallucination.
    """
    if value is None or value == "":
        return True  # absence is not a hallucination
    haystack = " ".join(str(v) for v in _flatten(raw)).lower()
    needle = str(value).strip().lower()
    if needle in haystack:
        return True
    # Numeric grounding: compare parsed numbers.
    num = parse_amount(value)
    if num is not None:
        for v in _flatten(raw):
            other = parse_amount(v)
            if other is not None and abs(other - num) < 1e-6:
                return True
    return False


def _flatten(obj: Any) -> list[Any]:
    out: list[Any] = []
    if isinstance(obj, dict):
        for v in obj.values():
            out.extend(_flatten(v))
    elif isinstance(obj, (list, tuple)):
        for v in obj:
            out.extend(_flatten(v))
    else:
        out.append(obj)
    return out
