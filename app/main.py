"""FastAPI application — thin transport layer.

Routes contain NO business logic; they delegate to the pipeline runner and the
trace service. Startup prints the CASE amendment banner.
"""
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
    return (
        "\n"
        "==================================================\n"
        "  CEDX Tiny Agent Fleet\n"
        f"  CASE_ID: {s.case_id}\n"
        f"  Amendment: second approver = {s.second_approver_role}, "
        f"threshold = {s.compliance_threshold:.0f}\n"
        f"  LLM mode: {s.llm_mode} (provider={s.llm_provider})\n"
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
    out_paths: dict


@app.get("/health")
def health() -> dict:
    s = get_settings()
    return {"status": "ok", "case_id": s.case_id, "llm_mode": s.llm_mode}


@app.post("/runs", response_model=RunResponse)
def create_run() -> RunResponse:
    result = PipelineRunner().run()
    return RunResponse(run_id=result.run_id, summary=result.summary, out_paths=result.out_paths)


@app.get("/runs/{run_id}/trace")
def get_run_trace(run_id: str) -> dict:
    history = trace_service.run_history(run_id)
    if not history["events"]:
        raise HTTPException(status_code=404, detail="run not found")
    return history


@app.get("/records/{record_id}/trace")
def get_record_trace(record_id: str) -> dict:
    history = trace_service.record_history(record_id)
    if not history["events"]:
        raise HTTPException(status_code=404, detail="record not found")
    return history


@app.get("/transcripts/{transcript_id}")
def get_transcript(transcript_id: str) -> dict:
    txn = trace_service.transcript(transcript_id)
    if txn is None:
        raise HTTPException(status_code=404, detail="transcript not found")
    return txn
