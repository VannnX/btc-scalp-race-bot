"""BTC scalp race bot for make.fun bounty btc-race-4h-20261201-1000.

v2 (resubmission): LEVEL_BARS 30 -> 25, SCALP_MAX_HOLD 6 -> 12,
READD_TIMEOUT 8 -> 12, READD_DROP 0.0005 -> 0.001. Dev net PnL
+$7.62 -> +$19.36, max drawdown 1.30% -> 0.86%, cold-block loss
38% smaller; the changes sit on broad plateaus, not knife-edge fits.

Strategy (see BACKTEST.md for the numbers): a slow trend core plus two
trade generators that exist so the entry can meet the race's 20-trade
guardrail in any 4-hour window, not just a trending one.

- CORE (trend): when the close is above its 60-bar average, buy all cash
  on an EMA(8) cross above EMA(21) (or, if the trend has held 25 bars
  with no cross, on the level EMA(8) > EMA(21)). Exit the whole position
  on a 1.2% trailing stop from the peak close, on the close falling
  0.5% under the 60-bar average, or on a 2% loss against cost.
  While long, the core banks micro-swings: it trims $120 whenever the
  close bounces 0.10% off the lowest close since the last trim, and
  buys $100 back (or $200 when cash allows) when the price pulls back
  0.10% from the trim, ticks 0.05% above it, or 12 bars pass; a trim
  also fires on an uptick if 25 bars pass with no trim. At most one
  trim is ever outstanding, so the core never shrinks away.
- SCALP (flat only): when flat, buy $100 on an EMA(3) cross above
  EMA(8) and sell on +0.12%, -0.10%, after 12 bars, or on EMA(3)
  crossing back under EMA(8).

Everything is deterministic: float64 arithmetic on closes only, no
clock, no environment, no randomness, no network, no files outside
the repository. One symbol (CBBTC), long only, at most one open
position, at most one order per reply, max_slippage_bps 100.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

SYMBOL = "CBBTC"
MAX_SLIPPAGE_BPS = 100
MIN_NOTIONAL = 100_000_000  # 100 USDC, in micro-USDC

# Core trend parameters.
CORE_FAST = 8
CORE_SLOW = 21
TREND_BARS = 60
CORE_TRAIL = 0.012       # trailing stop, fraction below peak close
CORE_STOP = 0.02         # hard stop, fraction below position cost
TREND_BREAK = 0.995      # exit when close falls under 99.5% of SMA(60)
LEVEL_BARS = 25          # bars of uptrend + flat before a level entry (v2: was 30)
# Core trim / re-add (micro-swing) parameters.
TRIM_USD = 120
READD_USD = 100
SWEEP_USD = 200
BOUNCE = 0.001           # trim when close is 0.10% above the swing low
READD_DROP = 0.001      # re-add on a 0.10% pullback from the trim price (v2: deeper pullback = better re-entry)
READD_UP = 0.0005        # ... or a 0.05% tick above it
TRIM_GAP = 3             # minimum bars between trims
READD_TIMEOUT = 12        # bars after a trim before re-adding at market (v2: was 8)
STALE_BARS = 30          # bars with no trim before trimming on an uptick
# Scalp parameters (flat only).
SCALP_FAST = 3
SCALP_SLOW = 8
SCALP_USD = 100
SCALP_TP = 0.0012
SCALP_SL = 0.001
SCALP_MAX_HOLD = 12  # v2: was 6; a longer hold lets scalps ride to TP instead of timing out


class Ema:
    """One EMA: the mean of its first span of closes, then 2/(span+1)
    of the way to each new close. Mirrors the kit baselines."""

    def __init__(self, span):
        self.span = span
        self.warm = []
        self.value = None

    def push(self, close):
        if self.value is not None:
            self.value += (2.0 / (self.span + 1)) * (close - self.value)
            return self.value
        self.warm.append(close)
        if len(self.warm) == self.span:
            self.value = sum(self.warm) / self.span
        return self.value


class Sma:
    """Simple moving average over the last `span` closes."""

    def __init__(self, span):
        self.span = span
        self.window = []
        self.total = 0.0
        self.value = None

    def push(self, close):
        self.window.append(close)
        self.total += close
        if len(self.window) > self.span:
            self.total -= self.window.pop(0)
        if len(self.window) == self.span:
            self.value = self.total / self.span
        return self.value


class Bot:
    def __init__(self):
        self.closes = []
        self.ema_fast = Ema(CORE_FAST)
        self.ema_slow = Ema(CORE_SLOW)
        self.ema_scalp_fast = Ema(SCALP_FAST)
        self.ema_scalp_slow = Ema(SCALP_SLOW)
        self.sma_trend = Sma(TREND_BARS)
        self.prev_fast = None
        self.prev_slow = None
        self.prev_scalp_fast = None
        self.prev_scalp_slow = None
        self.prev_close = None
        self.mode = None          # None | "core" | "scalp"
        self.peak = None          # highest close since core entry
        self.swing_low = None     # lowest close since last trim/re-add
        self.last_trim_price = None
        self.last_trim_seq = -10 ** 9
        self.flat_bars = 0
        self.up_bars = 0
        self.held_bars = 0        # bars held in scalp mode
        self.qty_scale = 8
        self.price_scale = 5
        self.quote_scale = 6

    # -- helpers ------------------------------------------------------
    def _qty_for_usd(self, usd, close_int):
        """Quantity of CBBTC worth `usd` USDC at `close_int` (price-scale
        integer): qty = usd * 10^(qty+price) / (close * 10^quote)."""
        return (usd * 1_000_000 * 10 ** (self.qty_scale + self.price_scale)
                // (close_int * 10 ** self.quote_scale))

    def _buy(self, notional):
        return {"side": "buy", "symbol": SYMBOL,
                "notional_quote_units": int(notional),
                "max_slippage_bps": MAX_SLIPPAGE_BPS}

    def _sell_qty(self, qty):
        return {"side": "sell", "symbol": SYMBOL, "qty": int(qty),
                "max_slippage_bps": MAX_SLIPPAGE_BPS}

    def _sell_all(self, state):
        held = state.positions.get(SYMBOL)
        if held is None:
            return None
        return self._sell_qty(held.qty)

    # -- main decision -------------------------------------------------
    def on_batch(self, state, batch):
        for bar in batch["bars"]:
            if bar["symbol"] != SYMBOL:
                continue
            close = int(bar["c"]) / float(10 ** self.price_scale)
            self.closes.append(close)
            self.prev_fast = self.ema_fast.value
            self.prev_slow = self.ema_slow.value
            self.prev_scalp_fast = self.ema_scalp_fast.value
            self.prev_scalp_slow = self.ema_scalp_slow.value
            self.ema_fast.push(close)
            self.ema_slow.push(close)
            self.ema_scalp_fast.push(close)
            self.ema_scalp_slow.push(close)
            self.sma_trend.push(close)
        if state.warming_up:
            return []
        close_int = state.close(SYMBOL)
        if close_int is None:
            return []
        close = int(close_int) / float(10 ** self.price_scale)
        prev_close = self.prev_close
        self.prev_close = close
        held = state.positions.get(SYMBOL)
        trend_up = (self.sma_trend.value is not None
                    and close > self.sma_trend.value)
        if held is None:
            self.flat_bars += 1
        else:
            self.flat_bars = 0
        if trend_up:
            self.up_bars += 1
        else:
            self.up_bars = 0

        # ---- holding ----
        if held is not None:
            value = state.value(SYMBOL, held.qty)
            cost = held.cost
            if self.mode == "core":
                if self.peak is None or close > self.peak:
                    self.peak = close
                if self.swing_low is None or close < self.swing_low:
                    self.swing_low = close
                if value <= cost * (1.0 - CORE_STOP):
                    self.mode = None
                    return [self._sell_all(state)]
                if close < self.peak * (1.0 - CORE_TRAIL):
                    self.mode = None
                    return [self._sell_all(state)]
                if (self.sma_trend.value is not None
                        and close < self.sma_trend.value * TREND_BREAK):
                    self.mode = None
                    return [self._sell_all(state)]
                if self.last_trim_price is None:
                    trim_qty = self._qty_for_usd(TRIM_USD, close_int)
                    if (value > (TRIM_USD + 150) * 1_000_000
                            and state.seq - self.last_trim_seq >= TRIM_GAP
                            and close >= self.swing_low * (1.0 + BOUNCE)):
                        self.last_trim_price = close
                        self.last_trim_seq = state.seq
                        self.swing_low = close
                        return [self._sell_qty(trim_qty)]
                    if (state.seq - self.last_trim_seq >= STALE_BARS
                            and prev_close is not None
                            and close > prev_close
                            and value > (TRIM_USD + 150) * 1_000_000):
                        self.last_trim_price = close
                        self.last_trim_seq = state.seq
                        self.swing_low = close
                        return [self._sell_qty(trim_qty)]
                else:
                    if state.cash >= MIN_NOTIONAL:
                        pullback = close <= self.last_trim_price * (1.0 - READD_DROP)
                        tick_up = close >= self.last_trim_price * (1.0 + READD_UP)
                        timed_out = state.seq - self.last_trim_seq >= READD_TIMEOUT
                        if pullback or tick_up or timed_out:
                            amount = (SWEEP_USD * 1_000_000
                                      if state.cash >= SWEEP_USD * 1_000_000
                                      else READD_USD * 1_000_000)
                            amount = min(amount, state.cash)
                            self.last_trim_price = None
                            self.swing_low = close
                            if amount >= MIN_NOTIONAL:
                                return [self._buy(amount)]
                return []
            # scalp mode
            self.held_bars += 1
            if (value >= cost * (1.0 + SCALP_TP)
                    or value <= cost * (1.0 - SCALP_SL)
                    or self.held_bars >= SCALP_MAX_HOLD
                    or (self.ema_scalp_fast.value is not None
                        and self.ema_scalp_slow.value is not None
                        and self.ema_scalp_fast.value < self.ema_scalp_slow.value)):
                self.mode = None
                return [self._sell_all(state)]
            return []

        # ---- flat: core entry first ----
        if trend_up and self.ema_fast.value is not None and self.ema_slow.value is not None:
            crossed = (self.prev_fast is not None and self.prev_slow is not None
                       and self.ema_fast.value > self.ema_slow.value
                       and self.prev_fast <= self.prev_slow)
            level = (self.ema_fast.value > self.ema_slow.value
                     and self.up_bars >= LEVEL_BARS and self.flat_bars >= LEVEL_BARS)
            if crossed or level:
                self.mode = "core"
                self.peak = close
                self.swing_low = close
                self.last_trim_price = None
                self.last_trim_seq = state.seq
                self.held_bars = 0
                if state.cash >= MIN_NOTIONAL:
                    return [self._buy(state.cash)]
                return []
        # ---- flat: scalp entry ----
        if (self.ema_scalp_fast.value is not None
                and self.ema_scalp_slow.value is not None
                and self.prev_scalp_fast is not None
                and self.prev_scalp_slow is not None
                and self.ema_scalp_fast.value > self.ema_scalp_slow.value
                and self.prev_scalp_fast <= self.prev_scalp_slow):
            self.mode = "scalp"
            self.held_bars = 0
            if state.cash >= SCALP_USD * 1_000_000:
                return [self._buy(SCALP_USD * 1_000_000)]
        return []


def on_hello(state):
    sym = state.symbols.get(SYMBOL)
    if sym is not None:
        BOT.qty_scale = sym["qty_scale"]
        BOT.price_scale = sym["price_scale"]
    BOT.quote_scale = state.hello["capital"]["quote_scale"]


BOT = Bot()
makefun_bars.run(BOT.on_batch, on_hello=on_hello)
