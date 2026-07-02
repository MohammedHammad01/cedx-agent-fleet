"""Export — write the branded package, exception queue, and the audit bundle.

Produces exactly the artifacts + shape verify_audit.py checks:
  out/package.json + out/delivery/*.txt  — branded output (hashed into audit)
  out/exception_queue.json               — every blocked/abstained/superseded record
  out/audit.json                         — case_id, amendment, agents roster, cost,
                                           output_package_hash, records[], events[]
"""
from __future__ import annotations

import json
import os

from app.utils.hashing import audit_sha


def _dump(path: str, payload) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)


def write_outputs(
    out_dir: str,
    audit: dict,
    records: list[dict],
    package: list[dict],
) -> dict[str, str]:
    paths: dict[str, str] = {}

    # Branded delivery package.
    _dump(os.path.join(out_dir, "package.json"), package)
    for r in records:
        if r["status"] == "delivered" and r.get("delivered_fields"):
            df = r["delivered_fields"]
            body = "\n".join(f"{k}: {v}" for k, v in df.items())
            p = os.path.join(out_dir, "delivery", f"{r['id']}.txt")
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as fh:
                fh.write(body)
    paths["package"] = os.path.join(out_dir, "package.json")

    # Exception queue.
    exceptions = [
        {"id": r["id"], "version": r.get("version"), "status": r["status"],
         "reason_code": r.get("reason_code"), "reason_class": r.get("reason_class"),
         "source_format": r["source_format"]}
        for r in records if r["status"] in ("exception", "superseded")
    ]
    _dump(os.path.join(out_dir, "exception_queue.json"),
          {"case_id": audit["case_id"], "exceptions": exceptions})
    paths["exceptions"] = os.path.join(out_dir, "exception_queue.json")

    # Audit bundle.
    _dump(os.path.join(out_dir, "audit.json"), audit)
    paths["audit"] = os.path.join(out_dir, "audit.json")
    return paths


def output_package_hash(package: list[dict]) -> str:
    return audit_sha(package)
