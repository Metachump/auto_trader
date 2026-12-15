# Claude's sleeve ideas

Ten rules that fit the Prompt 1 labels, none a plain RSI(2) dip-buy or plain 50-day breakout. Each is paired with every sleeve ticker that has its label on training and run through src/gates.py. Daily bars. Buy at the next open after the signal close, sell at the next open after the exit close, broker stop counted from the entry day. Enough trades: 15 if the average hold on training is 10 days or less, 6 otherwise. Nothing here goes into the account.

## Count at each stage

| Stage | Ideas | Candidates (idea x ticker) |
|---|---|---|
| proposed | 10 | 125 |
| fits | 10 | 125 |
| profitable | 10 | 76 |
| trades | 9 | 60 |
| pf | 9 | 40 |
| neighbors | 9 | 30 |
| locked test | 7 | 20 |

## Passed every gate

- XLK three_down
- QQQ ten_day_low
- XLI ten_day_low
- XLC ten_day_low
- XLF tight_breakout
- XLC tight_breakout
- SHY tight_breakout
- QQQ six_month_momentum
- XLK six_month_momentum
- XLF six_month_momentum
- XLC six_month_momentum
- SHY six_month_momentum
- QQQ average_stack
- XLK average_stack
- XLC average_stack
- SHY average_stack
- USO average_stack
- QQQ strong_close_breakout
- XLC strong_close_breakout
- XLK uptrend_pause

## 1. Three down closes (snaps back)

Rules: Above its line and 3 lower closes in a row. Exit: a close above the prior day's high, or the 7th close in the trade. Stop 8%.

Settings: `{"down_closes": 3, "max_closes": 7, "stop_pct": 0.08, "line_bars": 200}`

Neighbors: down_closes=2, down_closes=4, max_closes=5, max_closes=10, stop_pct=0.06, stop_pct=0.1, line_bars=150, line_bars=250

Look-ahead guard on SPY: got through (30 days matched). Furthest stage: passed locked test.

| Ticker | Stage reached | Train total | Max DD | Trades (needed) | Avg hold | PF | Worst neighbor | Test total | Test max DD (limit) |
|---|---|---|---|---|---|---|---|---|---|
| SPY | neighbors | 8.2% | -4.1% | 25 (15) | 3.3 | 2.00 | 2.7% | -1.0% | -5.1% (-8.3%) |
| QQQ | neighbors | 19.4% | -4.4% | 24 (15) | 3.1 | 2.86 | 5.9% | -3.6% | -6.9% (-8.9%) |
| IWM | pf | 7.5% | -6.3% | 19 (15) | 3.6 | 1.79 | -11.3% | n/a | n/a (n/a) |
| DIA | fits | -3.5% | -6.7% | 27 (15) | 3.6 | 0.79 | n/a | n/a | n/a (n/a) |
| XLK | passed | 24.2% | -4.0% | 24 (15) | 3.2 | 5.10 | 12.2% | 6.5% | -7.8% (-8.0%) |
| XLE | pf | 19.8% | -13.6% | 31 (15) | 3.4 | 1.50 | -18.7% | n/a | n/a (n/a) |
| XLV | fits | -12.8% | -13.8% | 28 (15) | 4.1 | 0.39 | n/a | n/a | n/a (n/a) |
| XLI | fits | -7.0% | -9.0% | 24 (15) | 3.5 | 0.68 | n/a | n/a | n/a (n/a) |
| XLY | fits | -2.6% | -9.8% | 21 (15) | 2.5 | 0.84 | n/a | n/a | n/a (n/a) |
| XLC | neighbors | 9.3% | -5.0% | 21 (15) | 2.8 | 2.19 | 5.8% | -5.5% | -10.2% (-10.1%) |
| IEF | fits | -1.0% | -3.9% | 19 (15) | 2.9 | 0.84 | n/a | n/a | n/a (n/a) |
| SHY | fits | -1.2% | -1.6% | 20 (15) | 2.5 | 0.28 | n/a | n/a | n/a (n/a) |
| GLD | neighbors | 7.4% | -5.9% | 25 (15) | 3.0 | 2.08 | 2.7% | -6.6% | -15.4% (-11.9%) |
| USO | fits | -0.4% | -14.6% | 17 (15) | 3.4 | 0.98 | n/a | n/a | n/a (n/a) |
| DBC | fits | -5.1% | -7.9% | 18 (15) | 3.1 | 0.67 | n/a | n/a | n/a (n/a) |

