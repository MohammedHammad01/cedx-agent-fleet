"""Base agent — shared contract + topology enforcement."""
from __future__ import annotations

from app.contracts.agents import AgentContract
from app.contracts.enums import AgentName


class BaseAgent:
    contract: AgentContract

    def can_call(self, other: AgentName) -> bool:
        return other in self.contract.allowed_downstream
