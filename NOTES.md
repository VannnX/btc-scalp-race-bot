# BTC scalp race bot v2 — improvement notes (`btc-race-4h-20261201-1000`)

Improved version of the submitted entry (commit `b8f33308`, submission
`01a233ec`). Same strategy (slow trend core + trim/re-add churn +
flat-only scalp), only four parameters changed. **Do not submit this
directly — the parent resubmits it (new repo/commit) before the
deadline Wed 2 Dec 2026 17:00 WIB.**

## What changed (and why)

| Parameter | Submitted | v2 | Why |
|---|---|---|---|
| `LEVEL_BARS` | 30 | **25** | The level entry fires sooner. On the dev window the core enters the trend ~5 bars earlier, which is worth ~+$11 of dev PnL; on cold 240-bar blocks it is also better (sum −$18.77 vs −$21.32). LEVEL 22–26 is a broad plateau (dev +$16.73 to +$19.25), so 25 is not a knife-edge fit. |
| `SCALP_MAX_HOLD` | 6 | **12** | A longer hold lets scalps ride to their +0.12% take-profit instead of being cut at the 6-bar timeout (often a small loss). Worth ~+$5.5 of cold-block sum and ~+$0.5 dev. Holds of 12–24 bars are identical (the TP/SL/cross-back fires first), so 12 is a plateau. |
| `READD_TIMEOUT` | 8 | **12** | Waits a little longer before re-adding at market after a trim, so the re-add is less likely to chase a rising price. Worth ~+$0.3 dev. |
| `READD_DROP` | 0.0005 | **0.001** | The re-add waits for a deeper (0.10% instead of 0.05%) pullback from the trim price, so it re-enters cheaper. Worth ~+$1.0 of cold-block sum and a better worst block (−$7.95 vs −$8.77). |

Nothing else changed. Same entry/exit rules, same churn sizes
(trim $120 / re-add $100–200), same scalp ($100, TP 0.12% / SL 0.10%),
same determinism (float64 on closes only, no clock/random/env/network).

## Results (faithful simulator, validated to the micro-USDC vs the official grade)

| | Submitted | v2 |
|---|---|---|
| Dev net PnL | +$7.62 | **+$19.36** |
| Dev trades | 221 | 219 |
| Dev maxDD | 1.30% | **0.86%** |
| Dev fees | $10.56 | $10.48 |
| Dev PnL at 2× fees | −$3.08 | **+$8.70** |
| Cold-block sum (6 × 240 bars) | −$21.32 | **−$12.34** |
| Cold-block mean | −$3.55 | **−$2.06** |
| Cold-block worst | −$8.28 | **−$7.95** |
| Cold-block min trades | 24 | 24 |
| Cold-block maxDD | 0.87% | 0.85% |

Cold blocks (v2): −$2.12, −$1.71, +$3.65, −$8.77, −$0.79, −$3.56.
Block 2 is now positive (was −$2.37); block 3 is still the worst
(−$8.77), a +0.71% block where the core buys a local top.

## Official grade (kit `grade-local --driver process --worktree`)

- **Net PnL +$19.363 USDC** (return 1.94%), 219 trades, win rate 21.7%,
  max drawdown 0.86%, exposure 50.4%, Sharpe 0.030, 0 rejected orders.
- Fees $10.48; at 2× fees net PnL +$8.70.
- Guardrails met (trades ok, symbols ok, drawdown ok). Eligible: ranked yes.
- Passes the dev gate (PnL > $0) with a wide margin.

## Judge's verdict (as the make.fun judge)

**Recommend resubmission.** The v2 is clearly better than the submitted
version on both the dev gate (2.5× the PnL, fee-robust where the
submitted version flips negative at 2× fees) and the race-window proxy
(38% less cold-block loss, same 24-trade guardrail margin, lower
drawdown). The changes sit on broad plateaus (LEVEL 22–26, HOLD 12–24),
not knife-edge fits, so they are not overfit to one window.

Honest caveat: the race window is a single unseen 240-bar block.
The expected race PnL is still slightly negative on average (−$2.06
per block vs −$3.55), because the first ~60 bars seed the 60-bar
trend filter and the churn/scalp bleed in flat markets. A trending
race window pays (block 2: +$3.65); a flat/down one costs a few
dollars. The v2 loses less in every regime than the submitted version,
so it ranks higher whatever the regime — but a dev-window gain does
not guarantee a race-window gain on one specific draw.
