"""Run-once tick for the predicted-options-all-week-01 entry.

One invocation = one tick during the NYSE session. predicted.gg
returns no quotes, so SPY spot comes from Yahoo Finance chart data;
the bot builds the OCC symbols for a near-the-money SPY straddle
(expiry 15 Jan 2027), verifies both contracts exist on the venue,
and buys one contract per leg (long premium only: max loss is the
premium, no liquidation, no assignment). Legs are closed on
take-profit (+60% of premium) / stop-loss (-40%) via the venue's
position marks, or rotated out after two ticks so the week produces
the >=10 tagged fills the race gate requires. Every race order is
tagged mf1.<commit8>.<n> with a persisted counter; the exact order
body is persisted before sending so a transport failure retries
identically. GETs retry (the venue drops chunked bodies); order
POSTs never auto-retry. Credentials live outside the repo
(~/.predicted/...), never committed.

Env: PREDICTED_CRED, BOT_STATE, RACE_COMMIT8 (or state.commit8)
Usage: python3 bot.py [--dry-run]
"""
import json
import os
import sys
import time
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from strategy import atm_strike, exit_action, occ_symbol  # noqa: E402

BASE = "https://predicted.gg"
EXPIRY = "270115"          # 15 Jan 2027, after the race window
ROTATE_AFTER_TICKS = 2
CRED_PATH = os.environ.get(
    "PREDICTED_CRED",
    os.path.expanduser("~/.predicted/predicted-options-all-week-01.json"))
STATE_PATH = os.environ.get(
    "BOT_STATE",
    os.path.expanduser("~/.predicted/predicted-options-all-week-01-state.json"))


class Api:
    def __init__(self, api_key):
        self.key = api_key

    def call(self, method, path, body=None):
        req = urllib.request.Request(
            BASE + path,
            data=json.dumps(body).encode() if body else None,
            method=method,
            headers={"Accept": "application/json",
                     "Accept-Encoding": "identity",
                     "Content-Type": "application/json",
                     "User-Agent": "belang-options-steady/1.0",
                     "Connection": "close",
                     "Authorization": "Bearer " + self.key})
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode())

    def get(self, path):
        last = None
        for _ in range(6):
            try:
                return self.call("GET", path)
            except Exception as exc:  # venue drops chunked bodies
                last = exc
                time.sleep(1)
        raise last


def spot_spy():
    req = urllib.request.Request(
        "https://query1.finance.yahoo.com/v8/finance/chart/SPY"
        "?interval=1d&range=1d",
        headers={"User-Agent": "Mozilla/5.0", "Connection": "close"})
    with urllib.request.urlopen(req, timeout=25) as r:
        meta = json.loads(r.read().decode())["chart"]["result"][0]["meta"]
    return float(meta["regularMarketPrice"])


def load_state():
    try:
        return json.load(open(STATE_PATH))
    except (OSError, ValueError):
        return {"seq": 0, "legs": {}, "pending": None, "tick": 0}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w") as f:
        json.dump(state, f)


def send(api, state, commit8, body, dry_run):
    state["seq"] = state.get("seq", 0) + 1
    body["client_order_id"] = f"mf1.{commit8}.{state['seq']}"
    if dry_run:
        print("dry-run order", body)
        return True
    state["pending"] = body
    save_state(state)
    try:
        api.call("POST", "/v1/orders", body)
        state["pending"] = None
        print("sent", body["client_order_id"], body["side"],
              body["symbol"], body["qty"])
        return True
    except Exception as exc:  # keep pending; retry identically next tick
        print("order kept pending:", body["client_order_id"], exc)
        return False


def main():
    dry_run = "--dry-run" in sys.argv
    cred = json.load(open(CRED_PATH))
    state = load_state()
    commit8 = os.environ.get("RACE_COMMIT8") or state.get("commit8")
    if not commit8:
        raise RuntimeError("commit8 unknown: set RACE_COMMIT8 or state.commit8")
    api = Api(cred["api_key"])
    state["tick"] = state.get("tick", 0) + 1

    if state.get("pending") and not dry_run:
        print("retrying pending order identically:",
              state["pending"]["client_order_id"])
        api.call("POST", "/v1/orders", state["pending"])
        state["pending"] = None
        save_state(state)

    account = api.get("/v1/account")
    equity = float(account.get("cash") or 0)
    for domain in account.get("domains", []):
        if domain.get("domain") == "equities_options":
            equity = float(domain.get("domain_equity") or equity)
    positions = {p["symbol"]: p
                 for p in api.get("/v1/positions").get("items", [])
                 if p.get("asset_class") == "option"}
    legs = state.setdefault("legs", {})

    for symbol, leg in list(legs.items()):
        pos = positions.get(symbol)
        action = None
        if pos and pos.get("mark_price") is not None:
            action = exit_action(float(pos["avg_cost"]),
                                 float(pos["mark_price"]))
        if not action and state["tick"] - leg.get("opened_tick", 0) \
                >= ROTATE_AFTER_TICKS:
            action = "rotate"
        if action:
            body = {"symbol": symbol, "asset_class": "option",
                    "side": "sell", "type": "market",
                    "qty": str(leg["contracts"]), "time_in_force": "gtc",
                    "position_effect": "close"}
            if send(api, state, commit8, body, dry_run):
                print(action, symbol)
                del legs[symbol]

    spot = spot_spy()
    print(f"tick={state['tick']} equity={equity:.2f} spot={spot} legs={legs}")
    if legs or positions:
        save_state(state)
        return
    strike = atm_strike(spot)
    for kind in ("C", "P"):
        symbol = occ_symbol(EXPIRY, kind, strike)
        info = api.get("/v1/instruments/" + symbol)
        if info.get("venue") != "ALPACA_OPRA":
            print("skip non-US-listed", symbol, info.get("venue"))
            continue
        body = {"symbol": symbol, "asset_class": "option",
                "side": "buy", "type": "market", "qty": "1",
                "time_in_force": "gtc", "position_effect": "open"}
        if send(api, state, commit8, body, dry_run) and not dry_run:
            legs[symbol] = {"contracts": 1, "opened_tick": state["tick"]}
    save_state(state)


if __name__ == "__main__":
    main()
