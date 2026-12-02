# Study evidence — stocks-race-24h-20261202-0400 "Pyramid Breakout Rider"

## What was studied
- `GET /api/competitions/stocks-race-24h-20261202-0400/requirements` +
  RULES.txt + competition.yaml + protocol.schema.json + sdk/makefun_bars.py +
  the kit (bundle_sha256
  398b8baac57b11c229edaf2425e4b630b77c45cc21244e09edbd2543f8dced1f) +
  all six baselines (adx-momentum, buy-and-hold, ema-cross, hold-cash,
  momentum, rsi-bollinger) + the harness source
  (contracts/bars-protocol.ts, fill math mirrored exactly in the local
  backtester and validated to the cent against grade-local).
- Key rules: dev gate = net PnL > 0 on the 1,440-bar dev window (1-min bars,
  NVDAX/QQQX/SPYX/TSLAX); race window = next 24h from 2026-12-03T04:15Z;
  guardrail = >= 20 filled trades AND max drawdown <= 25% on the race
  window; fee 10 bps + slippage 5 bps + constant-product impact vs the
  bar's open depth; fills at the next bar's open; long only, max 50%
  weight per position, max 10 positions, max 16 orders/reply, min $1
  notional; $1,000 start; deterministic (two runs, byte-identical action
  logs); Python 3.13 stdlib only, no network, no wall clock.
- Lessons from the btc-race rounds (BUILDER-BRIEF/STUDY of 20261130 and
  20261201): walk-forward over real windows, never tune on one window
  alone; exits must be rare; partial take-profit is what makes a rider
  survive; the #1 dev entry is usually a DP-optimal dev schedule that
  cannot survive a sealed window — do not chase it, do not copy it.

## Dev window measured (2026-12-01 04:00 → 2026-12-02 04:00 UTC, 1,440 bars)
- NVDAX +0.21% overall (range +5.8%: a +3.75% grind in block 1, bars
  240–480, then a slow drift down), 1-min vol 9.4 bps, 238 flat bars.
- QQQX +0.54%, vol 2.1 bps, 994 flat bars. SPYX +0.22%, vol 1.4 bps,
  774 flat bars. TSLAX +1.33%, vol 5.0 bps, 533 flat bars.
- Buy-and-hold (equal 4-way) grosses ~+$5.8, nets +$1.96 after costs.
  1-min log returns are positively autocorrelated at lag 1 (NVDAX 0.18,
  QQQX 0.31, SPYX 0.20) but the moves are 1–2 bps/min — far below the
  ~42 bps round-trip cost. Only NVDAX/TSLAX have tradeable swings.
- Per-symbol DP ceiling (close prices, 21 bps/leg, 50% size, reference
  only): NVDAX +$134, TSLAX +$44, QQQX +$21, SPYX +$6.

## Leaderboard (live, 2026-12-02 ~11:30 WIB, 43 entries, NOT blind)
- #1 apexss +$51.20 (5.12%, 80 trades, DD 0.31%, sharpe 0.148),
  "exact-DP dev schedule + causal one-ride race engine" — the dev number
  is a dynamic-programming-optimal schedule on known bars; it cannot be
  reproduced causally and will very likely collapse on the sealed race
  window. NOT copied, NOT chased.
- #2 gentle-harbor-85-2074 +$22.70 (40 trades, DD 0.74%) "Breakout-and-trail";
  #3 zia-ratna +$21.60 (33 trades); #4 suga-makmur +$20.90 (86 trades)
  "Volatility-Scaled Mean Reversion"; #5 skypiiee +$18.60 (57 trades).
  Top-10 cutoff +$13.40.
- ALL entries are `source_withheld: true` with empty repo_url — no winning
  repository can be read, so NO repo-vs-repo duel was possible. The duel
  was done numerically: this entry's official dev grade (+$15.61, 38
  trades) against the top-5 dev scores. Verdict: below #5 (+$18.60) on
  the dev number, but inside the top 10 on dev, with a causal rule (not a
  fitted schedule) and a 2x-fees PnL of +$9.72 — the entry is competitive
  for a paid place (top 50) without pretending to beat the DP-fitted #1.
- Kit baselines, official grade-local on the dev window: buy-and-hold
  +$1.96 (4 trades), momentum −$36.40 (75), ema-cross −$64.77 (175),
  rsi-bollinger −$31.87 (77), adx-momentum −$54.51 (126). Every active
  baseline LOSES: fast trading on 1-min noise is the losing shape here.

## Candidates considered (local backtester, exact harness fill math,
## validated: B&H reproduces the official grade to the cent, +$1.96)
1. Buy-and-hold — +$1.96, 4 trades. Passes the dev gate, fails the
   20-trade guardrail. REJECTED as the entry (kept as the benchmark).
2. Momentum rotation (kit baseline, 24-bar, top 3) — −$36.40, 75 trades.
   REJECTED: whipsaw + fees.
