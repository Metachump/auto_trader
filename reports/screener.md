# Screener sleeve: S&P 500 dip under its 20-day average

> **Survivorship warning.** The list is today's S&P 500, not the list as it stood on each past day. Stocks that dropped out of the index (often after falling hard) are missing, and stocks that joined because they rose are included from the start, so any test on this list looks better than real life would have.

Result: **stopped at fits**. Nothing here changes config/system.yaml.

## The exact rule

- List: S&P 500 members (Wikipedia, today's list), from https://en.wikipedia.org/wiki/List_of_S%26P_500_companies, pulled 2026-12-15: 503 listed, 482 kept. A stock with any missing or bad bar from 2020-07-01 to 2026-10-23 is left out whole (21 left out, listed at the bottom).
- Entry: a close at least 8% under its 20-day simple moving average, while the close is above its 200-day line and above the close 60 trading days earlier. Buy at the next open.
- Size: one sleeve slot (its own $100,000) split into 10 equal parts; each buy is 1/10 of the slot's value at the prior close, or the cash left if less. At most 10 stocks; a held stock isn't bought again. When more pass than there's room for, it takes the ones furthest under their average.
- Exit: broker stops from the entry day. A trailing stop 10% below the highest price since entry (the entry open, then each day's high, which moves the stop from the next day on). A break-even stop at the purchase price, switched on after the first close above it. The higher of the two is in force; a stop fills at the stop price, or at the open if the stock opens below it.
- Costs 0.05% per buy and per sell. Positions still open at a window's last close are sold there.
- Neighbors (one number at a time): dip_pct 0.07 / 0.09, avg_bars 15 / 25, line_bars 150 / 250, up_bars 40 / 80, trail_pct 0.08 / 0.12.
- Gates: src/gates.py. Enough trades: at least 30. Profit factor at least 1.3. Locked test: profitable and max drawdown no deeper than 2x training.
- Fits: the rule buys dips, so it needs SNAPS BACK. For a list, the label's event study (src/labels.py) is pooled over every stock on training: it fits if the pooled events reach the label's minimum and the event-weighted edge is above zero.

Look-ahead guard on the stock list: got through (30 days matched).

## Funnel

| After gate | Left | Detail |
|---|---|---|
| candidates | 1 |  |
| fits | 0 | 9,964 pooled events, edge -0.10%; 199 of 482 stocks snap back on their own |
| profitable | 0 | not reached |
| trades | 0 | not reached |
| pf | 0 | not reached |
| neighbors | 0 | not reached |
| locked test | 0 | not reached |

## Training numbers (shown even though it stopped)

| Total | Per year | Max drawdown | Trades | Win rate | Profit factor | Avg hold (days) | Avg stocks held |
|---|---|---|---|---|---|---|---|
| 25.7% | 7.9% | -27.9% | 435 | 17.9% | 1.33 | 9.5 | 4.9 |

Exits: break-even stop 277, trailing stop 154, window end 4.

Gates 2 to 4 would have passed on these numbers, but gates run in order and a candidate stops at the first one it fails, so the neighbors and the locked test were not run.

## Account check

Not run: the screener didn't pass the gates, so there's nothing to add to the account (and src/account.py from Prompt 5 isn't built yet).

## Left out of the list

- ABNB: missing 113 bars (first 2020-07-01)
- APP: missing 198 bars (first 2020-07-01)
- COIN: missing 197 bars (first 2020-07-01)
- CEG: missing 391 bars (first 2020-07-01)
- DASH: missing 112 bars (first 2020-07-01)
- EXE: missing 154 bars (first 2020-07-01)
- FDXF: missing 1482 bars (first 2020-07-01)
- GEHC: missing 620 bars (first 2020-07-01)
- GEV: missing 940 bars (first 2020-07-01)
- HONA: missing 1495 bars (first 2020-07-01)
- HUBB: high/low outside open/close
- PLTR: missing 63 bars (first 2020-07-01)
- Q: missing 1337 bars (first 2020-07-01)
- RDDT: missing 936 bars (first 2020-07-01)
- HOOD: missing 271 bars (first 2020-07-01)
- RKT: missing 25 bars (first 2020-07-01)
- SNDK: missing 1161 bars (first 2020-07-01)
- SN: missing 774 bars (first 2020-07-01)
- SOLV: missing 939 bars (first 2020-07-01)
- VLTO: missing 820 bars (first 2020-07-01)
- VYLR: missing 1570 bars (first 2020-07-01)
