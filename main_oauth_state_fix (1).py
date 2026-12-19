import os
import secrets
import hmac
import hashlib
import time
import json
import subprocess
import sys
from pathlib import Path
from datetime import datetime, timezone
from typing import Optional
from urllib.parse import urlencode

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import BaseModel, Field

APP_VERSION = "0.5.1"
CTRADER_REDIRECT_URI = os.getenv(
    "CTRADER_REDIRECT_URI",
    "https://reza-capital-backend.ethiodeploy.xyz/ctrader/callback",
).strip()
CTRADER_AUTH_URL = "https://id.ctrader.com/my/settings/openapi/grantingaccess/"
CTRADER_TOKEN_URL = "https://openapi.ctrader.com/apps/token"

# OAuth state is signed with the cTrader client secret so it survives host
# restarts/sleep between authorization start and callback. Tokens remain in memory.
_oauth_session = {"connected": False, "access_token": None, "refresh_token": None, "expires_in": None}

app = FastAPI(
    title="REZA CAPITAL Command Center API",
    version=APP_VERSION,
    description=(
        "Read-only cTrader OAuth connection prototype. No order placement, "
        "modification, or closing endpoints are provided."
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


def make_oauth_state():
    """Create a short-lived, tamper-evident OAuth state without process memory."""
    _, client_secret = ctrader_credentials()
    issued_at = str(int(time.time()))
    nonce = secrets.token_urlsafe(24)
    message = f"{issued_at}.{nonce}".encode("utf-8")
    signature = hmac.new(client_secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return f"{issued_at}.{nonce}.{signature}"


def validate_oauth_state(state: str) -> bool:
    """Validate signed OAuth state; valid for 10 minutes."""
    try:
        issued_at, nonce, supplied_signature = state.split(".", 2)
        issued = int(issued_at)
    except (ValueError, AttributeError):
        return False

    now = int(time.time())
    if issued > now + 60 or now - issued > 600 or not nonce:
        return False

    try:
        _, client_secret = ctrader_credentials()
    except HTTPException:
        return False

    message = f"{issued_at}.{nonce}".encode("utf-8")
    expected = hmac.new(client_secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(supplied_signature, expected)


def ctrader_credentials():
    client_id = os.getenv("CTRADER_CLIENT_ID", "").strip()
    client_secret = os.getenv("CTRADER_CLIENT_SECRET", "").strip()
    if not client_id or not client_secret:
        raise HTTPException(
            status_code=503,
            detail="CTRADER_CLIENT_ID and CTRADER_CLIENT_SECRET must be set in hosting environment variables.",
        )
    return client_id, client_secret


@app.get("/")
def root():
    return {
        "app": "REZA CAPITAL Command Center",
        "status": "online",
        "version": APP_VERSION,
        "mode": "ctrader_oauth_read_only_prototype",
        "notice": "OAuth callback is available; account and live market data retrieval are not implemented yet.",
    }

@app.get("/health")
@app.get("/healthz")
def health():
    return {"status": "ok", "timestamp": datetime.now(timezone.utc).isoformat()}

@app.get("/api/status")
def status():
    return {
        "backend": "online",
        "deployment_mode": "ctrader_read_only_account_list_test",
        "broker_connection": "oauth_authorized_in_memory" if _oauth_session["connected"] else "not_connected",
        "ctrader_oauth_callback": True,
        "live_market_data": False,
        "account_data": False,
        "ai_provider_connected": False,
        "manual_observation_endpoint": True,
        "trading_execution": False,
        "notice": "OAuth token is held in memory and is lost on restart. Read-only account snapshot endpoint is available. No trading actions are available.",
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
        "notice": "Observation acknowledged only; it is not saved permanently, verified against live prices, or analyzed by an AI model.",
    }

@app.get("/api/ctrader/connect-url")
def ctrader_connect_url():
    client_id, _ = ctrader_credentials()
    state = make_oauth_state()
    params = {
        "client_id": client_id,
        "redirect_uri": CTRADER_REDIRECT_URI,
        "scope": "accounts",
        "product": "web",
        "state": state,
    }
    return {"authorization_url": f"{CTRADER_AUTH_URL}?{urlencode(params)}", "scope": "accounts", "read_only": True}

@app.get("/ctrader/callback", response_class=HTMLResponse)
async def ctrader_callback(code: Optional[str] = Query(default=None), state: Optional[str] = Query(default=None), error: Optional[str] = Query(default=None), error_description: Optional[str] = Query(default=None)):
    if error:
        return HTMLResponse(
            f"<h2>cTrader authorization was not completed</h2><p>{error}: {error_description or 'No details provided'}</p>",
            status_code=400,
        )
    if not code or not state or not validate_oauth_state(state):
        raise HTTPException(status_code=400, detail="Missing, expired, or invalid OAuth state. Generate a fresh connect URL and complete authorization within 10 minutes.")
    client_id, client_secret = ctrader_credentials()
    params = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": CTRADER_REDIRECT_URI,
        "client_id": client_id,
        "client_secret": client_secret,
    }
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.get(CTRADER_TOKEN_URL, params=params, headers={"Accept": "application/json"})
            response.raise_for_status()
            token_data = response.json()
    except (httpx.HTTPError, ValueError):
        raise HTTPException(status_code=502, detail="Could not exchange cTrader authorization code. Check credentials and redirect URI, then retry.")
    if not token_data.get("accessToken") or not token_data.get("refreshToken"):
        raise HTTPException(status_code=502, detail="cTrader did not return valid tokens. Re-authorize and try again.")
    _oauth_session.update({
        "connected": True,
        "access_token": token_data["accessToken"],
        "refresh_token": token_data["refreshToken"],
        "expires_in": token_data.get("expiresIn"),
    })
    return HTMLResponse(
        "<h2>REZA CAPITAL: cTrader authorization received</h2>"
        "<p>OAuth token exchange succeeded. Tokens are not displayed.</p>"
        "<p>This is only the authorization stage. Account listing and live market data are not connected yet.</p>"
        "<p>You may close this page and return to the REZA CAPITAL backend.</p>"
    )

@app.get("/api/ctrader/connection")
def ctrader_connection():
    return {
        "connected": bool(_oauth_session["connected"]),
        "token_in_memory": bool(_oauth_session["access_token"]),
        "account_data_connected": False,
        "market_data_connected": False,
        "trading_execution": False,
        "notice": "Connection state only. Tokens are never returned. Restarting the service clears this temporary session.",
    }


@app.get("/api/ctrader/accounts")
def ctrader_accounts():
    """Fetch granted cTrader accounts through the official Open API SDK; read-only."""
    if not _oauth_session.get("access_token"):
        raise HTTPException(status_code=409, detail="cTrader OAuth is not active in this running service. Start a fresh authorization first.")
    client_id, client_secret = ctrader_credentials()
    worker = Path(__file__).with_name("ctrader_worker.py")
    if not worker.exists():
        raise HTTPException(status_code=500, detail="ctrader_worker.py is missing from the deployment.")
    env = os.environ.copy()
    env["CTRADER_ACCESS_TOKEN_ONESHOT"] = _oauth_session["access_token"]
    try:
        result = subprocess.run(
            [sys.executable, str(worker)],
            capture_output=True, text=True, timeout=35, env=env, check=False,
        )
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="cTrader account-list request timed out.")
    try:
        payload = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        # Never return subprocess environment or token values to the caller.
        raise HTTPException(status_code=502, detail="cTrader worker did not return a valid response. Check deployment logs.")
    if result.returncode != 0 or not payload.get("ok"):
        raise HTTPException(status_code=502, detail=payload.get("error", "cTrader account-list request failed."))
    selected = os.getenv("CTRADER_ACCOUNT_ID", "").strip()
    if selected:
        payload["selected_account_found"] = any(
            str(item.get("ctidTraderAccountId")) == selected or str(item.get("traderLogin")) == selected
            for item in payload.get("accounts", [])
        )
    payload["read_only"] = True
    payload["trading_execution"] = False
    return payload


@app.get("/api/ctrader/account-snapshot")
def ctrader_account_snapshot():
    """Read-only balance/equity/open-position snapshot from cTrader."""
    if not _oauth_session.get("access_token"):
        raise HTTPException(status_code=409, detail="cTrader OAuth is not active in this running service. Start a fresh authorization first.")
    selected = os.getenv("CTRADER_ACCOUNT_ID", "").strip()
    if not selected:
        raise HTTPException(status_code=503, detail="CTRADER_ACCOUNT_ID must contain the Propanium trader login ID.")
    worker = Path(__file__).with_name("ctrader_snapshot_worker.py")
    if not worker.exists():
        raise HTTPException(status_code=500, detail="ctrader_snapshot_worker.py is missing from the deployment.")
    env = os.environ.copy()
    env["CTRADER_ACCESS_TOKEN_ONESHOT"] = _oauth_session["access_token"]
    try:
        result = subprocess.run([sys.executable, str(worker)], capture_output=True, text=True, timeout=45, env=env, check=False)
    except subprocess.TimeoutExpired:
        raise HTTPException(status_code=504, detail="cTrader account snapshot request timed out.")
    try:
        payload = json.loads(result.stdout.strip().splitlines()[-1])
    except (ValueError, IndexError):
        raise HTTPException(status_code=502, detail="cTrader snapshot worker did not return valid JSON. Check deployment logs.")
    if result.returncode != 0 or not payload.get("ok"):
        raise HTTPException(status_code=502, detail=payload.get("error", "cTrader account snapshot failed."))
    if str(payload.get("account", {}).get("trader_login")) != selected:
        raise HTTPException(status_code=409, detail="Returned account does not match CTRADER_ACCOUNT_ID.")
    return payload