## 2. Lower band touch (snaps back)

Rules: Above its line and a close below the 20-day SMA minus 2.0 standard deviations. Exit: a close above the 20-day SMA, or the 10th close. Stop 8%.

Settings: `{"band_bars": 20, "band_sd": 2.0, "max_closes": 10, "stop_pct": 0.08, "line_bars": 200}`

Neighbors: band_bars=15, band_bars=25, band_sd=1.5, band_sd=2.5, max_closes=7, max_closes=15, stop_pct=0.06, stop_pct=0.1, line_bars=150, line_bars=250

Look-ahead guard on SPY: got through (30 days matched). Furthest stage: passed profitable.

| Ticker | Stage reached | Train total | Max DD | Trades (needed) | Avg hold | PF | Worst neighbor | Test total | Test max DD (limit) |
|---|---|---|---|---|---|---|---|---|---|
| SPY | profitable | 2.0% | -6.5% | 7 (15) | 8.1 | 1.35 | n/a | n/a | n/a (n/a) |
| QQQ | fits | -7.2% | -12.9% | 7 (15) | 7.4 | 0.59 | n/a | n/a | n/a (n/a) |
| IWM | fits | -5.8% | -8.6% | 4 (15) | 9.5 | 0.22 | n/a | n/a | n/a (n/a) |
| DIA | profitable | 2.0% | -5.7% | 9 (15) | 9.2 | 1.45 | n/a | n/a | n/a (n/a) |
| XLK | fits | -10.6% | -15.2% | 9 (15) | 6.2 | 0.51 | n/a | n/a | n/a (n/a) |
| XLE | fits | -5.1% | -15.1% | 8 (15) | 7.4 | 0.78 | n/a | n/a | n/a (n/a) |
| XLV | fits | -6.9% | -9.8% | 8 (15) | 9.2 | 0.25 | n/a | n/a | n/a (n/a) |
| XLI | profitable | 8.9% | -4.8% | 10 (15) | 8.1 | 3.31 | n/a | n/a | n/a (n/a) |
| XLY | profitable | 5.5% | -10.2% | 7 (15) | 7.1 | 1.61 | n/a | n/a | n/a (n/a) |
| XLC | profitable | 16.7% | -3.9% | 6 (15) | 5.7 | 10.81 | n/a | n/a | n/a (n/a) |
| IEF | fits | -1.7% | -2.3% | 4 (15) | 10.0 | 0.19 | n/a | n/a | n/a (n/a) |
| SHY | profitable | 0.6% | -0.6% | 5 (15) | 9.2 | 7.97 | n/a | n/a | n/a (n/a) |
| GLD | profitable | 3.3% | -6.0% | 9 (15) | 8.6 | 1.76 | n/a | n/a | n/a (n/a) |
| USO | fits | -7.0% | -13.8% | 6 (15) | 9.0 | 0.61 | n/a | n/a | n/a (n/a) |
| DBC | fits | -3.1% | -10.4% | 6 (15) | 8.5 | 0.62 | n/a | n/a | n/a (n/a) |

## 3. Weak close (snaps back)

Rules: Above its line and the close sits in the bottom 15% of the day's range, (close-low)/(high-low). Exit: a close above the prior day's high, or the 5th close. Stop 6%.

Settings: `{"bottom_frac": 0.15, "max_closes": 5, "stop_pct": 0.06, "line_bars": 200}`

Neighbors: bottom_frac=0.1, bottom_frac=0.2, max_closes=3, max_closes=7, stop_pct=0.04, stop_pct=0.08, line_bars=150, line_bars=250

Look-ahead guard on SPY: got through (30 days matched). Furthest stage: passed neighbors.