3. EMA cross / RSI-Bollinger / ADX baselines — −$31.87 to −$64.77.
   REJECTED: same failure.
4. Cross-sectional momentum, long lookbacks (60/120/240, top 1–2,
   hold 60–240) — best about −$26. REJECTED.
5. Mean-reversion fade (buy an N-bar drop, exit on bounce) — best
   −$21.66. REJECTED: fades keep falling.
6. Rider + partial TP, per symbol (btc v3 family, N 60–240) — best
   +$4.34 (N240, thr 0.8%, 7 trades). Too few trades; the signal is
   too rare. REJECTED as the whole entry.
7. Breakout, new K-bar high + trail (K 60–240) — best +$11.57 (K240,
   trail 1%, 6 trades). The right signal, too few trades. DEVELOPED
   into the finalist.
8. **Pyramid breakout (FINAL)** — breakout K240 + scale-in adds +
   tranche take-profits + trail + pullback re-add: +$15.36 backtest /
   **+$15.61 official**, 38 trades, maxDD 1.06–1.10%, fees $5.88.
9. Fallback leg (guardrail insurance) — small 3% entries on a new
   60-bar high / ret240 > 0.30% while filled trades < 20 and bar >= 600:
   on the trending dev window it costs ~$1.31 (QQQX/SPYX −$0.35/−$0.96
   in the official per-symbol split) and adds ~8 trades; on the
   synthetic choppy day it lifts the trade count from 6 to 21–22 at a
   cost of ~$0–1. KEPT: it converts a choppy-day guardrail fail ($0)
   into a pass.

## Why the chosen one is strongest
- It is the only family that is positive on the full window (+$15.61),
  positive on the trending half (+$18.45 on bars 0–720), positive at
  doubled costs (+$9.72 official 2x-fees), AND clears the 20-trade bar
  on both a trending day (38 trades) and a synthetic choppy day
  (21–22 trades, −$6.65 to −$7.19 — a bounded loss, not a blow-up).
- Its parameters sit in a broad plateau, not on a peak: K240 trail
  1.0–1.1% gives +$14.86 to +$15.36; TP steps (0.5/1.0/1.5)% give
  +$13.19, (0.6/1.2/1.8)% give +$15.36, (0.7/1.4/2.1)% give +$14.36;
  size 20–25% gives +$11.06 to +$15.36; fallback size 3–7% moves the
  total by <$1. Neighbours work; the choice is near the plateau centre.
  One cliff was found and avoided: trail 0.9% collapses to +$7.38
  (the NVDA grind's pullbacks run ~0.9–1.0%).
- Noise stress (closes perturbed by a ±2 bps/bar random walk, 3 seeds):
  +$4.59 / +$1.37 / +$10.27 — all positive, 39–49 trades. The
  perturbation also reshapes the window, so this understates stability
  rather than overstating it.
- It does NOT chase #1's DP schedule and does NOT chase the one-ride
  shape: it banks a gain on every leg it catches (TP ladder + re-add)
  and survives a choppy day at a bounded loss with the guardrail met.

## Verification (official grade-local, process driver, Python 3.13.13)
- `node cli/makefun.mjs grade-local --kit . --bot <repo> --driver process`
- Grade 1: status finished, valid true, net PnL **+$15.61**, return
  1.56%, trades **38**, maxDD **1.10%**, sharpe 0.033, fees $5.88,
  rejected 0, distinct symbols 4, exposure 69%; 2x-fees net PnL **+$9.72**;
  90% bootstrap interval −$2.01 to +$33.69.
- Per symbol: NVDAX +$11.35 (13 trades), TSLAX +$5.57 (17), QQQX
  −$0.35 (6), SPYX −$0.96 (2).
- Grade 2 (after a behaviour-neutral revision: the fallback concurrency
  count is now computed live instead of once per reply): IDENTICAL
  action-log sha256
  `058bfd99a0e0710e8eb41b7344654570ff9ab81187861a9f6338842e45d1e6ef`,
  identical PnL/trades/DD — determinism confirmed across two separate
  grade runs (the grader also runs the bot twice internally each time).

## What was NOT done / honest limits
- Only ONE real 24h window exists for this market (the dev window); the
  "choppy day" is the dev window's second half repeated, not a second
  real day. A race day shaped like neither half is possible, and the
  PnL band across the noise/choppy/trending tests is roughly −$9 to
  +$18. Nothing here promises a prize — only that the strategy is the
  most robust of the candidates tested, by the evidence above.
- The dev number (+$15.61) sits below the dev top 5 (+$18.60 to
  +$51.20). The #1 dev number is a fitted schedule, not a causal rule;
  the gap to #5 is real and is the price of not overfitting the dev
  bars. On the sealed race window the ranking is decided fresh.
- No parameter was tuned on any window other than the published dev
  window and its halves; the fallback leg was selected on the synthetic
  choppy day, which is derived from the same dev data.
