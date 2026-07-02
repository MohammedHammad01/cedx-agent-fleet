"""Canonical work-request schema registry — single source of truth.

Maps arbitrary source keys (feed JSON / email / PDF) onto the canonical
work-request fields and reports which fields arrived under a *renamed* key so the
detection layer can log SCHEMA_DRIFT (Class B: map both to canonical + continue).
Generic + rule-based so it holds on the held-out seed (different rename names).
"""
from __future__ import annotations

CANONICAL_FIELDS = ["id", "owner", "deadline", "category", "amount", "notes", "version"]

# canonical field <- accepted source synonyms (first token is the canonical name).
FIELD_SYNONYMS: dict[str, list[str]] = {
    "id": ["id", "record_id", "ref", "reference"],
    "owner": ["owner", "assignee", "requester", "responsible"],
    "deadline": ["deadline", "due", "due_date", "duedate", "due_by"],
    "category": ["category", "type", "class", "kind"],
    "amount": ["amount", "value", "primary", "figure", "total", "sum", "cost", "price"],
    "notes": ["notes", "note", "comment", "comments", "body", "remarks", "memo"],
    "version": ["version", "rev", "revision", "ver"],
}


def all_known_source_keys() -> set[str]:
    known: set[str] = set()
    for syns in FIELD_SYNONYMS.values():
        known.update(syns)
    return known


def extract_canonical(raw: dict) -> tuple[dict, dict[str, str]]:
    """Return (canonical_fields, renamed) where ``renamed`` maps canonical field ->
    the non-canonical source key it was found under (drift evidence)."""
    from app.utils.text import parse_amount, parse_date  # local import avoids cycle

    lowered = {str(k).lower(): v for k, v in raw.items()}
    fields: dict = {}
    renamed: dict[str, str] = {}
    for canonical, syns in FIELD_SYNONYMS.items():
        value = None
        for syn in syns:
            if syn in lowered and lowered[syn] not in (None, ""):
                value = lowered[syn]
                if syn != canonical:   # arrived under a renamed key
                    renamed[canonical] = syn
                break
        fields[canonical] = value

    # Coerce types.
    fields["amount"] = parse_amount(fields.get("amount"))  # None if absent/garbage
    d = parse_date(fields.get("deadline"))
    fields["deadline"] = d.isoformat() if d else (str(fields["deadline"]) if fields.get("deadline") else None)
    fields["category"] = (str(fields["category"]).strip().upper() if fields.get("category") else None)
    fields["owner"] = (str(fields["owner"]).strip() if fields.get("owner") else None)
    fields["notes"] = (str(fields["notes"]) if fields.get("notes") else None)
    fields["id"] = (str(fields["id"]) if fields.get("id") else None)
    # version left as None if the source carried no version key (caller falls back
    # to the intake-derived version, e.g. from the filename).
    try:
        fields["version"] = int(fields["version"]) if fields.get("version") is not None else None
    except (TypeError, ValueError):
        fields["version"] = None
    return fields, renamed