| Ticker | Stage reached | Train total | Max DD | Trades (needed) | Avg hold | PF | Worst neighbor | Test total | Test max DD (limit) |
|---|---|---|---|---|---|---|---|---|---|
| SPY | fits | -5.6% | -10.9% | 55 (15) | 3.0 | 0.81 | n/a | n/a | n/a (n/a) |
| QQQ | trades | 8.6% | -15.5% | 52 (15) | 3.1 | 1.25 | n/a | n/a | n/a (n/a) |
| IWM | pf | 14.6% | -8.7% | 39 (15) | 3.0 | 1.51 | -4.7% | n/a | n/a (n/a) |
| DIA | trades | 3.5% | -7.0% | 48 (15) | 3.2 | 1.13 | n/a | n/a | n/a (n/a) |
| XLK | trades | 2.7% | -13.3% | 53 (15) | 3.2 | 1.06 | n/a | n/a | n/a (n/a) |
| XLE | fits | -2.3% | -21.9% | 63 (15) | 3.2 | 0.97 | n/a | n/a | n/a (n/a) |
| XLV | fits | -9.4% | -11.5% | 47 (15) | 3.5 | 0.73 | n/a | n/a | n/a (n/a) |
| XLI | trades | 8.0% | -6.7% | 60 (15) | 3.0 | 1.25 | n/a | n/a | n/a (n/a) |
| XLY | fits | -7.6% | -16.4% | 42 (15) | 3.3 | 0.77 | n/a | n/a | n/a (n/a) |
| XLC | neighbors | 34.4% | -9.2% | 55 (15) | 3.0 | 2.01 | 29.0% | -2.9% | -6.4% (-18.3%) |
| IEF | fits | -0.4% | -4.2% | 42 (15) | 3.1 | 0.97 | n/a | n/a | n/a (n/a) |
| SHY | fits | -2.8% | -3.5% | 63 (15) | 2.9 | 0.51 | n/a | n/a | n/a (n/a) |
| GLD | trades | 7.5% | -7.8% | 60 (15) | 2.9 | 1.27 | n/a | n/a | n/a (n/a) |
| USO | trades | 15.6% | -24.2% | 45 (15) | 2.9 | 1.20 | n/a | n/a | n/a (n/a) |
| DBC | trades | 9.6% | -16.6% | 44 (15) | 3.1 | 1.25 | n/a | n/a | n/a (n/a) |

## 4. 10-day low in an uptrend (snaps back)

Rules: Above its line and the lowest close of the last 10 days, counting that day. Exit: a close above the 10-day SMA, or the 10th close. Stop 8%.

Settings: `{"low_bars": 10, "exit_sma": 10, "max_closes": 10, "stop_pct": 0.08, "line_bars": 200}`

Neighbors: low_bars=7, low_bars=15, exit_sma=7, exit_sma=15, max_closes=7, max_closes=15, stop_pct=0.06, stop_pct=0.1, line_bars=150, line_bars=250

Look-ahead guard on SPY: got through (30 days matched). Furthest stage: passed locked test.

