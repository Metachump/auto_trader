# Testing the picking: a quarterly re-pick of the sleeves

FINGERPRINT P6: decisions=11, average sleeves held=2.64, roster changes=9, routine return/yr=24.42%, routine max DD=-13.31%, core return/yr=23.79%, latest roster=XLI dip-buy, XLY dip-buy, SPY dip-buy

This tests the way the sleeves get picked, not just the sleeves that got picked. Every quarter, src/repick.py picks the sleeves using only data up to that quarter's last close, and the account (src/account.py, funding on_top, size rule off) trades that roster until the next one. This is a check on the routine, not a gate: nothing in config/system.yaml changes because of it.

## The routine (src/repick.py)

- **Windows**: the recent year is the 12 months ending at the decision's close; the pick window is the 24 months before that.
- **Labels** on the pick window (src/labels.py) with minimums of 4 events for KEEPS GOING and 8 for SNAPS BACK.
- **Candidates**: every sleeve ticker with each family that fits its label (KEEPS GOING -> breakout, SNAPS BACK -> dip-buy), standard settings.
- **Pick window**: profitable after costs, at least 10 trades for a dip-buy and 4 for a breakout, every neighbor profitable (src/gates.py neighbors). **Recent year**: profitable after costs.
- **Ranking**: return per drawdown on the recent year; up to 3, one per ticker, skipping any with a daily-return correlation above 0.6 with one already picked (pick window and recent year together).
- **Empty slots** follow the funding way (on_top): no sleeve, nothing borrowed for it.
- **Changeover**: each new roster takes over at the next open. A dropped sleeve sells at that open; a new one waits for its next entry signal; one that stays keeps its trade.
- **Never reads the future**: tests/test_repick.py picks as of a quarter end in the middle of the data from the full data, from data cut at that date, and from data with everything after that date replaced by noise; all three rosters match.

## Decisions

| Decision (last close) | Takes over | Roster | Trades while on the roster |
|---|---|---|---|
| 2024-03-28 | 2024-04-01 | USO dip-buy, XLI dip-buy | USO dip-buy: 3, XLI dip-buy: 2 |
| 2024-06-28 | 2024-07-01 | XLK breakout, USO dip-buy | XLK breakout: 1, USO dip-buy: 3 |
| 2024-09-30 | 2024-10-01 | XLC dip-buy | XLC dip-buy: 3 |
| 2024-12-31 | 2025-01-02 | SHY breakout, XLC dip-buy, USO dip-buy | SHY breakout: 1, XLC dip-buy: 4, USO dip-buy: 1 |
| 2025-03-31 | 2025-04-01 | QQQ dip-buy, XLC breakout, XLY breakout | QQQ dip-buy: 1, XLC breakout: 1, XLY breakout: 1 |
| 2025-06-30 | 2025-07-01 | SHY breakout, XLC breakout, XLY breakout | SHY breakout: 0, XLC breakout: 0, XLY breakout: 1 |
| 2025-09-30 | 2025-10-01 | SPY dip-buy, QQQ breakout, XLY breakout | SPY dip-buy: 3, QQQ breakout: 0, XLY breakout: 2 |
| 2025-12-31 | 2026-01-02 | GLD dip-buy, SHY breakout, XLI dip-buy | GLD dip-buy: 3, SHY breakout: 0, XLI dip-buy: 4 |
| 2026-03-31 | 2026-04-01 | XLY dip-buy, SHY breakout, XLI dip-buy | XLY dip-buy: 1, SHY breakout: 1, XLI dip-buy: 2 |
| 2026-06-30 | 2026-07-01 | XLY dip-buy, XLI dip-buy, SPY dip-buy | XLY dip-buy: 1, XLI dip-buy: 4, SPY dip-buy: 4 |
| 2026-09-30 | 2026-10-01 | XLI dip-buy, XLY dip-buy, SPY dip-buy | XLI dip-buy: 0, XLY dip-buy: 0, SPY dip-buy: 1 |

Roster changes: **9** of 10 quarter-to-quarter steps (15 sleeves added, 14 dropped). Average roster: 2.64 sleeves; average sleeves in a trade on a given day: 0.63. The routine made 48 sleeve trades, 6 of them ended because the sleeve was dropped.

