"""Central configuration + the CASE_ID-derived amendment.

Env var names follow the kit's run contract exactly (SEED_DIR, REPLAY_LLM,
CASE_ID, PIPELINE_NOW, MAX_COST_USD_PER_RECORD, ...) so `docker compose up` and
the grader's env wiring work unchanged.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict

# Amendment role table (order is fixed by the task spec).
AMENDMENT_ROLES = ["risk_officer", "legal_counsel", "compliance", "finance_controller"]

# Valid work-request categories (used for the ambiguity / LOW_CONFIDENCE signal).
KNOWN_CATEGORIES = {"ONBOARDING", "RENEWAL", "REVIEW", "REPORT", "INTAKE"}

PIPELINE_VERSION = "1.0.0"


@dataclass(frozen=True)
class Amendment:
    role: str
    threshold: float


def derive_amendment(case_id: str) -> Amendment:
    """H = sha256(CASE_ID); role = ROLES[int(H[0],16)%4]; T = 10000 + (int(H[1:3],16)%50)*1000."""
    h = hashlib.sha256(case_id.encode("utf-8")).hexdigest()
    role = AMENDMENT_ROLES[int(h[0], 16) % 4]
    threshold = 10000 + (int(h[1:3], 16) % 50) * 1000
    return Amendment(role=role, threshold=float(threshold))


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # --- Run contract (kit env names) ---------------------------------------
    case_id: str = "CEDX-966BBB"
    seed_dir: str = "seed"
    replay_llm: bool = True
    pipeline_now: str = "2026-06-26"

    # --- LLM (real path) -----------------------------------------------------
    llm_api_key: str | None = None
    llm_model: str = "gpt-4o-mini"
    llm_base_url: str | None = None
    # Router tiers for the replay/offline path.
    cheap_model: str = "gpt-4o-mini"
    strong_model: str = "gpt-4o"

    # --- Budgets -------------------------------------------------------------
    max_cost_usd_per_record: float = 0.05
    max_steps_per_record: int = 6

    # --- Storage -------------------------------------------------------------
    database_url: str = "sqlite:///./cedx.db"
    out_dir: str = "out"
    transcript_dir: str = "transcripts"

    # --- Detection thresholds ------------------------------------------------
    # Robust (MAD-based) outlier cutoff — modified z-score, generalizes to any scale.
    outlier_mad_threshold: float = 3.5

    # --- Extension example (4th agent) --------------------------------------
    enable_narrator: bool = False

    @property
    def amendment(self) -> Amendment:
        return derive_amendment(self.case_id)

    @property
    def pipeline_version(self) -> str:
        return PIPELINE_VERSION


@lru_cache
def get_settings() -> Settings:
    return Settings()
