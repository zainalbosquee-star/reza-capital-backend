import os
from datetime import datetime, timezone
from typing import Optional

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

APP_VERSION = "0.2.0"

app = FastAPI(
    title="REZA CAPITAL Command Center API",
    version=APP_VERSION,
    description=(
        "Read-only prototype backend. No broker connection, no live prices, "
        "no AI provider, and no trade execution."
    ),
)

allowed_origins = [
    item.strip()
    for item in os.getenv("ALLOWED_ORIGINS", "*").split(",")
    if item.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins or ["*"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

TEAM = [
    {"id": "RC-01", "name": "Adrian Wijaya", "role": "Director of Research & Strategy"},
    {"id": "RC-02", "name": "Nathan Pratama", "role": "Senior Technical Analyst"},
    {"id": "RC-03", "name": "Clara Mahendra", "role": "Senior Macro & News Analyst"},
    {"id": "RC-04", "name": "Daniel Kusuma", "role": "Senior USD & Treasury Yield Analyst"},
    {"id": "RC-05", "name": "Marcus Santoso", "role": "Chief Risk Manager"},
    {"id": "RC-06", "name": "Sofia Anindya", "role": "Executive Trading Assistant"},
]

class TaskRequest(BaseModel):
    employee_id: str = Field(min_length=5, max_length=5)
    instruction: str = Field(min_length=1, max_length=5000)

class ManualObservation(BaseModel):
    symbol: str = Field(default="XAUUSD", max_length=20)
    timeframe: str = Field(default="M15", max_length=10)
    observed_at: Optional[str] = Field(default=None, max_length=80)
    notes: str = Field(min_length=1, max_length=5000)

@app.get("/")
def root():
    return {
        "app": "REZA CAPITAL Command Center",
        "status": "online",
        "version": APP_VERSION,
        "mode": "free_cloud_prototype",
        "notice": "No live broker data or AI model is connected.",
    }

@app.get("/health")
@app.get("/healthz")
def health():
    return {
        "status": "ok",
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }

@app.get("/api/status")
def status():
    return {
        "backend": "online",
        "deployment_mode": "free_cloud_prototype",
        "broker_connection": "not_connected",
        "live_market_data": False,
        "ai_provider_connected": False,
        "manual_observation_endpoint": True,
        "trading_execution": False,
        "notice": (
            "This backend only supports basic status, team listing, task preview, "
            "and manual observation submission. It does not place, modify, or close trades."
        ),
    }

@app.get("/api/team")
def team():
    return {"employees": TEAM}

@app.post("/api/task-preview")
def task_preview(task: TaskRequest):
    employee = next((person for person in TEAM if person["id"] == task.employee_id), None)
    if employee is None:
        return {"ok": False, "error": "Unknown employee ID"}
    return {
        "ok": True,
        "mode": "preview_only",
        "employee": employee,
        "instruction": task.instruction,
        "notice": "This is only a task preview. No AI model is called.",
    }

@app.post("/api/market/manual-observation")
def manual_observation(observation: ManualObservation):
    return {
        "ok": True,
        "mode": "manual_input_acknowledgement",
        "symbol": observation.symbol,
        "timeframe": observation.timeframe,
        "observed_at": observation.observed_at,
        "notes_received": True,
        "notice": (
            "Observation acknowledged only; it is not saved permanently, "
            "verified against live prices, or analyzed by an AI model."
        ),
    }
