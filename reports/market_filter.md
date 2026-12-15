# Market filter: VIX and breadth

Result: **failed** at the locked test. config/system.yaml is unchanged.

## The exact rule

- VIX: FRED's VIXCLS close (https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS). High when that close is above the median of the VIX closes in the 365 calendar days before it (not counting that day). Blank FRED days carry the last value forward.
- Breadth: the share of S&P 500 stocks (the 482 in data/stocks.parquet) closing above their own 200-day line, out of the stocks that have a line that day.
- The filter starts on a close where VIX is high and breadth is over 50% after a close where that wasn't true. From the next open the core holds GLD for 5 days, then goes back to normal trading (the trend switch). A new start needs the condition to turn on again after the hold. The sleeves are left alone.
- Decided at a close, traded at the next open, 0.05% per buy and sell, same account code (src/account.py).
- Look-ahead guard: passed, 30 days checked, 0 differ.
- Survivorship: breadth uses today's S&P 500 list, not the list on each past day.

## Results

| Window | Account | Return/yr | Max DD | Return/DD | Total return | Trades/yr |
|---|---|---|---|---|---|---|
| Training | without filter | 15.9% | -27.2% | 0.59 | 55.7% | 12.7 |
| Training | with filter | 23.2% | -23.1% | 1.00 | 87.0% | 17.7 |
| Locked test | without filter | 26.0% | -12.8% | 2.04 | 52.0% | 11.6 |
| Locked test | with filter | 34.3% | -13.6% | 2.52 | 70.5% | 28.2 |

## The checks

1. Training return per drawdown improves: 1.005 vs 0.585 -> **pass**. The filter started 15 times (74 days in gold); the condition was on for 168 of 753 training closes.
2. Locked test, run once: made money 70.5% -> pass; max drawdown -13.60% vs -12.78% without it -> fail. Overall **fail**. It started 22 times (111 days in gold).

The filter earned more on the locked test but its drawdown went deeper than the account's without it, so it fails the rule as written. The locked test has now been used for this filter; changing the filter and testing it again would need the full test process and counts as a new idea.

Logged in results/ideas_log.csv (prompt P6). Locked test in results/locked_test_log.json.
