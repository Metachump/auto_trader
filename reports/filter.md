# Market filter: VIX and breadth

Result: **failed** at the locked test (max drawdown deeper than the account without it). config/system.yaml is unchanged.

FINGERPRINT P5b: rule=VIX above 1-yr median + breadth > 50% -> core in GLD 5 days, days on in training=73, train return per DD=1.005 vs 0.585, test return/yr=34.30%, test max DD=-13.60%, passed=no

## The exact rule

- **VIX**: FRED's VIXCLS daily close (https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS; the prompt's link read `id=VIXCLSVIX`, taken as VIXCLS). Saved to data/vix.csv on 2026-12-15 (1990-01-02 to 2026-12-14). Days FRED leaves blank carry the last value forward. VIX is **high** at a close when it is above the median of the VIX closes in the 365 calendar days before that close (that close not counted).
- **Breadth**: the share of S&P 500 stocks closing above their own 200-day simple moving average, out of the stocks that have a full line that day. The list is the 482 stocks in data/stocks.parquet (today's S&P 500, so survivorship bias).
- **On**: VIX is high and breadth is over 50%.
- **Start**: a close where the condition is on and it was off at the close before, while no hold is running.
- **Hold**: from the next open the core holds GLD instead of what the trend switch says, for 5 trading days. Then it goes back to normal trading at the next open. A new start needs the condition to go off and on again after the hold.
- Sleeves trade as usual. Decided at a close, traded at the next open. Cost 0.05% per buy and sell. Same account code (src/account.py, `market_filter` setting) and the account in config/system.yaml.
- Signal: `signals.market_filter`. Look-ahead guard: passed, 30 random days checked, 0 differ (code hash 43c4e16c5c418572).
- Pass test: training return per drawdown improves on the account without it, and the locked test (run once) makes money with a max drawdown no deeper than the account's without it on the same test.

## Days it was on

| Window | Trading days | Condition on (closes) | Filter starts | Days the core held GLD because of it | Starts that changed the core |
|---|---|---|---|---|---|
| Training | 753 | 168 | 15 | 73 | 11 |
| Locked test | 454 | 193 | 22 | 112 | 20 |

A start 'changed the core' when the trend switch would have held QQQ on at least one of the hold days (otherwise the core was in GLD anyway). Returns are open to open over the hold, from the first held open to the open where normal trading resumed.

### Training

| Signal close | Held GLD from | to | Days | VIX | VIX 1-yr median | Breadth | Days trend said QQQ | QQQ over hold | GLD over hold |
|---|---|---|---|---|---|---|---|---|---|
| 2022-01-05 | 2022-01-06 | 2022-01-12 | 5 | 19.73 | 18.64 | 74.9% | 5 | 1.66% | 1.75% |
| 2022-01-13 | 2022-01-14 | 2022-01-21 | 5 | 20.31 | 18.63 | 73.2% | 4 | -7.77% | 0.92% |
| 2022-01-28 | 2022-01-31 | 2022-02-04 | 5 | 27.66 | 18.63 | 50.2% | 2 | 1.53% | 0.99% |
| 2022-02-15 | 2022-02-16 | 2022-02-23 | 5 | 25.70 | 18.63 | 52.7% | 0 | -9.89% | 5.25% |
| 2022-03-18 | 2022-03-21 | 2022-03-25 | 5 | 23.87 | 18.63 | 53.1% | 0 | 2.61% | 0.59% |
| 2022-04-05 | 2022-04-06 | 2022-04-12 | 5 | 21.03 | 18.63 | 50.8% | 0 | -4.46% | 2.63% |
| 2022-04-20 | 2022-04-21 | 2022-04-27 | 5 | 20.32 | 18.80 | 52.7% | 0 | -6.76% | -3.22% |
| 2024-02-13 | 2024-02-14 | 2024-02-21 | 5 | 15.85 | 15.14 | 71.8% | 5 | 0.75% | 1.79% |
| 2024-03-08 | 2024-03-11 | 2024-03-15 | 5 | 14.74 | 14.61 | 82.2% | 5 | 0.41% | -1.02% |
| 2024-04-02 | 2024-04-03 | 2024-04-09 | 5 | 14.61 | 14.37 | 84.9% | 5 | -0.45% | 2.28% |
| 2024-05-29 | 2024-05-30 | 2024-06-05 | 5 | 14.28 | 14.00 | 70.5% | 5 | 1.91% | 0.77% |
| 2024-07-17 | 2024-07-18 | 2024-07-24 | 5 | 14.48 | 13.84 | 83.4% | 5 | -4.49% | -3.82% |
| 2024-11-14 | 2024-11-15 | 2024-11-21 | 5 | 14.31 | 14.24 | 74.7% | 5 | 0.29% | 4.47% |
| 2024-12-16 | 2024-12-17 | 2024-12-23 | 5 | 14.69 | 14.41 | 67.2% | 5 | -1.99% | -0.95% |
| 2024-12-26 | 2024-12-27 | 2025-01-03 | 5 | 14.73 | 14.50 | 62.2% | 5 | -0.38% | 0.47% |

Starts that changed the core: 11. Over those holds QQQ averaged -0.77% and GLD 0.70%; GLD beat QQQ in 8 of 11.

### Locked test

| Signal close | Held GLD from | to | Days | VIX | VIX 1-yr median | Breadth | Days trend said QQQ | QQQ over hold | GLD over hold |
|---|---|---|---|---|---|---|---|---|---|
| 2025-01-27 | 2025-01-28 | 2025-02-03 | 5 | 17.90 | 15.00 | 68.5% | 5 | 0.66% | 2.99% |
| 2025-02-20 | 2025-02-21 | 2025-02-27 | 5 | 15.66 | 15.36 | 64.7% | 5 | -7.10% | -3.04% |
| 2025-03-24 | 2025-03-25 | 2025-03-31 | 5 | 17.48 | 15.95 | 50.8% | 1 | -4.90% | 3.50% |
| 2025-05-12 | 2025-05-13 | 2025-05-19 | 5 | 18.39 | 16.73 | 54.6% | 5 | 2.02% | -0.22% |
| 2025-05-27 | 2025-05-28 | 2025-06-03 | 5 | 18.96 | 17.24 | 54.6% | 5 | 1.12% | 1.57% |
| 2025-06-05 | 2025-06-06 | 2025-06-12 | 5 | 18.48 | 17.65 | 51.0% | 5 | -0.44% | 2.64% |
| 2025-06-12 | 2025-06-13 | 2025-06-20 | 5 | 18.02 | 17.69 | 56.0% | 5 | -0.05% | -2.18% |
| 2025-08-01 | 2025-08-04 | 2025-08-08 | 5 | 20.38 | 17.86 | 58.5% | 5 | 2.80% | -0.70% |
| 2025-10-07 | 2025-10-08 | 2025-10-14 | 5 | 17.24 | 17.16 | 67.8% | 5 | -0.23% | 3.84% |
| 2025-10-29 | 2025-10-30 | 2025-11-05 | 5 | 16.92 | 16.85 | 57.7% | 5 | -1.64% | 0.57% |
| 2025-12-17 | 2025-12-18 | 2025-12-24 | 5 | 17.62 | 17.25 | 63.3% | 5 | 2.57% | 4.57% |
| 2026-01-20 | 2026-01-21 | 2026-01-27 | 5 | 20.09 | 17.16 | 66.4% | 5 | 4.26% | 8.17% |
| 2026-01-30 | 2026-02-02 | 2026-02-06 | 5 | 17.44 | 17.15 | 69.3% | 5 | -1.80% | 6.31% |
| 2026-03-24 | 2026-03-25 | 2026-03-31 | 5 | 26.95 | 17.30 | 50.2% | 0 | -1.30% | 3.64% |
| 2026-03-31 | 2026-04-01 | 2026-04-08 | 5 | 25.25 | 17.36 | 50.2% | 0 | 4.20% | 0.34% |
| 2026-05-04 | 2026-05-05 | 2026-05-11 | 5 | 18.29 | 17.27 | 56.8% | 5 | 4.46% | 2.51% |
| 2026-05-11 | 2026-05-12 | 2026-05-18 | 5 | 18.38 | 17.24 | 56.6% | 5 | -1.19% | -4.24% |
| 2026-06-05 | 2026-06-08 | 2026-06-12 | 5 | 21.51 | 17.08 | 60.6% | 5 | 2.83% | 0.50% |
| 2026-06-17 | 2026-06-18 | 2026-06-25 | 5 | 18.44 | 17.08 | 62.7% | 5 | -3.97% | -4.85% |
| 2026-07-17 | 2026-07-20 | 2026-07-24 | 5 | 18.77 | 17.01 | 69.9% | 5 | -1.49% | 1.66% |
| 2026-09-10 | 2026-09-11 | 2026-09-17 | 5 | 17.84 | 17.17 | 58.1% | 5 | 0.44% | -0.51% |
| 2026-10-16 | 2026-10-19 | 2026-10-23 | 5 | 19.99 | 17.10 | 55.2% | 5 | -2.42% | -3.27% |

Starts that changed the core: 20. Over those holds QQQ averaged -0.20% and GLD 0.99%; GLD beat QQQ in 11 of 20.

## Every number

| | Training without | Training with | Locked test without | Locked test with |
|---|---|---|---|---|
| Start equity | $100,000 | $100,000 | $100,000 | $100,000 |
| End equity | $155,743 | $187,031 | $152,030 | $170,513 |
| Total return | 55.74% | 87.03% | 52.03% | 70.51% |
| Return/yr | 15.91% | 23.20% | 26.05% | 34.30% |
| Max drawdown | -27.19% | -23.09% | -12.78% | -13.60% |
| Return per drawdown | 0.585 | 1.005 | 2.037 | 2.522 |
| Sharpe | 0.887 | 1.252 | 1.220 | 1.473 |
| Sleeve trades | 24 | 24 | 15 | 15 |
| Core switches | 14 | 29 | 6 | 36 |
| Trades/yr | 12.7 | 17.7 | 11.6 | 28.2 |
| Most borrowed | 40.47% | 40.83% | 38.61% | 40.35% |
| Average borrowed | 9.29% | 9.44% | 10.25% | 11.07% |
| Most held (x equity) | 1.405 | 1.408 | 1.386 | 1.404 |
| Interest paid | $2,265 | $2,560 | $1,518 | $1,798 |
| Costs paid | $1,769 | $4,346 | $1,076 | $5,430 |
| Window | 2022-01-03 to 2024-12-31 | | 2025-01-02 to 2026-10-23 | |

Each window's money starts at the close before its first day and is valued at its last close. The last training hold (signal 2024-12-26) runs into the first days of the locked test; the test run sees the same signal, so it starts in GLD too.

## The checks

1. Training return per drawdown: 1.005 with vs 0.585 without -> **pass**.
2. Locked test, run once (2025-01-02 to 2026-10-23): total return 70.51% -> pass; max drawdown -13.60% vs -12.78% without it -> fail (-0.82 points). Overall **fail**.

Confirmed with Brennan on 2026-12-15: the drawdown check compares against the account without the filter on the same locked test. The locked test has been used for this filter; a changed version is a new idea and goes through the full test process.

Logged in results/ideas_log.csv (P5b rows) and results/locked_test_log.json. Daily equity, VIX, median, breadth, on and gold flags: results/market_filter_daily.csv.
