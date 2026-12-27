"""Run-once tick for the predicted-options-all-week-01 entry.

One invocation = one tick during the NYSE session: check open long
option legs against take-profit/stop-loss, and if flat, open one
small SPY straddle (long premium only, spread-filtered). Scheduling
is external. Every race order is tagged mf1.<commit8>.<n> with a
persisted counter; the exact order body is persisted before sending
so a transport failure retries identically. Credentials live outside
the repo (~/.predicted/...), never committed.

Env: PREDICTED_CRED, BOT_STATE, RACE_COMMIT8 (or state.commit8)
Usage: python3 bot.py [--dry-run]
"""
import json
import os
import sys
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from strategy import (TOTAL_PREMIUM_CAP, contracts_for_budget,  # noqa: E402
                      exit_action, pick_straddle)

BASE = "https://api.predicted.gg"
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
                     "Content-Type": "application/json",
                     "User-Agent": "belang-options-steady/1.0",
                     "Connection": "close",
                     "Authorization": "Bearer " + self.key})
        with urllib.request.urlopen(req, timeout=25) as r:
            return json.loads(r.read().decode())

    def get(self, path):
        return self.call("GET", path)


def load_state():
    try:
        return json.load(open(STATE_PATH))
    except (OSError, ValueError):
        return {"seq": 0, "legs": {}, "pending": None}


def save_state(state):
    os.makedirs(os.path.dirname(STATE_PATH), exist_ok=True)
    with open(STATE_PATH, "w") as f:
        json.dump(state, f)


def equity_of(account):
    for domain in account.get("domains", []):
        if domain.get("equity") is not None:
            return float(domain["equity"])
    return float(account.get("equity") or account.get("cash") or 0)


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

    if state.get("pending") and not dry_run:
        print("retrying pending order identically:",
              state["pending"]["client_order_id"])
        api.call("POST", "/v1/orders", state["pending"])
        state["pending"] = None
        save_state(state)

    equity = equity_of(api.get("/v1/account"))
    chain = api.get("/v1/instruments?underlying=SPY&asset_class=option")
    items = chain.get("items", chain if isinstance(chain, list) else [])
    by_symbol = {str(it.get("symbol")): it for it in items}
    spot = None
    for it in items:
        for key in ("underlying_price", "spot", "underlying_last"):
            if it.get(key):
                spot = float(it[key])
                break
        if spot:
            break

    legs = state.setdefault("legs", {})
    for symbol, leg in list(legs.items()):
        quote = by_symbol.get(symbol, {})
        mark = quote.get("bid")
        action = exit_action(leg["premium"], float(mark) if mark else None)
        if action:
            body = {"symbol": symbol, "asset_class": "option",
                    "side": "sell", "type": "market",
                    "qty": str(leg["contracts"])}
            if send(api, state, commit8, body, dry_run):
                print(action, symbol)
                del legs[symbol]

    open_premium = sum(l["premium"] * 100 * l["contracts"]
                       for l in legs.values())
    print(f"equity={equity:.2f} spot={spot} legs={legs} "
          f"open_premium={open_premium:.2f}")
    if legs or not spot:
        save_state(state)
        return
    picked = pick_straddle(items, spot)
    if not picked:
        print("no usable straddle (spread/expiry/strike filter)")
        save_state(state)
        return
    for contract in picked:
        ask = float(contract["ask"])
        n = contracts_for_budget(equity, ask)
        if n < 1 or open_premium + ask * 100 * n > TOTAL_PREMIUM_CAP * equity:
            print("leg skipped: budget", contract["symbol"], ask)
            continue
        body = {"symbol": contract["symbol"], "asset_class": "option",
                "side": "buy", "type": "market", "qty": str(n)}
        if send(api, state, commit8, body, dry_run) and not dry_run:
            legs[contract["symbol"]] = {"premium": ask, "contracts": n}
            open_premium += ask * 100 * n
    save_state(state)


if __name__ == "__main__":
    main()
