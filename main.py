import os
from datetime import datetime, timezone
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

app = FastAPI(title="REZA CAPITAL Command Center", version="0.1.0")
origins = os.getenv("ALLOWED_ORIGINS", "*").split(",")
app.add_middleware(CORSMiddleware, allow_origins=[x.strip() for x in origins], allow_credentials=False, allow_methods=["GET","POST"], allow_headers=["Content-Type","Authorization"])

TEAM = [
 {"id":"RC-01","name":"Adrian Wijaya","role":"Director of Research & Strategy"},
 {"id":"RC-02","name":"Nathan Pratama","role":"Senior Technical Analyst"},
 {"id":"RC-03","name":"Clara Mahendra","role":"Senior Macro & News Analyst"},
 {"id":"RC-04","name":"Daniel Kusuma","role":"Senior USD & Treasury Yield Analyst"},
 {"id":"RC-05","name":"Marcus Santoso","role":"Chief Risk Manager"},
 {"id":"RC-06","name":"Sofia Anindya","role":"Executive Trading Assistant"},
]
class TaskRequest(BaseModel):
    employee_id: str
    instruction: str = Field(min_length=1, max_length=5000)

@app.get("/")
def root():
    return {"app":"REZA CAPITAL Command Center","message":"Backend is running","mode":"prototype"}

@app.get("/health")
def health():
    return {"status":"ok","timestamp":datetime.now(timezone.utc).isoformat()}

@app.get("/api/status")
def status():
    return {"backend":"online","ctrader":"not_connected","ctrader_note":"Waiting for cTrader Open API approval and secure OAuth setup.","account_permission":"accounts (read-only) planned","live_market_data":False,"ai_provider_connected":False,"trading_execution":False}

@app.get("/api/team")
def team():
    return {"employees":TEAM}

@app.post("/api/task-preview")
def task_preview(task: TaskRequest):
    employee = next((e for e in TEAM if e["id"] == task.employee_id), None)
    if not employee:
        return {"ok":False,"error":"Unknown employee ID"}
    return {"ok":True,"mode":"preview_only","employee":employee,"instruction":task.instruction,"notice":"No AI model or live market data is connected. No trade can be executed."}
