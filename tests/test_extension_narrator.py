"""Extension example test — the 4th (Narrator) agent, config-gated.

Proves the fourth agent slots into the fleet (topology + graph + audit) without
disturbing the core dispositions.
"""
from __future__ import annotations

from app.config import Settings, get_settings
from app.pipelines.runner import PipelineRunner
from app.services import trace_service


def test_narrator_runs_only_when_enabled():
    base = get_settings().model_dump()

    off = PipelineRunner(Settings(**{**base, "enable_narrator": False})).run(run_id="ext-off")
    on = PipelineRunner(Settings(**{**base, "enable_narrator": True})).run(run_id="ext-on")

    # Core behaviour is unchanged by the extension.
    assert off.summary["delivered"] == on.summary["delivered"]

    off_agents = {t["agent"] for t in trace_service.run_history("ext-off")["agent_traces"]}
    on_agents = {t["agent"] for t in trace_service.run_history("ext-on")["agent_traces"]}
    assert "narrator" not in off_agents
    assert "narrator" in on_agents

    # One narrative per delivered record.
    narratives = [e for e in trace_service.run_history("ext-on")["events"]
                  if e["action"] == "narrator.summarized"]
    assert len(narratives) == on.summary["delivered"]
