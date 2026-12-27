"""Pure selection/sizing for the predicted-options-all-week-01 entry.

Long premium only: a small SPY straddle near the money. Max loss is
the premium paid, so liquidation (the -100 scoring floor) cannot
happen, and a US-listed fill keeps the window on the NYSE grid the
252-day annualisation expects. No I/O here; bot.py owns the network.
"""
import re

UNDERLYING = "SPY"
LEG_BUDGET = 0.015          # premium per leg, fraction of equity
TOTAL_PREMIUM_CAP = 0.06    # all open premium at risk
TAKE_PROFIT = 0.60
STOP_LOSS = -0.40
MAX_SPREAD_PCT = 0.05
MIN_EXPIRY = "270115"       # OCC YYMMDD, on/after 15 Jan 2027

_OCC = re.compile(r"^([A-Z]+)(\d{6})([CP])(\d{8})$")


def parse_occ(symbol):
    m = _OCC.match(symbol or "")
    if not m:
        return None
    root, expiry, kind, strike = m.groups()
    return {"root": root, "expiry": expiry, "kind": kind,
            "strike": int(strike) / 1000.0}


def usable(contract, spot):
    """contract: dict with symbol/bid/ask. Returns mid or None."""
    info = parse_occ(contract.get("symbol"))
    if not info or info["root"] != UNDERLYING:
        return None
    if info["expiry"] < MIN_EXPIRY:
        return None
    bid, ask = contract.get("bid"), contract.get("ask")
    if not bid or not ask or ask <= 0 or bid < 0:
        return None
    mid = (bid + ask) / 2.0
    if mid <= 0 or (ask - bid) / mid > MAX_SPREAD_PCT:
        return None
    if spot and abs(info["strike"] / spot - 1.0) > 0.03:
        return None
    return mid


def pick_straddle(contracts, spot):
    """Nearest-to-spot usable call and put at the earliest expiry."""
    best = {}
    for c in contracts:
        mid = usable(c, spot)
        if mid is None:
            continue
        info = parse_occ(c["symbol"])
        key = info["kind"]
        rank = (info["expiry"], abs(info["strike"] - spot))
        if key not in best or rank < best[key][0]:
            best[key] = (rank, c, mid)
    if "C" not in best or "P" not in best:
        return None
    return best["C"][1], best["P"][1]


def contracts_for_budget(equity, ask):
    """Whole US contracts whose premium fits the per-leg budget."""
    if ask <= 0:
        return 0
    return int((LEG_BUDGET * equity) // (ask * 100.0))


def exit_action(entry_premium, mark):
    if entry_premium <= 0 or mark is None:
        return None
    change = mark / entry_premium - 1.0
    if change >= TAKE_PROFIT:
        return "take_profit"
    if change <= STOP_LOSS:
        return "stop_loss"
    return None


def occ_symbol(expiry_yymmdd, kind, strike):
    """OCC symbol for a US-listed option, e.g. SPY270115C00740000."""
    return f"{UNDERLYING}{expiry_yymmdd}{kind}{int(round(strike * 1000)):08d}"


def atm_strike(spot):
    """Nearest listed SPY strike (5-point grid at this price level)."""
    return round(spot / 5.0) * 5.0
