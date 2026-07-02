"""Deterministic hashing helpers.

Source hashes give us idempotency (same input => same record identity) and let
the append-only audit prove nothing was mutated after the fact.
"""
from __future__ import annotations

import hashlib
import json
from typing import Any


def canonical_json(payload: Any) -> str:
    """Stable JSON serialisation (sorted keys, no whitespace drift)."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)


def sha256_hex(payload: Any) -> str:
    if not isinstance(payload, (str, bytes)):
        payload = canonical_json(payload)
    if isinstance(payload, str):
        payload = payload.encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


# --------------------------------------------------------------------------- #
# EXACT match of verify_audit.py's canon()/sha() — used for delivered_fields,
# transcript response hashes, and output_package_hash. Must not diverge.
# --------------------------------------------------------------------------- #
def audit_canon(obj: Any) -> bytes:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def audit_sha(obj: Any) -> str:
    return "sha256:" + hashlib.sha256(audit_canon(obj)).hexdigest()