- 2024-03-28: USO dip-buy: picked; XLI dip-buy: picked; DIA dip-buy: correlation 0.65 with XLI dip-buy; DBC dip-buy: correlation 0.65 with USO dip-buy.
- 2024-06-28: XLK breakout: picked; USO dip-buy: picked.
- 2024-09-30: XLC dip-buy: picked.
- 2024-12-31: SHY breakout: picked; XLC dip-buy: picked; USO dip-buy: picked; QQQ breakout: roster full.
- 2025-03-31: QQQ dip-buy: picked; XLC breakout: picked; XLC dip-buy: ticker already has a sleeve; XLY breakout: picked; XLY dip-buy: roster full; XLF breakout: roster full; QQQ breakout: roster full.
- 2025-06-30: SHY breakout: picked; XLC breakout: picked; XLY breakout: picked; XLY dip-buy: roster full; QQQ dip-buy: roster full; XLV dip-buy: roster full; QQQ breakout: roster full; XLK dip-buy: roster full; XLC dip-buy: roster full.
- 2025-09-30: SPY dip-buy: picked; QQQ breakout: picked; XLY breakout: picked; XLY dip-buy: roster full; QQQ dip-buy: roster full; XLC dip-buy: roster full; XLK breakout: roster full; IEF dip-buy: roster full; XLV dip-buy: roster full.
- 2025-12-31: GLD dip-buy: picked; SHY breakout: picked; XLI dip-buy: picked; SPY dip-buy: roster full; XLY dip-buy: roster full; XLK dip-buy: roster full; XLV dip-buy: roster full; QQQ dip-buy: roster full; XLV breakout: roster full; XLC dip-buy: roster full.
- 2026-03-31: XLY dip-buy: picked; SHY breakout: picked; XLI dip-buy: picked; SPY dip-buy: roster full; XLI breakout: roster full; GLD dip-buy: roster full.
- 2026-06-30: XLY dip-buy: picked; XLI dip-buy: picked; SPY dip-buy: picked; XLI breakout: roster full.
- 2026-09-30: XLI dip-buy: picked; XLY dip-buy: picked; SPY dip-buy: picked; XLU dip-buy: roster full; XLK breakout: roster full; DIA dip-buy: roster full.

Every candidate, label and number for each decision: results/repick/<date>.json.

## Results

Backtest 2024-04-01 (first trading day after the first decision) to 2026-10-23, $100,000, same account code for all three. Locked test = the same runs from the close before 2025-01-02 to 2026-10-23.

| Account | Return/yr | Max DD | Return/DD | Total return | Locked test return/yr | Locked test max DD | Locked test return/DD |
|---|---|---|---|---|---|---|---|
| Routine (quarterly re-pick) | 24.4% | -13.3% | 1.83 | 75.4% | 26.0% | -11.1% | 2.35 |
| Core alone | 23.8% | -13.6% | 1.75 | 73.1% | 25.1% | -11.2% | 2.24 |
| Fixed sleeves (config/system.yaml) | 25.4% | -14.6% | 1.74 | 79.1% | 26.6% | -12.8% | 2.08 |

- **Did the routine make money?** Yes: 75.4% ($175,366).
- **Return per drawdown vs the core alone**: 1.83 vs 1.75 over the whole stretch (better); 2.35 vs 2.24 on the locked test (better).
- **The fixed sleeves are not a fair comparison before the locked test.** The sleeves in config/system.yaml were picked on the training window (2022-01-03 to 2024-12-31), which overlaps this backtest from 2024-04-01 to 2024-12-31, so they had already seen those prices. Only the locked test (2025-01-02 on) is a fair comparison between the routine and the fixed sleeves.

## Latest roster vs config/system.yaml

As of 2026-09-30 (the last decision). Nothing was changed.

| Routine as of 2026-09-30 | config/system.yaml |
|---|---|
| XLI dip-buy | USO dip-buy |
| XLY dip-buy | QQQ breakout |
| SPY dip-buy | (empty) |

Daily equity: results/picking_daily.csv. Routine trades: results/picking_trades.csv. Logged in results/ideas_log.csv (P6).

Prices are adjusted for splits and dividends as of the download, so cutting them at a past date keeps later dividend back-adjustments (a small scaling of earlier prices); returns between dividends are unchanged.
