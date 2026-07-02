"""FastAPI app — thin transport layer (no business logic in routes)."""
from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from app.config import get_settings
from app.database.engine import init_db
from app.logging_config import get_logger
from app.pipelines.runner import PipelineRunner
from app.services import trace_service

log = get_logger(__name__)


def startup_banner() -> str:
    s = get_settings()
    amd = s.amendment
    return (
        "\n==================================================\n"
        "  CEDX Tiny Agent Fleet\n"
        f"  CASE_ID: {s.case_id}\n"
        f"  AMENDMENT: role={amd.role} threshold={amd.threshold:.0f}\n"
        f"  REPLAY_LLM={s.replay_llm}  SEED_DIR={s.seed_dir}  PIPELINE_NOW={s.pipeline_now}\n"
        "==================================================\n"
    )


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    print(startup_banner())
    yield


app = FastAPI(title="CEDX Tiny Agent Fleet", version="1.0.0", lifespan=lifespan)


class RunResponse(BaseModel):
    run_id: str
    summary: dict


@app.get("/health")
def health() -> dict:
    s = get_settings()
    amd = s.amendment
    return {"status": "ok", "case_id": s.case_id, "replay_llm": s.replay_llm,
            "amendment": {"role": amd.role, "threshold": amd.threshold}}


@app.post("/runs", response_model=RunResponse)
def create_run() -> RunResponse:
    result = PipelineRunner().run()
    return RunResponse(run_id=result.run_id, summary=result.summary)


@app.get("/records/{record_id}/trace")
def get_record_trace(record_id: str) -> dict:
    t = trace_service.record_trace(record_id)
    if t is None:
        raise HTTPException(status_code=404, detail="record not found")
    return t
