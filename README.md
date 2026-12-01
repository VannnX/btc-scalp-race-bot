[![make.fun](https://make.fun/badge/btc-race-4h-20261201-1000.svg)](https://make.fun/btc-race-4h-20261201-1000)
[![rank](https://make.fun/badge/btc-race-4h-20261201-1000/VannnX/btc-scalp-race-bot/rank.svg)](https://make.fun/btc-race-4h-20261201-1000)
[![reward](https://make.fun/badge/btc-race-4h-20261201-1000/VannnX/btc-scalp-race-bot/reward.svg)](https://make.fun/btc-race-4h-20261201-1000)

# BTC scalp race bot

Entry for the [make.fun](https://make.fun/btc-race-4h-20261201-1000) bounty
`btc-race-4h-20261201-1000`: a 4-hour scalp race on 1-minute bars of
Coinbase Wrapped BTC (CBBTC) vs USDC, $1,000 paper start, long only, no
leverage, no shorts.

## Strategy

A slow trend core plus two trade generators that exist so the entry can
meet the race's 20-trade guardrail in any 4-hour window, not just a
trending one. See [BACKTEST.md](BACKTEST.md) for the full numbers.

- **Core (trend):** when the close is above its 60-bar average, buy all
  cash on an EMA(8) cross above EMA(21) — or, if the trend has held 30
  bars with no cross, on the level EMA(8) > EMA(21). Exit the whole
  position on a 1.2% trailing stop from the peak close, on the close
  falling 0.5% under the 60-bar average, or on a 2% loss against cost.
- **Core churn:** while long, trim $120 whenever the close bounces
  0.10% off the lowest close since the last trim, and buy $100 back
  (or $200 when cash allows) on a 0.05% pullback, a 0.05% tick above
  the trim, or after 8 bars; a trim also fires on an uptick if 30 bars
  pass with no trim. At most one trim is ever outstanding, so the core
  never shrinks away. These cycles are a deliberate, disclosed cost
  (~$0.15–0.30 each) paid to keep the trade count above the guardrail.
- **Scalp (flat only):** when flat, buy $100 on an EMA(3) cross above
  EMA(8) and sell on +0.12%, −0.10%, after 6 bars, or on EMA(3)
  crossing back under EMA(8).

## Results (dev window, 1,440 bars)

Official kit grade (`grade-local --driver process`):

- **Net PnL +$7.62** on $1,000 start — passes the dev gate (PnL > $0)
- **221 trades**, win rate 22.4%, max drawdown 1.30% (guardrail ≤ 25%)
- Fees $10.56; 0 rejected orders; deterministic — the regrade
  reproduced the action log byte for byte.

Cold-start 240-bar blocks (the closest proxy for the unseen 4-hour
race window): 24–34 trades per block (guardrail needs ≥ 20), PnL
−$8.28 to −$0.81 per block depending on regime — the strategy loses
about $2.40 per 240 bars in flat/down markets and gains about $4–12
in trending ones. Full details and risks in [BACKTEST.md](BACKTEST.md).

## Running it

Python 3.13, standard library only. The kit shim is vendored
byte-identical under `vendor/`; `main.py` is the entrypoint and runs
as `python3 -P -s /bot/main.py` with `PYTHONHASHSEED=0`. No network,
no wall clock, no randomness, no files outside the repository.

## Files

- `main.py` — the bot
- `vendor/makefun_bars.py` — the kit shim, byte-identical to the kit's `sdk/`
- `BACKTEST.md` — strategy, parameters, dev results, risks
- `LICENSE` — MIT
- `.makefun/owner.json` — claim file naming the owner's Solana wallet
