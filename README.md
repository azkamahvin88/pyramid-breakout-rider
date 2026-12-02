# pyramid-breakout-rider

[![make.fun · stocks-race-24h-20261202-0400](https://make.fun/badge/stocks-race-24h-20261202-0400.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400?utm_source=github&utm_medium=readme&utm_campaign=stocks-race-24h-20261202-0400)
[![rank](https://make.fun/badge/stocks-race-24h-20261202-0400/azkamahvin88/pyramid-breakout-rider/rank.svg)](https://make.fun/bounty/stocks-race-24h-20261202-0400/leaderboard)

A long-only trading bot for the make.fun "Race a tokenized stock trading bot
live for 24 hours" bounty ($100 in USDC). It trades the four tokenized US
stocks (NVDAX, QQQX, SPYX, TSLAX) on 1-minute bars against USDC, starting
with $1,000 of paper money.

## Strategy

On this market a 1-minute bar is mostly noise: the kit's own fast baselines
(EMA cross, RSI-Bollinger, ADX, 24-bar rotation) all lose $30–65 on the dev
window, because a full round trip costs ~42 bps in fees, slippage and price
impact. The money sits in a few slow grinds (NVDAX +3.7% in four pre-market
hours on the dev day, TSLAX +1% over the US session). So the bot rides only
real breakouts and otherwise sits in cash:

- **Pyramid leg.** Entry on a new 240-bar high. Up to three scale-in adds of
  25% of equity each, one per +0.50% above the last buy, capped at 50% of
  equity per symbol. Take-profit in three tranches of a quarter of the
  position at +0.60% / +1.20% / +1.80% over cost. The rest trails 1.00%
  below its peak close. After a take-profit, a pullback to 0.50% below the
  peak while the 240-bar return is still positive re-adds a tranche and
  re-arms the ladder.
- **Fallback leg.** The race pays only entries with at least 20 filled
  trades, and a choppy day offers the pyramid almost no entry. While fewer
  than 20 trades have filled and the bar is past 600, a small 3%-of-equity
  leg buys the strongest mild trend (a new 60-bar high, or a 240-bar return
  over +0.30%), takes half off at +0.40%, trails 0.80%, and never holds more
  than 90 bars.

Everything is integer math — no floats, no clock, no network, no files, no
randomness — so two runs on the same bars give the same orders.

## Dev-window results (kit grade-local, official harness)

| window | net PnL | trades | max drawdown |
|--------|--------:|-------:|-------------:|
| dev (2026-12-01 04:00 → 2026-12-02 04:00 UTC) | +$15.61 | 38 | 1.10% |
| dev at 2x fees | +$9.72 | — | — |
| choppy synthetic day (dev 2nd half, repeated) | −$6.65 | 21 | — |

Per symbol on dev: NVDAX +$11.35 (13 trades), TSLAX +$5.57 (17),
QQQX −$0.35 (6), SPYX −$0.96 (2). 90% bootstrap interval on dev net PnL:
−$2.01 to +$33.69.

For comparison, the kit baselines on the same window: buy-and-hold +$1.96,
momentum −$36.40, EMA cross −$64.77, RSI-Bollinger −$31.87, ADX momentum
−$54.51. The dev leaderboard's top 5 sit at +$18.60 to +$51.20; this bot
would sit around #8–11 on dev, and unlike the #1 (+$51.20, "exact-DP dev
schedule") it is a causal rule, not a schedule fitted to the dev bars.

Full study evidence: [STUDY.md](STUDY.md).

## Run it

Python 3.13, standard library only:

```
python3 -P -s main.py
```

It speaks `agent-fun/bars-replay/v1` on stdin/stdout (see
`protocol.schema.json` in the competition kit) via the SDK shim in
`vendor/` (a byte-identical copy of the kit's `sdk/makefun_bars.py`).
