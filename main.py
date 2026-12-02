"""Pyramid Breakout Rider for the stocks-race-24h-20261202-0400 bounty.

A long-only bot for the four tokenized US stocks (NVDAX, QQQX, SPYX, TSLAX)
on 1-minute bars, speaking agent-fun/bars-replay/v1 through the kit's SDK
shim in vendor/ (a byte-identical copy of the kit's makefun_bars.py).

Idea (see STUDY.md for the evidence): on this market a 1-minute bar is
mostly noise — the kit's own fast baselines (EMA cross, RSI-Bollinger, ADX,
24-bar rotation) all lose $30-65 on the dev window, because a full round
trip costs ~42 bps and the noise whipsaws them. The money sits in a few
slow grinds (NVDAX +3.7% in four pre-market hours on the dev day, TSLAX
+1% over the US session). So the bot rides only real breakouts, scales
into them, banks the gain in tranches, and otherwise sits in cash:

  * Pyramid leg (the money leg). Entry on a new 240-bar high. Up to three
    scale-in adds of 25% of equity each, one per +0.50% above the last buy,
    capped at 50% of equity per symbol. Take-profit in three tranches of a
    quarter of the position at +0.60% / +1.20% / +1.80% over cost. The rest
    trails 1.00% below its peak close. After a take-profit, a pullback to
    0.50% below the peak while the 240-bar return is still positive re-adds
    a tranche and re-arms the take-profit ladder. Full exit cools the
    symbol down for 30 bars.
  * Fallback leg (the guardrail leg). The race pays only entries with at
    least 20 filled trades, and a choppy day offers the pyramid almost no
    entry. So while fewer than 20 trades have filled and the bar is past
    600, a small 3%-of-equity leg buys the strongest mild trend (a new
    60-bar high, or a 240-bar return over +0.30%), takes half off at
    +0.40%, trails 0.80%, and never holds more than 90 bars. It costs
    little on trending days (it barely fires) and buys the trade count on
    choppy ones.

Everything is integer math (cross-multiplied comparisons, no floats, no
clock, no network, no files, no randomness), so two runs on the same bars
give the same orders. Orders are decided on a batch and fill at the next
bar's open; buys are budgeted against the cash left in the same reply, so
a sell's proceeds never fund a buy of the same reply.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "vendor"))
import makefun_bars

# --- pyramid leg -----------------------------------------------------------
K_BREAKOUT = 240          # a new high over this many recorded closes
TRAIL_BPS = 100           # 1.00% below the peak close
ADD_STEP_BPS = 50         # +0.50% above the last buy to add a tranche
N_ADDS = 3                # scale-in adds after the entry
TP_STEPS_BPS = (60, 120, 180)   # +0.60% / +1.20% / +1.80% over cost
TP_NUM = 1                # each take-profit sells a quarter of the position
TP_DEN = 4
SIZE_BPS = 2500           # 25% of equity per tranche
MAX_SLIP_BPS = 200        # 2.00% from the latest close
LAST_ENTRY_BAR = 1400     # no new pyramid entries after this bar
COOLDOWN_BARS = 30        # bars a symbol rests after a full exit

# --- fallback leg (guardrail insurance) ------------------------------------
FB_ARM_BAR = 600          # earliest bar it may enter
FB_MIN_TRADES = 20        # it only arms while fewer trades have filled
FB_SIZE_BPS = 300         # 3% of equity per fallback entry
FB_K = 60                 # new high over this many closes, or ...
FB_RET_BPS = 30           # ... a 240-bar return over +0.30%
FB_TP_BPS = 40            # take half off at +0.40% over cost
FB_TRAIL_BPS = 80         # 0.80% below the peak close
FB_MAX_HOLD = 90          # bars; never holds longer
FB_LAST_ENTRY_BAR = 1380
FB_MAX_CONCURRENT = 2     # fallback positions open at once

BPS = 10_000


class Sym:
    """One symbol's state machine: mode None, 'pyr' or 'fb'."""

    __slots__ = ("mode", "peak", "adds", "tp_idx", "last_buy", "entry_bar",
                 "cool_until", "tp_done", "closes")

    def __init__(self):
        self.mode = None
        self.peak = 0
        self.adds = 0
        self.tp_idx = 0
        self.last_buy = 0
        self.entry_bar = -1
        self.cool_until = -1
        self.tp_done = False
        self.closes = []  # recorded closes, oldest first


SYMS = {}
FILLED_TRADES = [0]


def _ret_bps(closes, n):
    """The return over the last n recorded closes, in bps, or None."""
    if len(closes) <= n:
        return None
    then = closes[-1 - n]
    now = closes[-1]
    if then == 0:
        return None
    return (now - then) * BPS // then


def _is_new_high(closes, k):
    """True when the latest close beats every one of the k before it."""
    if len(closes) <= k:
        return False
    latest = closes[-1]
    for c in closes[-1 - k:-1]:
        if c >= latest:
            return False
    return True


