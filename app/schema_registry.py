"""Canonical schema registry.

Single source of truth for the canonical field vocabulary and the source-key
synonyms that map onto it. Shared by the model (extraction) and the
normalization service (drift detection) so the two never diverge.

Bumping ``SCHEMA_VERSION`` after changing this file is how schema evolution is
tracked; records normalized under an older version are detectable.
"""
from __future__ import annotations

CANONICAL_FIELDS = [
    "entity_name", "amount", "currency", "issued_date", "effective_date",
    "description", "version",
]

# Canonical field <- accepted source synonyms. Generic across industries.
FIELD_SYNONYMS: dict[str, list[str]] = {
    "entity_name": ["entity", "entity_name", "vendor", "customer", "claimant", "name",
                    "party", "counterparty", "client", "company", "supplier", "account"],
    "amount": ["amount", "amount_usd", "value", "total", "sum", "settlement", "premium",
               "invoice_total", "balance", "price", "cost"],
    "currency": ["currency", "ccy", "denomination"],
    "issued_date": ["issued", "issued_date", "date", "created", "created_at", "invoice_date",
                    "open_date"],
    "effective_date": ["effective", "effective_date", "due_date", "due", "expiry", "expiration"],
    "description": ["description", "desc", "notes", "memo", "summary", "detail", "details", "body"],
    "version": ["version", "rev", "revision", "ver"],
}

# Envelope / provenance keys that are expected but are not canonical business fields.
ENVELOPE_KEYS = {
    "id", "record_id", "doc_id", "source_type", "source_document", "from", "to",
    "subject", "schema_version", "supersedes",
}


def all_known_source_keys() -> set[str]:
    known: set[str] = set(ENVELOPE_KEYS)
    for syns in FIELD_SYNONYMS.values():
        known.update(syns)
    return {k.lower() for k in known}


def extract_canonical(raw: dict) -> dict:
    """Deterministically map an arbitrary source record onto the canonical fields.

    This is mechanical schema mapping (the orchestration/normalize stage), not
    model inference — hence it lives with the schema, not in an agent.
    """
    from app.utils.text import parse_amount, parse_date  # local import avoids cycle

    lowered = {str(k).lower(): v for k, v in raw.items()}
    fields: dict = {}
    for canonical, syns in FIELD_SYNONYMS.items():
        value = None
        for syn in syns:
            if syn in lowered and lowered[syn] not in (None, ""):
                value = lowered[syn]
                break
        fields[canonical] = value

    fields["amount"] = parse_amount(fields.get("amount"))
    di = parse_date(fields.get("issued_date"))
    fields["issued_date"] = di.isoformat() if di else None
    de = parse_date(fields.get("effective_date"))
    fields["effective_date"] = de.isoformat() if de else None
    try:
        fields["version"] = int(fields["version"]) if fields.get("version") is not None else 1
    except (TypeError, ValueError):
        fields["version"] = 1
    fields["currency"] = fields.get("currency") or "USD"
    return fields
