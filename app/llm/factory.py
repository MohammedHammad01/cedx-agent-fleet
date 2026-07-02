"""Build the concrete LLMClient from config.

REPLAY_LLM=true or no key -> deterministic offline brain (the gateway layers
transcript replay on top). REPLAY_LLM=false + LLM_API_KEY -> a real provider,
selected by LLM_MODEL. Swapping providers touches only config.
"""
from __future__ import annotations

from app.config import Settings
from app.llm.base import LLMClient
from app.llm.deterministic import DeterministicLLMClient
from app.logging_config import get_logger

log = get_logger(__name__)


def build_client(settings: Settings) -> LLMClient:
    if settings.replay_llm or not settings.llm_api_key:
        return DeterministicLLMClient()

    model = settings.llm_model.lower()
    key = settings.llm_api_key
    try:
        if model.startswith("gpt") or "openai" in model:
            from app.llm.providers import OpenAIClient
            return OpenAIClient(key)
        if model.startswith("claude"):
            from app.llm.providers import ClaudeClient
            return ClaudeClient(key)
        if model.startswith("gemini"):
            from app.llm.providers import GeminiClient
            return GeminiClient(key)
    except Exception as exc:  # pragma: no cover
        log.warning("failed to build real provider (%s); using deterministic", exc)
    return DeterministicLLMClient()
