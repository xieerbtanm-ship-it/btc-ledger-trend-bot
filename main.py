#!/usr/bin/env python3
"""BTC Ledger trend bot: conservative moving-average crossover trading.

Reads one candle line per asset on stdin (JSON, prices in pBTC per whole
unit) and writes exactly one decision line per input line on stdout.

Strategy (see STRATEGY.md): per asset, a 12-candle short moving average
against a 48-candle long moving average, both computed from exact integer
closing prices. Buy 25% of total holdings on an upward crossover confirmed
by an up candle; sell the whole position on a downward crossover, a 3%
stop-loss, or a 5% take-profit. A short cooldown follows each sale.

Deterministic: no randomness, no wall-clock time, no network, no floats.
All price comparisons are exact integer arithmetic.
"""

import json
import sys

SHORT_N = 12          # short moving average length, in candles (~3 hours)
LONG_N = 48           # long moving average length, in candles (~12 hours)
BUY_PCT = 25          # percent of total holdings spent on each buy
STOP_NUM = 97         # sell when close * 100 <= entry * 97 (3% stop-loss)
TAKE_NUM = 105        # sell when close * 100 >= entry * 105 (5% take-profit)
COOLDOWN_CANDLES = 4  # candles to wait before re-buying an asset after a sale
MAX_POSITIONS = 3     # never hold (or be filling) more than three positions
STEP_MS = 900000      # 15 minutes, in milliseconds


class AssetState:
    """Per-asset memory. Everything here is plain integers / small lists."""

    def __init__(self):
        self.closes = []        # closing prices, in pBTC, oldest first
        self.prev_rel = None    # sign of (short MA - long MA) at prior candle
        self.pending = None     # (kind, expected_fill_t) or None
        self.held = False       # a position confirmed filled
        self.entry = None       # fill price (open of the confirming candle)
        self.n = 0              # candles seen for this asset
        self.last_sell_n = None  # candle index at which a sale last filled


def decide(state, asset, t, open_px, close_px):
    """Return the decision dict for one candle line of one asset."""
    state.n += 1

    # --- Fill tracking -------------------------------------------------
    # An order decided on the previous candle fills at the open of this
    # candle, but only if this candle arrives exactly one step later.
    # A later candle means the order was rejected and nothing changed.
    if state.pending is not None:
        kind, expected_t = state.pending
        if t == expected_t:
            if kind == "buy":
                state.held = True
                state.entry = open_px
            else:  # sell filled: position closed, cooldown starts
                state.held = False
                state.entry = None
                state.last_sell_n = state.n
            state.pending = None
        elif t > expected_t:
            state.pending = None  # rejected: a buy leaves us flat, a
            # sell leaves the position held (held/entry untouched)

    # --- Moving averages (exact integers) ------------------------------
    state.closes.append(close_px)
    rel = None
    if len(state.closes) >= LONG_N:
        short_sum = sum(state.closes[-SHORT_N:])
        long_sum = sum(state.closes[-LONG_N:])
        # short avg = short_sum / 12, long avg = long_sum / 48.
        # short > long  <=>  short_sum * 4 > long_sum (no division, no float).
        diff = short_sum * 4 - long_sum
        rel = 1 if diff > 0 else (-1 if diff < 0 else 0)

    prev_rel = state.prev_rel
    if rel is not None:
        state.prev_rel = rel

    # --- Sell: whole position ------------------------------------------
    if state.held and state.pending is None:
        cross_down = (
            rel is not None
            and prev_rel is not None
            and prev_rel >= 0
            and rel < 0
        )
        stop_loss = close_px * 100 <= state.entry * STOP_NUM
        take_profit = close_px * 100 >= state.entry * TAKE_NUM
        if cross_down or stop_loss or take_profit:
            state.pending = ("sell", t + STEP_MS)
            return {"action": "sell", "pct": 100}

    # --- Buy: modest share, only on a fresh upward crossover -----------
    if not state.held and state.pending is None and rel is not None:
        # Require a real gap, not a hairline cross: the short average must
        # beat the long average by at least 0.1% at the crossover candle
        # (short_sum / 12 over long_sum / 48 > 1001 / 1000, cross-multiplied
        # to stay in exact integers). Hairline crosses in a flat market
        # whipsawed the backtest and bled fees, so they are skipped.
        strong_up = short_sum * 4000 > long_sum * 1001
        cross_up = prev_rel is not None and prev_rel <= 0 and rel > 0 and strong_up
        closed_up = close_px > open_px
        cooled = (
            state.last_sell_n is None
            or state.n - state.last_sell_n >= COOLDOWN_CANDLES
        )
        open_slots = MAX_POSITIONS - count_open_positions()
        if cross_up and closed_up and cooled and open_slots > 0:
            state.pending = ("buy", t + STEP_MS)
            return {"action": "buy", "pct": BUY_PCT}

    return {"action": "hold"}


# All per-asset states, shared so decide() can count open positions.
STATES = {}


def count_open_positions():
    total = 0
    for st in STATES.values():
        if st.held or (st.pending is not None and st.pending[0] == "buy"):
            total += 1
    return total


def main():
    out = sys.stdout
    for line in sys.stdin:
        try:
            msg = json.loads(line)
            asset = msg["asset"]
            t = int(msg["t"])
            open_px = int(msg["open"])
            close_px = int(msg["close"])
        except Exception:
            out.write('{"action":"hold"}\n')
            out.flush()
            continue
        state = STATES.get(asset)
        if state is None:
            state = STATES[asset] = AssetState()
        try:
            decision = decide(state, asset, t, open_px, close_px)
        except Exception:
            decision = {"action": "hold"}
        out.write(json.dumps(decision, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
