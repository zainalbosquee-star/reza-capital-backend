"""Read-only cTrader account snapshot worker for REZA CAPITAL. Fetches trader balance, current positions and pending orders. No trade requests exist. """
import json
import os
import sys
from decimal import Decimal

from ctrader_open_api import Client, Protobuf, TcpProtocol, EndPoints
from ctrader_open_api.messages.OpenApiMessages_pb2 import (
    ProtoOAApplicationAuthReq, ProtoOAApplicationAuthRes,
    ProtoOAGetAccountListByAccessTokenReq, ProtoOAGetAccountListByAccessTokenRes,
    ProtoOAAccountAuthReq, ProtoOAAccountAuthRes,
    ProtoOATraderReq, ProtoOATraderRes,
    ProtoOAReconcileReq, ProtoOAReconcileRes,
    ProtoOAGetPositionUnrealizedPnLReq, ProtoOAGetPositionUnrealizedPnLRes,
    ProtoOAErrorRes,
)
from twisted.internet import reactor

CLIENT_ID = os.getenv("CTRADER_CLIENT_ID", "").strip()
CLIENT_SECRET = os.getenv("CTRADER_CLIENT_SECRET", "").strip()
ACCESS_TOKEN = os.getenv("CTRADER_ACCESS_TOKEN_ONESHOT", "").strip()
SELECTED_LOGIN = os.getenv("CTRADER_ACCOUNT_ID", "").strip()
ENVIRONMENT = os.getenv("CTRADER_ENV", "demo").strip().lower()


def emit(data, code=0):
    sys.stdout.write(json.dumps(data, separators=(",", ":"), default=str) + "\n")
    sys.stdout.flush()
    if reactor.running:
        reactor.stop()
    return code


if not all((CLIENT_ID, CLIENT_SECRET, ACCESS_TOKEN, SELECTED_LOGIN)):
    emit({"ok": False, "error": "Missing required cTrader configuration or selected account."}, 2)
    raise SystemExit(2)

if ENVIRONMENT not in ("demo", "live"):
    emit({"ok": False, "error": "CTRADER_ENV must be exactly 'demo' or 'live'."}, 2)
    raise SystemExit(2)

host = EndPoints.PROTOBUF_LIVE_HOST if ENVIRONMENT == "live" else EndPoints.PROTOBUF_DEMO_HOST
client = Client(host, EndPoints.PROTOBUF_PORT, TcpProtocol)
state = {"done": False, "account_id": None, "trader": None, "reconcile": None, "pnl": None, "money_digits": 2}


def fail(reason):
    if not state["done"]:
        state["done"] = True
        emit({"ok": False, "error": str(reason)[:400]}, 1)


def send_account_snapshot():
    trader_req = ProtoOATraderReq()
    trader_req.ctidTraderAccountId = state["account_id"]
    client.send(trader_req).addErrback(lambda f: fail(f.getErrorMessage()))
    reconcile_req = ProtoOAReconcileReq()
    reconcile_req.ctidTraderAccountId = state["account_id"]
    reconcile_req.returnProtectionOrders = False
    client.send(reconcile_req).addErrback(lambda f: fail(f.getErrorMessage()))


def finish_if_ready():
    if state["done"] or state["trader"] is None or state["reconcile"] is None:
        return
    positions = state["reconcile"].get("positions", [])
    if positions and state["pnl"] is None:
        req = ProtoOAGetPositionUnrealizedPnLReq()
        req.ctidTraderAccountId = state["account_id"]
        client.send(req).addErrback(lambda f: fail(f.getErrorMessage()))
        state["pnl"] = "pending"
        return
    if state["pnl"] == "pending":
        return
    trader = state["trader"]
    money_digits = int(trader.get("moneyDigits", 2))
    divisor = Decimal(10) ** money_digits
    balance = Decimal(str(trader.get("balanceRaw", 0))) / divisor
    pnl_rows = state["pnl"] if isinstance(state["pnl"], list) else []
    net_unrealized = sum((Decimal(str(x.get("netRaw", 0))) for x in pnl_rows), Decimal(0)) / divisor
    equity = balance + net_unrealized
    used_margin = sum((Decimal(str(p.get("usedMarginRaw", 0))) / (Decimal(10) ** int(p.get("moneyDigits", money_digits))) for p in positions), Decimal(0))
    output_positions = []
    for p in positions:
        output_positions.append({
            "position_id": p.get("positionId"),
            "symbol_id": p.get("symbolId"),
            "side": p.get("side"),
            "volume_units": p.get("volumeUnits"),
            "entry_price": p.get("entryPrice"),
            "stop_loss": p.get("stopLoss"),
            "take_profit": p.get("takeProfit"),
            "used_margin": p.get("usedMargin"),
            "unrealized_net_pnl": next((float(Decimal(str(x.get("netRaw", 0))) / divisor) for x in pnl_rows if x.get("positionId") == p.get("position_id")), None),
        })
    state["done"] = True
    emit({
        "ok": True,
        "source": "ctrader_open_api",
        "read_only": True,
        "trading_execution": False,
        "account": {
            "ctid_trader_account_id": state["account_id"],
            "trader_login": int(SELECTED_LOGIN),
            "balance": float(balance),
            "equity": float(equity),
            "unrealized_net_pnl": float(net_unrealized),
            "used_margin_estimate": float(used_margin),
            "free_margin_estimate": float(equity - used_margin),
            "money_digits": money_digits,
            "leverage_in_cents": trader.get("leverageInCents"),
        },
        "positions": output_positions,
        "pending_orders": state["reconcile"].get("orders", []),
        "positions_count": len(output_positions),
        "notice": "Balance is from cTrader. Equity is balance plus cTrader net unrealized PnL. Margin totals are estimates from open positions.",
    })


