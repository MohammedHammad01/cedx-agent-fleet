"""LLM abstraction — the contract every provider implements.

Requests and responses are structured so the fleet never string-parses free
text in the hot path. Cost + token accounting live here so the router and the
budget enforcement have a single source of truth.
"""
from __future__ import annotations

import abc
from typing import Any

from pydantic import BaseModel, Field


class LLMRequest(BaseModel):
    """A structured, provider-agnostic request."""

    task: str            # e.g. "worker.normalize", "verifier.verify"
    prompt_version: str
    system: str
    payload: dict[str, Any] = Field(default_factory=dict)


class LLMResponse(BaseModel):
    """A structured, provider-agnostic response."""

    content: dict[str, Any]
    raw_text: str
    model: str
    tokens_in: int
    tokens_out: int


# Per-1K-token USD pricing (illustrative; centralised so cost is auditable).
MODEL_PRICING: dict[str, tuple[float, float]] = {
    # model: (input_per_1k, output_per_1k) — cheap tier first
    "gpt-4o-mini": (0.00015, 0.00060),
    "claude-3-5-haiku": (0.00080, 0.00400),
    "gemini-1.5-flash": (0.00035, 0.00105),
    # strong tier
    "gpt-4o": (0.00250, 0.01000),
    "claude-3-5-sonnet": (0.00300, 0.01500),
    "gemini-1.5-pro": (0.00350, 0.01050),
    "deterministic": (0.0, 0.0),
}


def estimate_tokens(text: str) -> int:
    """Rough token estimate (~4 chars/token). Good enough for budget accounting."""
    return max(1, len(text) // 4)


def compute_cost(model: str, tokens_in: int, tokens_out: int) -> float:
    price_in, price_out = MODEL_PRICING.get(model, (0.001, 0.002))
    return round(tokens_in / 1000 * price_in + tokens_out / 1000 * price_out, 8)


class LLMClient(abc.ABC):
    """Every provider (deterministic, gemini, openai, claude) implements this."""

    name: str = "base"

    @abc.abstractmethod
    def complete(self, request: LLMRequest, model: str) -> LLMResponse:
        ...
