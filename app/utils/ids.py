"""ID + clock helpers.

Centralised so tests can monkeypatch the clock and so replay runs stay
deterministic. ``new_id`` is a monotonic-ish unique id without external deps.
"""
from __future__ import annotations

import datetime as _dt
import itertools
import uuid

_counter = itertools.count(1)


def new_id(prefix: str = "id") -> str:
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def seq() -> int:
    """Monotonic sequence — used for append-only audit ordering."""
    return next(_counter)


def utcnow() -> _dt.datetime:
    return _dt.datetime.now(_dt.timezone.utc)


def utcnow_iso() -> str:
    return utcnow().isoformat()
