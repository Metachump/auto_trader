# Paper against backtest

**Built in the cloud from the numbers pasted from the PC** (paper fill price worked out from the cash left: (100,000 - 51,009.31) / 147 = 333.27; paper equity at the 2026-12-18 close = 51,009.31 + 147 x 333.99). `python -m src.replay` on the PC reads logs/ and Alpaca's fills and replaces this.

From the bot's first run (2026-12-17T20:50:00-05:00, the 2026-12-17 close, $100,000) to 2026-12-18: 1 trading day. Funding as the bot traded it: inside. AI calls the bot used: 0.

**Fewer than 10 trading days so far (1).** This is what's there; the gaps say more once there are more days.

FINGERPRINT P11: days=1, trades matched=1 of 1, tracking gap=-0.08% of equity, rules gaps=0

## Daily equity

| Date | Paper | Backtest | Gap | Gap % |
|---|---:|---:|---:|---:|
| 2026-12-17 | 100,000.00 | 100,000.00 | 0.00 | 0.000 |
| 2026-12-18 | 100,105.84 | 100,189.77 | -83.93 | -0.084 |

## Every trade and gap

| Date | Ticker | Side | Backtest shares | Backtest fill (open) | Paper shares | Paper fill | Diff % | Gap $ | Group | Why |
|---|---|---|---:|---:|---:|---:|---:|---:|---|---|
| 2026-12-18 | GLD | buy | 299.98 | 333.30 | 147 | 333.27 | -0.009 | 4.41 | fills | the auction filled at 333.27 against the data's open of 333.30 |
| 2026-12-18 | GLD | buy |  |  |  |  |  | -101.43 | fills | the opening auction filled only 147 of the 294 shares ordered; the other 147 expired |
| 2026-12-18 | GLD | buy |  |  |  |  |  | -4.13 | fills | the bot sized 294 shares at the close; the backtest bought 300.0 at the open |
| 2026-12-18 |  |  |  |  |  |  |  | 17.22 | rounding | leftover cash and the rest: the backtest charges 0.05% a fill and earns BIL on idle cash; the paper account does neither |

## Total gap by group

| Group | Gap $ |
|---|---:|
| fills | -101.15 |
| timing | 0.00 |
| data | 0.00 |
| rounding | 17.22 |
| limits | 0.00 |
| rules | 0.00 |
| **total** | **-83.93** |

Orders sent for a session after the last completed day (not in the replay yet): 2026-12-21-GLD-buy-core (buy 152).

Gap $ is the effect on paper equity against the backtest at the last close. A share difference is valued from the backtest's fill to the last close. The rounding row at the end holds what the trade rows don't explain.
