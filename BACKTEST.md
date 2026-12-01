# Backtest — BTC scalp race bot (`btc-race-4h-20261201-1000`)

## Strategy

A slow trend core plus two trade generators that exist so the entry can
meet the race's 20-trade guardrail in any 4-hour window, not just a
trending one.

| Piece | Rule |
|---|---|
| Core entry | Close > SMA(60) and EMA(8) crosses above EMA(21); or, if the trend has held 30 consecutive bars with no cross, on the level EMA(8) > EMA(21). Buy all cash. |
| Core exits | Sell all on a 1.2% trailing stop from the peak close, on close < SMA(60) × 0.995, or on a 2% loss against position cost. |
| Core churn | While long, trim $120 when the close bounces 0.10% off the lowest close since the last trim; buy $100 back ($200 when cash ≥ $200) on a 0.05% pullback from the trim, a 0.05% tick above it, or after 8 bars. A trim also fires on an uptick if 30 bars pass with no trim. At most one trim is ever outstanding. |
| Scalp (flat only) | Buy $100 on an EMA(3) cross above EMA(8); sell on +0.12%, −0.10%, after 6 bars, or on EMA(3) crossing back under EMA(8). |
| Limits | Long only, 1 open position, ≤ 1 order per reply, `max_slippage_bps` 100, min notional $100. Deterministic: float64 on closes only, no clock/random/env/network/files outside the repo. |

## Dev window (1,440 1-min bars, CBBTC 59,207 → 60,926, +2.90%)

### Official kit grade

`node cli/makefun.mjs grade-local --kit <kit> --bot <entry> --driver process`
(run 1 Dec 2026; Python 3.13.18 from a standalone build, since the VM
only ships Python 3.12 — the server grades in its pinned python3.13 image):

- **Net PnL +$7.617 USDC** on $1,000 start → **passes the dev gate (PnL > $0)**
- **221 trades**, win rate 22.4%, max drawdown **1.30%** (guardrail ≤ 25%)
- Exposure 46.7%, Sharpe 0.012, **0 rejected orders**
- Fees **$10.56**; at 2× fees net PnL would be −$3.08
- Guardrails met (trades ok, symbols ok, drawdown ok); eligible: ranked yes
- Deterministic: the L1 regrade reproduced the action log byte for byte
- `action_log_sha256 597654882166cc6ac6caeb0dd37230b8e506b8d6255723ad0ccabd2d332b29c4`
  (identical on a re-run over the final directory, which adds only docs
  and the claim file). `result_sha256` changes with the worktree contents
  (32ac1e3f… on the first run, aeb1c802… on the final run) and will differ
  on the server because it runs Node 26.13.1 vs this machine's 24.22.1;
  that moves the hash, not the score.

### Independent simulator cross-check

A second, independently written simulator driving the real `main.py`
through the vendored `makefun_bars` shim, with the harness fill logic
(next-bar-open fills, 4 bps fee, 2 bps slippage, constant-product
impact vs `o_depth`, $100 min buy) reproduced from the kit's harness
source, gives the same result: **+$7.62, 221 trades, fees $10.56,
maxDD 1.30%**. Rolling 240-bar windows over the dev run: **min 29 /
median 36 trades**.

### Split halves (continuous run)

- Bars 0–719 (flat/down): −$7.24 — mostly the scalp bleeding ~$0.13 per
  round trip, plus churn costs.
- Bars 720–1439 (trending): +$16.29 — the core riding the second-half rise.

The dev PnL depends on that second-half trend and may not generalise.

## Race-window estimate (cold-start 240-bar blocks)

The race is a single 240-bar window starting cold (no warmup, indicators
seed from race bars only). Running the real bot on each dev 240-bar block
as a fresh $1,000 cold start:

| Block (bars) | Price move | PnL | Trades | Fees | MaxDD |
|---|---|---|---|---|---|
| 0 (0–239) | −0.18% | −$1.91 | 30 | $1.20 | 0.19% |
| 1 (240–479) | −0.23% | −$2.48 | 34 | $1.36 | 0.25% |
| 2 (480–719) | +0.28% | −$2.37 | 30 | $1.20 | 0.25% |
| 3 (720–959) | +0.71% | −$8.28 | 26 | $1.92 | 0.87% |
| 4 (960–1199) | +1.74% | −$0.81 | 24 | $0.96 | 0.09% |
| 5 (1200–1439) | +0.87% | −$5.47 | 31 | $2.00 | 0.59% |
| **Mean** | | **−$3.55** | **29** | | |