| Ticker | Stage reached | Train total | Max DD | Trades (needed) | Avg hold | PF | Worst neighbor | Test total | Test max DD (limit) |
|---|---|---|---|---|---|---|---|---|---|
| SPY | trades | 2.3% | -12.0% | 21 (15) | 5.4 | 1.13 | n/a | n/a | n/a (n/a) |
| QQQ | passed | 22.0% | -8.4% | 21 (15) | 5.7 | 2.37 | 0.7% | 4.2% | -10.0% (-16.7%) |
| IWM | fits | -8.2% | -18.9% | 19 (15) | 6.1 | 0.73 | n/a | n/a | n/a (n/a) |
| DIA | fits | -0.4% | -9.5% | 21 (15) | 6.0 | 0.98 | n/a | n/a | n/a (n/a) |
| XLK | pf | 16.1% | -9.1% | 24 (15) | 5.1 | 1.60 | -1.9% | n/a | n/a (n/a) |
| XLE | fits | -10.4% | -23.8% | 30 (15) | 6.0 | 0.83 | n/a | n/a | n/a (n/a) |
| XLV | trades | 1.4% | -6.5% | 28 (15) | 5.3 | 1.07 | n/a | n/a | n/a (n/a) |
| XLI | passed | 13.1% | -8.7% | 25 (15) | 5.9 | 1.57 | 8.1% | 11.3% | -7.2% (-17.5%) |
| XLY | fits | -3.1% | -16.2% | 24 (15) | 4.8 | 0.86 | n/a | n/a | n/a (n/a) |
| XLC | passed | 11.5% | -4.8% | 17 (15) | 4.8 | 2.85 | 8.1% | 0.4% | -6.5% (-9.5%) |
| IEF | fits | -1.3% | -4.4% | 15 (15) | 6.7 | 0.81 | n/a | n/a | n/a (n/a) |
| SHY | fits | -1.3% | -1.7% | 22 (15) | 4.5 | 0.39 | n/a | n/a | n/a (n/a) |
| GLD | trades | 3.0% | -8.3% | 24 (15) | 6.2 | 1.27 | n/a | n/a | n/a (n/a) |
| USO | pf | 13.9% | -19.6% | 19 (15) | 5.4 | 1.40 | -11.0% | n/a | n/a (n/a) |
| DBC | trades | 4.0% | -10.8% | 15 (15) | 6.5 | 1.22 | n/a | n/a | n/a (n/a) |

## 5. Sharp 5-day drop (snaps back)

Rules: Above its line and the close is at least 4% below the close 5 days earlier. Exit: a close above the 5-day SMA, or the 10th close. Stop 8%.

Settings: `{"drop_pct": 0.04, "drop_bars": 5, "exit_sma": 5, "max_closes": 10, "stop_pct": 0.08, "line_bars": 200}`

Neighbors: drop_pct=0.03, drop_pct=0.05, drop_bars=4, drop_bars=6, exit_sma=3, exit_sma=7, max_closes=7, max_closes=15, stop_pct=0.06, stop_pct=0.1, line_bars=150, line_bars=250

Look-ahead guard on SPY: got through (30 days matched). Furthest stage: passed neighbors.

| Ticker | Stage reached | Train total | Max DD | Trades (needed) | Avg hold | PF | Worst neighbor | Test total | Test max DD (limit) |
|---|---|---|---|---|---|---|---|---|---|
| SPY | profitable | 0.8% | -3.3% | 2 (15) | 4.5 | 1.79 | n/a | n/a | n/a (n/a) |
| QQQ | fits | -2.0% | -10.4% | 10 (15) | 3.7 | 0.83 | n/a | n/a | n/a (n/a) |
| IWM | profitable | 9.6% | -2.1% | 7 (15) | 3.6 | 19.45 | n/a | n/a | n/a (n/a) |
| DIA | profitable | 2.1% | -0.9% | 2 (15) | 3.0 | inf | n/a | n/a | n/a (n/a) |
| XLK | profitable | 4.8% | -8.6% | 12 (15) | 3.7 | 1.43 | n/a | n/a | n/a (n/a) |
| XLE | pf | 12.2% | -15.9% | 22 (15) | 3.5 | 1.33 | -2.7% | n/a | n/a (n/a) |
| XLV | profitable | 2.3% | -3.4% | 3 (15) | 3.7 | 3.73 | n/a | n/a | n/a (n/a) |
| XLI | profitable | 5.4% | -2.8% | 4 (15) | 3.5 | inf | n/a | n/a | n/a (n/a) |
| XLY | fits | -0.9% | -9.3% | 8 (15) | 3.1 | 0.89 | n/a | n/a | n/a (n/a) |
| XLC | profitable | 3.2% | -1.6% | 4 (15) | 3.5 | 8.56 | n/a | n/a | n/a (n/a) |
| IEF | fits | 0.0% | 0.0% | 0 (15) | nan | nan | n/a | n/a | n/a (n/a) |
| SHY | fits | 0.0% | 0.0% | 0 (15) | nan | nan | n/a | n/a | n/a (n/a) |
| GLD | fits | -4.0% | -7.9% | 4 (15) | 4.5 | 0.17 | n/a | n/a | n/a (n/a) |
| USO | neighbors | 44.5% | -13.1% | 22 (15) | 3.1 | 2.80 | 18.3% | -4.3% | -18.6% (-26.2%) |
| DBC | profitable | 13.9% | -5.1% | 7 (15) | 3.4 | 6.23 | n/a | n/a | n/a (n/a) |

