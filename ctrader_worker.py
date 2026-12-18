"""One-shot, read-only cTrader Open API account-list worker.
Runs in a subprocess so Twisted's reactor lifecycle does not conflict with FastAPI.
"""
import json
import os
import sys

from ctrader_open_api import Client, Protobuf, TcpProtocol, EndPoints
from ctrader_open_api.messages.OpenApiMessages_pb2 import (
    ProtoOAApplicationAuthReq,
    ProtoOAApplicationAuthRes,
    ProtoOAGetAccountListByAccessTokenReq,
    ProtoOAGetAccountListByAccessTokenRes,
)
from twisted.internet import reactor

CLIENT_ID = os.environ.get("CTRADER_CLIENT_ID", "").strip()
CLIENT_SECRET = os.environ.get("CTRADER_CLIENT_SECRET", "").strip()
ACCESS_TOKEN = os.environ.get("CTRADER_ACCESS_TOKEN_ONESHOT", "").strip()
HOST_TYPE = os.environ.get("CTRADER_ENV", "demo").strip().lower()


def finish(payload, exit_code=0):
    try:
        sys.stdout.write(json.dumps(payload) + "\n")
        sys.stdout.flush()
    finally:
        if reactor.running:
            reactor.stop()
    return exit_code


if not all((CLIENT_ID, CLIENT_SECRET, ACCESS_TOKEN)):
    print(json.dumps({"ok": False, "error": "Missing cTrader credentials or in-memory access token."}))
    raise SystemExit(2)

host = EndPoints.PROTOBUF_LIVE_HOST if HOST_TYPE == "live" else EndPoints.PROTOBUF_DEMO_HOST
client = Client(host, EndPoints.PROTOBUF_PORT, TcpProtocol)
finished = {"value": False}


def fail(reason):
    if not finished["value"]:
        finished["value"] = True
        finish({"ok": False, "error": str(reason)[:500]})


def connected(_client):
    req = ProtoOAApplicationAuthReq()
    req.clientId = CLIENT_ID
    req.clientSecret = CLIENT_SECRET
    d = _client.send(req)
    d.addErrback(lambda failure: fail(failure.getErrorMessage()))


def on_message(_client, message):
    if finished["value"]:
        return
    try:
        if message.payloadType == ProtoOAApplicationAuthRes().payloadType:
            req = ProtoOAGetAccountListByAccessTokenReq()
            req.accessToken = ACCESS_TOKEN
            d = _client.send(req)
            d.addErrback(lambda failure: fail(failure.getErrorMessage()))
        elif message.payloadType == ProtoOAGetAccountListByAccessTokenRes().payloadType:
            response = Protobuf.extract(message)
            accounts = []
            for account in response.ctidTraderAccount:
                accounts.append({
                    "ctidTraderAccountId": int(account.ctidTraderAccountId),
                    "isLive": bool(getattr(account, "isLive", False)),
                    "traderLogin": int(getattr(account, "traderLogin", 0) or 0),
                })
            finished["value"] = True
            finish({"ok": True, "accounts": accounts, "permission_scope": str(getattr(response, "permissionScope", "unknown"))})
    except Exception as exc:
        fail(type(exc).__name__ + ": " + str(exc))


def disconnected(_client, reason):
    if not finished["value"]:
        fail("Disconnected: " + str(reason))


def on_error(failure):
    fail(failure.getErrorMessage())


client.setConnectedCallback(connected)
client.setDisconnectedCallback(disconnected)
client.setMessageReceivedCallback(on_message)
client.startService()
reactor.callLater(25, fail, "Timed out waiting for cTrader account-list response.")
reactor.run()