def on_batch(state, batch):
    for fill in batch.get("fills", []):
        if fill.get("status") == "filled":
            FILLED_TRADES[0] += 1
    if state.warming_up:
        return []

    orders = []
    cash_left = state.cash
    spent = {}  # symbol -> quote units of buys already sent this reply

    def fb_open_now():
        # Counted live, so a fallback exit earlier in this same reply frees
        # its slot for an entry later in the reply.
        return sum(1 for s in SYMS.values() if s.mode == "fb")

    for sym in state.hello["symbols"]:
        name = sym["symbol"]
        s = SYMS.setdefault(name, Sym())
        close = state.close(name)
        if close is None:
            continue
        s.closes.append(close)
        held = state.positions.get(name)

        if held is None:
            if s.mode is not None:
                s.mode = None
            if state.seq >= LAST_ENTRY_BAR or state.seq <= s.cool_until:
                continue
            # Pyramid entry: a new 240-bar high.
            if _is_new_high(s.closes, K_BREAKOUT):
                amt = min(state.equity * SIZE_BPS // BPS, cash_left,
                          state.weight_room(name))
                if amt >= int(state.hello["fees"]["min_notional_quote_units"]):
                    orders.append({"side": "buy", "symbol": name,
                                   "notional_quote_units": amt,
                                   "max_slippage_bps": MAX_SLIP_BPS})
                    cash_left -= amt
                    spent[name] = spent.get(name, 0) + amt
                    s.mode = "pyr"
                    s.peak = close
                    s.adds = 0
                    s.tp_idx = 0
                    s.last_buy = close
                    s.entry_bar = state.seq
                continue
            # Fallback entry: only while short of the 20-trade bar.
            if (FILLED_TRADES[0] < FB_MIN_TRADES
                    and FB_ARM_BAR <= state.seq < FB_LAST_ENTRY_BAR
                    and fb_open_now() < FB_MAX_CONCURRENT):
                sig = _is_new_high(s.closes, FB_K)
                if not sig:
                    r = _ret_bps(s.closes, K_BREAKOUT)
                    sig = r is not None and r > FB_RET_BPS
                if sig:
                    amt = min(state.equity * FB_SIZE_BPS // BPS, cash_left,
                              state.weight_room(name))
                    if amt >= int(state.hello["fees"]["min_notional_quote_units"]):
                        orders.append({"side": "buy", "symbol": name,
                                       "notional_quote_units": amt,
                                       "max_slippage_bps": MAX_SLIP_BPS})
                        cash_left -= amt
                        spent[name] = spent.get(name, 0) + amt
                        s.mode = "fb"
                        s.peak = close
                        s.adds = 0
                        s.tp_idx = 0
                        s.last_buy = close
                        s.entry_bar = state.seq
                        s.tp_done = False
            continue

        # --- a position is held: manage it by its mode ---
        qty = held.qty
        cost = held.cost
        if close > s.peak:
            s.peak = close
        value = state.value(name, qty)

        if s.mode == "fb":
            if not s.tp_done and value * BPS >= cost * (BPS + FB_TP_BPS):
                q = qty // 2
                if q > 0:
                    orders.append({"side": "sell", "symbol": name, "qty": q,
                                   "max_slippage_bps": MAX_SLIP_BPS})
                    s.tp_done = True
                    continue
            if (close * BPS < s.peak * (BPS - FB_TRAIL_BPS)
                    or state.seq - s.entry_bar >= FB_MAX_HOLD):
                orders.append({"side": "sell", "symbol": name, "qty": qty,
                               "max_slippage_bps": MAX_SLIP_BPS})
                s.mode = None
            continue

        # Pyramid mode.
        if s.mode != "pyr":
            s.mode = "pyr"
        if (s.adds < N_ADDS
                and close * BPS >= s.last_buy * (BPS + ADD_STEP_BPS)):
            room = state.weight_room(name) - spent.get(name, 0)
            amt = min(state.equity * SIZE_BPS // BPS, cash_left, room)
            if amt >= int(state.hello["fees"]["min_notional_quote_units"]):
                orders.append({"side": "buy", "symbol": name,
                               "notional_quote_units": amt,
                               "max_slippage_bps": MAX_SLIP_BPS})
                cash_left -= amt
                spent[name] = spent.get(name, 0) + amt
                s.adds += 1
                s.last_buy = close
                continue
        if (s.tp_idx < len(TP_STEPS_BPS)
                and value * BPS >= cost * (BPS + TP_STEPS_BPS[s.tp_idx])):
            q = qty * TP_NUM // TP_DEN
            if q > 0:
                orders.append({"side": "sell", "symbol": name, "qty": q,
                               "max_slippage_bps": MAX_SLIP_BPS})
                s.tp_idx += 1
                continue
        if close * BPS < s.peak * (BPS - TRAIL_BPS):
            orders.append({"side": "sell", "symbol": name, "qty": qty,
                           "max_slippage_bps": MAX_SLIP_BPS})
            s.cool_until = state.seq + COOLDOWN_BARS
            s.mode = None
            continue
        if s.tp_idx > 0:
            r = _ret_bps(s.closes, K_BREAKOUT)
            if (r is not None and r > 0
                    and close * BPS <= s.peak * (BPS - ADD_STEP_BPS)):
                room = state.weight_room(name) - spent.get(name, 0)
                amt = min(state.equity * SIZE_BPS // BPS, cash_left, room)
                if amt >= int(state.hello["fees"]["min_notional_quote_units"]):
                    orders.append({"side": "buy", "symbol": name,
                                   "notional_quote_units": amt,
                                   "max_slippage_bps": MAX_SLIP_BPS})
                    cash_left -= amt
                    spent[name] = spent.get(name, 0) + amt
                    s.last_buy = close
                    s.tp_idx = 0

    return orders


makefun_bars.run(on_batch)