## 6. Tight-range breakout (keeps going)

Rules: Above its line, the highest close of the last 20 days, and the 20 closes before it spanned no more than 6% ((high close - low close) / close). Exit: the lowest close of the last 20 days, or a close below its line. Stop 10%.

Settings: `{"high_bars": 20, "max_range": 0.06, "low_bars": 20, "stop_pct": 0.1, "line_bars": 200}`

Neighbors: high_bars=15, high_bars=30, max_range=0.04, max_range=0.08, low_bars=15, low_bars=30, stop_pct=0.08, stop_pct=0.12, line_bars=150, line_bars=250

Look-ahead guard on SPY: got through (30 days matched). Furthest stage: passed locked test.

| Ticker | Stage reached | Train total | Max DD | Trades (needed) | Avg hold | PF | Worst neighbor | Test total | Test max DD (limit) |
|---|---|---|---|---|---|---|---|---|---|
| QQQ | profitable | 37.6% | -9.2% | 5 (6) | 60.8 | 7.89 | n/a | n/a | n/a (n/a) |
| XLK | trades | 5.3% | -16.4% | 9 (6) | 29.7 | 1.28 | n/a | n/a | n/a (n/a) |
| XLF | passed | 6.2% | -11.8% | 9 (6) | 30.0 | 1.47 | 0.1% | 7.1% | -8.3% (-23.5%) |
| XLV | pf | 5.9% | -13.6% | 14 (6) | 22.0 | 1.67 | -5.5% | n/a | n/a (n/a) |
| XLY | neighbors | 20.6% | -13.0% | 8 (6) | 30.1 | 2.82 | 10.1% | -14.2% | -16.5% (-26.1%) |
| XLC | passed | 26.7% | -15.9% | 8 (6) | 42.9 | 2.76 | 5.1% | 8.2% | -11.6% (-31.9%) |
| IEF | fits | -6.8% | -10.6% | 12 (6) | 18.4 | 0.43 | n/a | n/a | n/a (n/a) |
| SHY | passed | 4.5% | -1.7% | 7 (6) | 51.9 | 4.44 | 3.5% | 3.0% | -0.9% (-3.4%) |
| USO | fits | -3.4% | -10.6% | 2 (6) | 27.5 | 0.34 | n/a | n/a | n/a (n/a) |
| DBC | trades | 0.7% | -27.5% | 10 (6) | 21.5 | 1.02 | n/a | n/a | n/a (n/a) |

## 7. Six-month momentum (keeps going)

Rules: Above its line, the close is above the close 126 days earlier, and above the 50-day SMA. Exit: a close below the 50-day SMA. Stop 10%.

Settings: `{"look_bars": 126, "sma_bars": 50, "stop_pct": 0.1, "line_bars": 200}`

Neighbors: look_bars=100, look_bars=150, sma_bars=40, sma_bars=60, stop_pct=0.08, stop_pct=0.12, line_bars=150, line_bars=250

Look-ahead guard on SPY: got through (30 days matched). Furthest stage: passed locked test.

