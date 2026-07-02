"""Builds the concrete :class:`LLMClient` from config.

``deterministic`` mode (default) never touches the network. ``live`` builds the
configured provider. ``replay`` / ``record`` reuse the deterministic client for
generation but the :class:`LLMGateway` layers transcript replay on top.
"""
from __future__ import annotations

from app.config import Settings
from app.llm.base import LLMClient
from app.llm.deterministic import DeterministicLLMClient
from app.logging_config import get_logger

log = get_logger(__name__)


def build_client(settings: Settings) -> LLMClient:
    if settings.llm_mode in ("deterministic", "replay", "record"):
        return DeterministicLLMClient()

    if settings.llm_mode == "live":
        provider = settings.llm_provider
        if provider == "gemini" and settings.gemini_api_key:
            from app.llm.providers import GeminiClient

            return GeminiClient(settings.gemini_api_key)
        if provider == "openai" and settings.openai_api_key:
            from app.llm.providers import OpenAIClient

            return OpenAIClient(settings.openai_api_key)
        if provider == "claude" and settings.anthropic_api_key:
            from app.llm.providers import ClaudeClient

            return ClaudeClient(settings.anthropic_api_key)
        log.warning("live mode requested but no API key for provider=%s; falling back to deterministic", provider)

    return DeterministicLLMClient()
