# Belang Options Steady — predicted-options-all-week-01

[![make.fun · predicted-options-all-week-01](https://make.fun/badge/predicted-options-all-week-01.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)

Entry for the make.fun bounty
[Race a live US stocks and crypto options bot on predicted.gg for a week](https://make.fun/bounty/predicted-options-all-week-01).

## Strategy

MPPM at gamma=10 punishes variance hard and a liquidation scores the
-100 floor, so this bot only ever buys premium:

- One small SPY straddle near the money, expiry on/after 15 Jan 2027,
  US-listed so the window stays on the NYSE trading-day grid.
- Premium budget 1.5% of equity per leg, 6% total premium at risk;
  max loss is the premium paid — no naked shorts, no assignment.
- Only contracts with spread at most 5% of mid (wider spreads are
  refused or surcharged by the venue).
- Exits: take profit at +60% of premium, stop loss at -40%.
- Execution: one run-once tick per NYSE session check (`bot.py`,
  externally scheduled). Every race order is tagged
  `mf1.<commit8>.<n>` with a persisted counter; the exact order body
  is persisted before sending so a transport failure retries
  identically instead of duplicating.

## Layout

- `main.py` — sandbox entrypoint; copies `PREDICTED.json` to `/output/`.
- `PREDICTED.json` — bind-by-receipt file (written by `bind.py` once
  the fresh agent exists; the bind order never fills).
- `bot.py` — live tick against predicted.gg (credentials stay outside
  the repo, in `~/.predicted/`).
- `strategy.py` — pure OCC parsing/selection/sizing;
  `test_strategy.py` covers spread filter, straddle pick, budget and
  exit rules offline.
- `bind.py` — recomputes the deterministic bind nonce and writes
  `PREDICTED.json` from a fresh resting order.

## Run

```sh
python3 -m unittest test_strategy -v   # offline checks
python3 bot.py --dry-run               # print the tick plan, send nothing
python3 bot.py                         # one live tick
```