| Ticker | Stage reached | Train total | Max DD | Trades (needed) | Avg hold | PF | Worst neighbor | Test total | Test max DD (limit) |
|---|---|---|---|---|---|---|---|---|---|
| QQQ | passed | 34.8% | -11.2% | 15 (6) | 25.4 | 2.45 | 32.7% | 14.7% | -14.2% (-22.4%) |
| XLK | passed | 53.9% | -12.6% | 17 (6) | 23.2 | 4.33 | 40.6% | 19.9% | -17.8% (-25.3%) |
| XLF | passed | 13.6% | -16.6% | 21 (6) | 18.9 | 1.65 | 9.4% | 0.2% | -12.4% (-33.2%) |
| XLV | trades | 2.8% | -15.3% | 19 (6) | 18.8 | 1.17 | n/a | n/a | n/a (n/a) |
| XLY | trades | 5.4% | -18.4% | 24 (6) | 14.3 | 1.15 | n/a | n/a | n/a (n/a) |
| XLC | passed | 30.5% | -13.8% | 14 (6) | 30.2 | 2.14 | 20.9% | 6.8% | -13.6% (-27.7%) |
| IEF | fits | -1.2% | -7.1% | 10 (6) | 19.6 | 0.81 | n/a | n/a | n/a (n/a) |
| SHY | passed | 4.7% | -1.4% | 14 (6) | 25.8 | 4.17 | 3.8% | 1.7% | -2.1% (-2.8%) |
| USO | fits | -24.7% | -35.8% | 18 (6) | 11.2 | 0.39 | n/a | n/a | n/a (n/a) |
| DBC | fits | -13.3% | -14.2% | 12 (15) | 9.1 | 0.04 | n/a | n/a | n/a (n/a) |

## 8. Average stack (keeps going)

Rules: Above its line, on the first close where the 10-day SMA is above the 20-day and the 20-day is above the 50-day. Exit: a close where the 10-day SMA falls below the 20-day. Stop 10%.

Settings: `{"fast": 10, "mid": 20, "slow": 50, "stop_pct": 0.1, "line_bars": 200}`

Neighbors: fast=7, fast=15, mid=15, mid=30, slow=40, slow=60, stop_pct=0.08, stop_pct=0.12, line_bars=150, line_bars=250

Look-ahead guard on SPY: got through (30 days matched). Furthest stage: passed locked test.

| Ticker | Stage reached | Train total | Max DD | Trades (needed) | Avg hold | PF | Worst neighbor | Test total | Test max DD (limit) |
|---|---|---|---|---|---|---|---|---|---|
| QQQ | passed | 35.5% | -9.3% | 9 (6) | 34.4 | 56.62 | 16.2% | 16.6% | -9.0% (-18.5%) |
| XLK | passed | 28.7% | -9.9% | 10 (6) | 29.5 | 7.66 | 19.4% | 22.9% | -12.8% (-19.9%) |
| XLF | pf | 6.9% | -16.7% | 9 (6) | 26.8 | 1.36 | -3.2% | n/a | n/a (n/a) |
| XLV | fits | -0.1% | -12.6% | 16 (6) | 15.8 | 0.99 | n/a | n/a | n/a (n/a) |
| XLY | neighbors | 30.4% | -10.2% | 9 (6) | 26.2 | 4.51 | 20.6% | -1.2% | -10.1% (-20.4%) |
| XLC | passed | 26.9% | -13.8% | 10 (6) | 31.4 | 3.30 | 26.7% | 1.5% | -13.3% (-27.6%) |
| IEF | fits | -0.1% | -5.9% | 8 (6) | 16.6 | 0.98 | n/a | n/a | n/a (n/a) |
| SHY | passed | 2.2% | -2.4% | 10 (6) | 28.7 | 1.74 | 2.2% | 4.2% | -0.8% (-4.8%) |
| USO | passed | 20.8% | -27.4% | 11 (6) | 22.3 | 1.62 | 7.8% | 78.1% | -20.7% (-54.8%) |
| DBC | pf | 9.7% | -22.7% | 8 (6) | 20.0 | 1.51 | -7.0% | n/a | n/a (n/a) |

## 9. Strong-close breakout (keeps going)

Rules: Above its line, the highest close of the last 20 days, and the close sits in the top 20% of the day's range. Exit: a close below the 10-day SMA. Stop 8%.

Settings: `{"high_bars": 20, "top_frac": 0.2, "exit_sma": 10, "stop_pct": 0.08, "line_bars": 200}`

Neighbors: high_bars=15, high_bars=30, top_frac=0.15, top_frac=0.25, exit_sma=7, exit_sma=15, stop_pct=0.06, stop_pct=0.1, line_bars=150, line_bars=250

Look-ahead guard on SPY: got through (30 days matched). Furthest stage: passed locked test.

