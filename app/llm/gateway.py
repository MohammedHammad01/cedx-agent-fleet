"""LLM gateway — the single choke point every agent's model call goes through.

Responsibilities:
  * transcript persistence to ``transcripts/<response_hash>.json`` in the exact
    shape verify_audit.py checks: {agent, model, prompt_version, request, response,
    response_hash, delivered_fields_hash, tokens_*}
  * REPLAY_LLM=true: match by request key and return the committed response
    verbatim (only the model call is replaced; everything else runs live)
  * cost + latency accounting

Determinism note: the replay match key excludes the model, so replay does not
depend on the router picking the identical tier — the committed transcript's model
is authoritative on replay.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import dataclass

from app.config import Settings
from app.database.repositories import TranscriptRepository
from app.llm.base import LLMClient, LLMRequest, LLMResponse, compute_cost
from app.logging_config import get_logger
from app.utils.hashing import audit_canon, audit_sha

log = get_logger(__name__)


@dataclass
class CallResult:
    response: LLMResponse
    transcript_hash: str
    delivered_fields_hash: str | None
    cost_usd: float
    latency_ms: float
    replayed: bool


class LLMGateway:
    def __init__(self, client: LLMClient, settings: Settings, transcripts: TranscriptRepository, run_id: str) -> None:
        self._client = client
        self._settings = settings
        self._transcripts = transcripts
        self._run_id = run_id
        self._dir = settings.transcript_dir
        os.makedirs(self._dir, exist_ok=True)
        self._replay_index: dict[str, dict] = {}
        if settings.replay_llm:
            self._load_replay_index()

    def _load_replay_index(self) -> None:
        for fn in os.listdir(self._dir):
            if not fn.endswith(".json"):
                continue
            try:
                with open(os.path.join(self._dir, fn), encoding="utf-8") as fh:
                    t = json.load(fh)
                self._replay_index[audit_sha(t["request"])] = t
            except Exception:  # pragma: no cover
                continue
        log.info("replay index loaded: %d transcripts", len(self._replay_index))

    @staticmethod
    def _request_key(request: LLMRequest, agent: str) -> dict:
        # Model intentionally excluded — see module docstring.
        return {"agent": agent, "task": request.task,
                "prompt_version": request.prompt_version, "payload": request.payload}

    def invoke(self, request: LLMRequest, model: str, agent: str) -> CallResult:
        key = audit_sha(self._request_key(request, agent))

        if self._settings.replay_llm:
            t = self._replay_index.get(key)
            if t is None:
                raise RuntimeError(f"replay miss: no committed transcript for {agent}/{request.task}")
            resp = LLMResponse(
                content=t["response"], raw_text=audit_canon(t["response"]).decode("utf-8"),
                model=t.get("model", model), tokens_in=t.get("tokens_in", 0), tokens_out=t.get("tokens_out", 0),
            )
            cost = compute_cost(resp.model, resp.tokens_in, resp.tokens_out)
            return CallResult(resp, t["response_hash"], t.get("delivered_fields_hash"), cost, 0.0, replayed=True)

        # Record path: call the model, persist a committed transcript.
        start = time.perf_counter()
        resp = self._client.complete(request, model)
        latency_ms = round((time.perf_counter() - start) * 1000, 3)

        response_hash = audit_sha(resp.content)
        df = resp.content.get("delivered_fields") if isinstance(resp.content, dict) else None
        df_hash = audit_sha(df) if df is not None else None
        transcript = {
            "agent": agent,
            "model": model,
            "prompt_version": request.prompt_version,
            "request": self._request_key(request, agent),
            "response": resp.content,
            "response_hash": response_hash,
            "delivered_fields_hash": df_hash,
            "tokens_in": resp.tokens_in,
            "tokens_out": resp.tokens_out,
        }
        stem = response_hash.split(":")[-1]
        with open(os.path.join(self._dir, f"{stem}.json"), "w", encoding="utf-8") as fh:
            json.dump(transcript, fh, indent=2, ensure_ascii=False)
        self._replay_index[key] = transcript  # so a second call in the same run replays

        try:
            self._transcripts.save(
                transcript_id=stem, run_id=self._run_id, agent=agent, model=model,
                prompt_version=request.prompt_version, request_hash=key,
                response_hash=response_hash, request=transcript["request"], response=resp.content,
            )
        except Exception:  # pragma: no cover - DB is secondary to the committed file
            pass

        cost = compute_cost(model, resp.tokens_in, resp.tokens_out)
        return CallResult(resp, response_hash, df_hash, cost, latency_ms, replayed=False)
