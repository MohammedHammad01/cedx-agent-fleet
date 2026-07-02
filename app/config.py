"""Central configuration.

All tunables live here so behaviour is auditable and there are no magic numbers
scattered across the codebase. Values can be overridden via environment variables
(see ``.env.example``) which keeps the container 12-factor friendly.
"""
from __future__ import annotations

import os
from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

# --------------------------------------------------------------------------- #
# CASE amendment — injected at scope-lock. Referenced by the approval service,
# the startup banner, the audit bundle and the delivery package.
# --------------------------------------------------------------------------- #
CASE_ID = "CEDX-966BBB"
SECOND_APPROVER_ROLE = "compliance"
COMPLIANCE_THRESHOLD = 52000.0


class Settings(BaseSettings):
    """Runtime settings, hydrated from env with safe defaults for offline runs."""

    model_config = SettingsConfigDict(env_prefix="CEDX_", env_file=".env", extra="ignore")

    # --- Identity / amendment ------------------------------------------------
    case_id: str = CASE_ID
    second_approver_role: str = SECOND_APPROVER_ROLE
    compliance_threshold: float = COMPLIANCE_THRESHOLD

    # --- Storage -------------------------------------------------------------
    database_url: str = "sqlite:///./cedx.db"
    out_dir: str = "./out"
    transcript_dir: str = "./transcripts"
    seed_dir: str = "./seed"

    # --- LLM -----------------------------------------------------------------
    # Provider for real calls: gemini | openai | claude
    llm_provider: str = "gemini"
    # Execution mode: deterministic (offline, default) | live | replay | record
    llm_mode: str = "deterministic"
    cheap_model: str = "gemini-1.5-flash"
    expensive_model: str = "gemini-1.5-pro"
    gemini_api_key: str | None = None
    openai_api_key: str | None = None
    anthropic_api_key: str | None = None

    # --- Budgets / routing ---------------------------------------------------
    # USD budget for a single pipeline run. Exceeding it trips BUDGET_EXCEEDED.
    run_budget_usd: float = 1.00
    max_worker_retries: int = 2
    # Above this retry count the orchestrator raises AGENT_LOOP.
    max_agent_loops: int = 4

    # --- Detection thresholds ------------------------------------------------
    stale_after_days: int = 90
    low_confidence_threshold: float = 0.7
    # Records whose amount z-score exceeds this are flagged OUTLIER.
    outlier_zscore: float = 2.5
    schema_version: str = "v1"

    # --- Extensions ----------------------------------------------------------
    # Fourth-agent example (see EXTENSION_EXAMPLE.md). Off by default so the
    # core pipeline behaviour is unchanged unless explicitly enabled.
    enable_narrator: bool = False

    @property
    def out_path(self) -> str:
        os.makedirs(self.out_dir, exist_ok=True)
        return self.out_dir

    @property
    def transcript_path(self) -> str:
        os.makedirs(self.transcript_dir, exist_ok=True)
        return self.transcript_dir


@lru_cache
def get_settings() -> Settings:
    """Cached singleton so every module shares one config instance."""
    return Settings()