def connected(_client):
    req = ProtoOAApplicationAuthReq()
    req.clientId = CLIENT_ID
    req.clientSecret = CLIENT_SECRET
    _client.send(req).addErrback(lambda f: fail(f.getErrorMessage()))


def on_message(_client, message):
    if state["done"]:
        return
    try:
        t = message.payloadType
        if t == ProtoOAErrorRes().payloadType:
            error = Protobuf.extract(message)
            code = getattr(error, "errorCode", "UNKNOWN")
            description = getattr(error, "description", "")
            fail(f"cTrader API error {code}: {description or 'No description supplied'}")
            return
        if t == ProtoOAApplicationAuthRes().payloadType:
            req = ProtoOAGetAccountListByAccessTokenReq()
            req.accessToken = ACCESS_TOKEN
            _client.send(req).addErrback(lambda f: fail(f.getErrorMessage()))
        elif t == ProtoOAGetAccountListByAccessTokenRes().payloadType:
            response = Protobuf.extract(message)
            match = next((a for a in response.ctidTraderAccount if str(getattr(a, "traderLogin", "")) == SELECTED_LOGIN), None)
            if match is None:
                fail("Selected trader login was not included in the granted cTrader accounts.")
                return
            state["account_id"] = int(match.ctidTraderAccountId)
            req = ProtoOAAccountAuthReq()
            req.ctidTraderAccountId = state["account_id"]
            req.accessToken = ACCESS_TOKEN
            _client.send(req).addErrback(lambda f: fail(f.getErrorMessage()))
        elif t == ProtoOAAccountAuthRes().payloadType:
            send_account_snapshot()
        elif t == ProtoOATraderRes().payloadType:
            response = Protobuf.extract(message)
            tr = response.trader
            state["trader"] = {
                "balanceRaw": int(tr.balance),
                "moneyDigits": int(getattr(tr, "moneyDigits", 2)),
                "leverageInCents": int(getattr(tr, "leverageInCents", 0)),
            }
            finish_if_ready()
        elif t == ProtoOAReconcileRes().payloadType:
            response = Protobuf.extract(message)
            positions = []
            for p in response.position:
                td = p.tradeData
                positions.append({
                    "position_id": int(p.positionId),
                    "positionId": int(p.positionId),
                    "symbolId": int(td.symbolId),
                    "side": "BUY" if int(td.tradeSide) == 1 else "SELL",
                    "volumeUnits": float(Decimal(int(td.volume)) / Decimal(100)),
                    "entryPrice": float(getattr(p, "price", 0)),
                    "stopLoss": float(getattr(p, "stopLoss", 0)) if getattr(p, "stopLoss", 0) else None,
                    "takeProfit": float(getattr(p, "takeProfit", 0)) if getattr(p, "takeProfit", 0) else None,
                    "usedMarginRaw": int(getattr(p, "usedMargin", 0)),
                    "moneyDigits": int(getattr(p, "moneyDigits", 2)),
                })
            orders = [{"order_id": int(o.orderId), "symbol_id": int(o.tradeData.symbolId), "side": "BUY" if int(o.tradeData.tradeSide) == 1 else "SELL", "volume_units": float(Decimal(int(o.tradeData.volume)) / Decimal(100))} for o in response.order]
            state["reconcile"] = {"positions": positions, "orders": orders}
            finish_if_ready()
        elif t == ProtoOAGetPositionUnrealizedPnLRes().payloadType:
            response = Protobuf.extract(message)
            state["pnl"] = [{"positionId": int(x.positionId), "netRaw": int(x.netUnrealizedPnL)} for x in response.positionUnrealizedPnL]
            finish_if_ready()
    except Exception as exc:
        fail(type(exc).__name__ + ": " + str(exc))


def disconnected(_client, reason):
    if not state["done"]:
        fail("Disconnected: " + str(reason))

client.setConnectedCallback(connected)
client.setDisconnectedCallback(disconnected)
client.setMessageReceivedCallback(on_message)
client.startService()
reactor.callLater(35, fail, "Timed out waiting for cTrader account snapshot.")
reactor.run()
