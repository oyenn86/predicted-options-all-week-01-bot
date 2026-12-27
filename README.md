# Belang Options Steady — predicted-options-all-week-01

[![make.fun · predicted-options-all-week-01](https://make.fun/badge/predicted-options-all-week-01.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)
[![rank](https://make.fun/badge/predicted-options-all-week-01/oyenn86/predicted-options-all-week-01-bot/rank.svg)](https://make.fun/bounty/predicted-options-all-week-01/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)
[![reward](https://make.fun/badge/predicted-options-all-week-01/oyenn86/predicted-options-all-week-01-bot/reward.svg)](https://make.fun/bounty/predicted-options-all-week-01?utm_source=github&utm_medium=readme&utm_campaign=predicted-options-all-week-01)

Entry for the make.fun bounty
[Race a live US stocks and crypto options bot on predicted.gg for a week](https://make.fun/bounty/predicted-options-all-week-01).

## Strategy

MPPM at gamma=10 punishes variance hard and a liquidation scores the
-100 floor, so this bot only ever buys premium:

- One SPY straddle near the money, one contract per leg, expiry
  15 Jan 2027, US-listed (Alpaca OPRA) so the window stays on the
  NYSE trading-day grid. predicted.gg returns no quotes, so spot
  comes from Yahoo Finance and the OCC symbols are built locally
  and verified against the venue before ordering.
- Max loss is the premium paid — no naked shorts, no assignment.
- Exits: take profit at +60% of premium, stop loss at -40% (venue
  position marks), or rotation after two ticks, which also keeps
  the tagged-fill count above the race gate.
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