| Ticker | Stage reached | Train total | Max DD | Trades (needed) | Avg hold | PF | Worst neighbor | Test total | Test max DD (limit) |
|---|---|---|---|---|---|---|---|---|---|
| QQQ | passed | 16.8% | -10.7% | 21 (6) | 10.2 | 1.99 | 9.8% | 2.9% | -8.5% (-21.4%) |
| XLK | fits | -3.0% | -15.8% | 23 (15) | 8.2 | 0.88 | n/a | n/a | n/a (n/a) |
| XLF | neighbors | 15.4% | -14.0% | 20 (6) | 10.7 | 2.00 | 11.8% | -9.5% | -12.8% (-28.0%) |
| XLV | pf | 12.9% | -6.4% | 16 (6) | 10.2 | 2.60 | -2.0% | n/a | n/a (n/a) |
| XLY | trades | 3.6% | -12.6% | 17 (15) | 8.5 | 1.21 | n/a | n/a | n/a (n/a) |
| XLC | passed | 17.6% | -7.5% | 22 (15) | 9.5 | 2.19 | 10.6% | 2.6% | -10.9% (-15.0%) |
| IEF | fits | -4.8% | -6.5% | 14 (15) | 7.0 | 0.44 | n/a | n/a | n/a (n/a) |
| SHY | trades | 0.8% | -2.3% | 17 (6) | 11.2 | 1.29 | n/a | n/a | n/a (n/a) |
| USO | fits | -18.2% | -32.7% | 15 (15) | 8.4 | 0.45 | n/a | n/a | n/a (n/a) |
| DBC | fits | -24.7% | -27.4% | 15 (15) | 5.5 | 0.09 | n/a | n/a | n/a (n/a) |

## 10. Pause in an uptrend (keeps going)

Rules: Above its line, the 50-day SMA is above the 200-day, and the close is the lowest of the last 5 days. Exit: the highest close of the last 20 days, or a close below the 50-day SMA. Stop 10%.

Settings: `{"pause_bars": 5, "take_bars": 20, "sma_bars": 50, "stop_pct": 0.1, "line_bars": 200}`

Neighbors: pause_bars=3, pause_bars=7, take_bars=15, take_bars=30, sma_bars=40, sma_bars=60, stop_pct=0.08, stop_pct=0.12, line_bars=150, line_bars=250

Look-ahead guard on SPY: got through (30 days matched). Furthest stage: passed locked test.

| Ticker | Stage reached | Train total | Max DD | Trades (needed) | Avg hold | PF | Worst neighbor | Test total | Test max DD (limit) |
|---|---|---|---|---|---|---|---|---|---|
| QQQ | trades | 8.5% | -10.5% | 52 (15) | 3.4 | 1.21 | n/a | n/a | n/a (n/a) |
| XLK | passed | 17.7% | -11.3% | 51 (15) | 4.1 | 1.38 | 4.2% | 26.8% | -7.7% (-22.6%) |
| XLF | fits | -13.1% | -16.4% | 38 (15) | 3.5 | 0.62 | n/a | n/a | n/a (n/a) |
| XLV | fits | -3.3% | -8.9% | 49 (15) | 3.2 | 0.89 | n/a | n/a | n/a (n/a) |
| XLY | fits | -19.6% | -26.1% | 36 (15) | 4.1 | 0.54 | n/a | n/a | n/a (n/a) |
| XLC | neighbors | 28.5% | -6.4% | 46 (15) | 3.5 | 2.13 | 7.4% | -3.1% | -7.8% (-12.9%) |
| IEF | fits | -0.6% | -4.8% | 37 (15) | 2.6 | 0.94 | n/a | n/a | n/a (n/a) |
| SHY | trades | 0.7% | -2.4% | 50 (15) | 3.7 | 1.15 | n/a | n/a | n/a (n/a) |
| USO | fits | -7.1% | -29.8% | 35 (15) | 3.7 | 0.89 | n/a | n/a | n/a (n/a) |
| DBC | trades | 7.0% | -12.4% | 29 (15) | 3.0 | 1.25 | n/a | n/a | n/a (n/a) |
