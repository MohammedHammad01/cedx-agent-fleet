"""LLM gateway — the single choke point every agent calls the model through.

Responsibilities (kept out of the agents themselves):
  * transcript persistence: request, response, both hashes, agent, model, prompt version
  * replay: in ``replay`` mode a matching prior transcript is returned verbatim
  * cost + latency accounting
This is what makes every LLM call observable and reproducible.
"""
from __future__ import annotations

import time
from dataclasses import dataclass

from app.config import Settings
from app.database.repositories import TranscriptRepository
from app.llm.base import LLMClient, LLMRequest, LLMResponse, compute_cost
from app.logging_config import get_logger
from app.utils.hashing import canonical_json, sha256_hex
from app.utils.ids import new_id

log = get_logger(__name__)


@dataclass
class CallResult:
    response: LLMResponse
    transcript_id: str
    cost_usd: float
    latency_ms: float
    replayed: bool


class LLMGateway:
    def __init__(self, client: LLMClient, settings: Settings, transcripts: TranscriptRepository, run_id: str) -> None:
        self._client = client
        self._settings = settings
        self._transcripts = transcripts
        self._run_id = run_id

    def _request_hash(self, request: LLMRequest, model: str, agent: str) -> str:
        return sha256_hex(
            {
                "agent": agent,
                "task": request.task,
                "prompt_version": request.prompt_version,
                "model": model,
                "system": request.system,
                "payload": request.payload,
            }
        )

    def invoke(self, request: LLMRequest, model: str, agent: str) -> CallResult:
        req_hash = self._request_hash(request, model, agent)

        # Replay: return the previously recorded response for an identical request.
        if self._settings.llm_mode == "replay":
            prior = self._transcripts.find_by_request_hash(req_hash)
            if prior is None:
                raise RuntimeError(f"replay miss: no transcript for request hash {req_hash[:12]}")
            resp = LLMResponse(**prior.response)
            log.info("replayed transcript=%s agent=%s model=%s", prior.transcript_id, agent, model)
            return CallResult(resp, prior.transcript_id, 0.0, 0.0, replayed=True)

        # Otherwise call the model and record the transcript.
        start = time.perf_counter()
        resp = self._client.complete(request, model)
        latency_ms = round((time.perf_counter() - start) * 1000, 3)
        cost = compute_cost(model, resp.tokens_in, resp.tokens_out)

        transcript_id = new_id("txn")
        response_dict = resp.model_dump()
        self._transcripts.save(
            transcript_id=transcript_id,
            run_id=self._run_id,
            agent=agent,
            model=model,
            prompt_version=request.prompt_version,
            request_hash=req_hash,
            response_hash=sha256_hex(canonical_json(response_dict)),
            request=request.model_dump(),
            response=response_dict,
        )
        return CallResult(resp, transcript_id, cost, latency_ms, replayed=False)