- **Trade count: 24–34 per block, min 24 — above the 20-trade guardrail
  in every block.** The margin is the reason this variant was chosen
  over a faster-entering one (see below).
- Expected race PnL is negative on average (−$3.55/block): the first
  ~60 bars are spent seeding the 60-bar trend filter, the scalp bleeds
  ~$2 per window, and the core often buys near a local top in choppy
  blocks. In a trending window the core can gain roughly +$4 to +$12;
  in a flat/down window it loses roughly $2.40.
- The upside case is a window where the trend starts early and runs:
  the core then rides ~150 bars of it. The downside is bounded by the
  2% hard stop and the 1.2% trailing stop (worst block drawdown 0.87%).

## Why this variant (and not the faster ones)

Tested on the same simulator, full dev + cold blocks:

| Variant | Dev PnL | Dev roll-240 min | Blocks PnL sum | Blocks min trades |
|---|---|---|---|---|
| **Chosen: 30-bar consecutive level** | **+$7.62** | **29** | **−$21.32** | **24** |
| Level on cumulative 30 up-bars | +$3.77 | 18 | −$12.97 | 20 |
| Level on 25-of-last-30 up-bars | +$3.77 | 18 | −$12.97 | 20 |
| Level after 20 consecutive bars | +$8.20 | 29 | −$30.82 | 23 |
| Level after 15 consecutive bars | +$9.41 | 29 | −$26.19 | 25 |
| SMA(30) 15-bar level | −$1.60 | 29 | −$18.77 | 25 |

The faster level entries look better on the continuous dev run but
enter the core into choppy tops in cold-start blocks (block 0: −$11.03
at 20 bars, −$10.64 at 15 bars) and the cumulative-30 variant leaves
zero margin above the 20-trade guardrail (one block at exactly 20, and
18 in a continuous rolling window). The chosen variant trades ~$1.40
per window of expected race PnL for a comfortable guardrail margin —
the guardrail is a hard demotion below every entry that meets it, so
the margin is worth more than the PnL.

## What was tried and rejected

- Fast active strategies (EMA cross 3/8–8/21, momentum, breakout,
  RSI+Bollinger) at $200–$1,000: all lose on dev (−$3 to −$230);
  captured 1-min moves are smaller than the ~13–17 bps round-trip cost.
- Slow EMA hold-until-reverse alone: +$32.94 on dev but only ~3 trades
  — fails the guardrail outright.
- Trim $100 / re-add: impossible — proceeds after costs are ~$99.80,
  below the $100 min notional. Trim $120 / re-add $100 is the smallest
  working pair.
- Unpaired trims: shrink the core during a rise and destroy trend capture.

## Risks (honest)

1. **Churn is a deliberate, disclosed cost.** Each trim/re-add cycle
   costs roughly $0.15–0.30 at $120/$100 size. It buys guardrail
   compliance, not profit.
2. **Regime-dependent.** The strategy loses ~$2.40 per 240 bars in
   flat/down markets and gains ~$4–12 in trending ones. A flat race
   window likely ends a few dollars down.
3. **Fee-sensitive.** At 2× the stated fees the dev PnL flips to −$3.08.
   The real fee schedule is the kit's 4 bps + 2 bps; no other fee is
   modelled.
4. **Dev PnL is trend-dependent.** The +$7.62 comes from the second
   half of dev; the first half alone is −$7.24. A race window without a
   sustained trend will not reproduce it.
5. **Cold start.** The first ~60 race bars have no usable trend filter;
   the core cannot trade the opening move of the window.
6. **Guardrail margin is finite.** Worst observed block had 24 trades
   (gate: 20). A much quieter window could in principle dip below it,
   though no dev block or rolling window did.

## Reproduce

```sh
# official grade (needs python3.13 on PATH; the VM ships 3.12, a
# standalone 3.13 build was used for the run above)
node cli/makefun.mjs grade-local --kit <kit dir> --bot <entry dir> \
  --driver process --worktree
```
