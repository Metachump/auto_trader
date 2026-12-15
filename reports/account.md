# Core and sleeves together

Core QQQ/GLD plus USO dip-buy, QQQ breakout, funded on_top, slot 20%, margin rate 6.5%, size rule off. The account backtest is src/account.py, which reads config/system.yaml.

## Picking the sleeves on training

Start with the core alone; add the sleeve that improves return per drawdown (return per year divided by max drawdown) the most; repeat until three sleeves or nothing improves it. One sleeve per ticker; skip any whose daily returns (on its own money, training) have a correlation above 0.6 with one already picked. Candidates: the 7 sleeves that passed every gate in Prompt 4.

| Step | Added | Return per drawdown | Tried (return per drawdown) | Skipped |
|---|---|---|---|---|
| 0 | core alone | 0.474 |  |  |
| 1 | USO dip-buy | 0.539 | QQQ dip-buy 0.479; QQQ breakout 0.510; XLK dip-buy 0.476; XLK breakout 0.497; XLF breakout 0.445; XLY dip-buy 0.469; USO dip-buy 0.539 |  |
| 2 | QQQ breakout | 0.585 | QQQ dip-buy 0.542; QQQ breakout 0.585; XLK dip-buy 0.539; XLK breakout 0.564; XLF breakout 0.506; XLY dip-buy 0.532 |  |
| 3 | none (nothing improves return per drawdown) | | XLK dip-buy 0.584; XLF breakout 0.553; XLY dip-buy 0.577 | QQQ dip-buy: ticker already has a sleeve; XLK breakout: correlation 0.85 with QQQ breakout |

## Size check

With the size rule on (half slot when the entry signal comes on a wild day for its ticker), training return per drawdown is 0.526 against 0.585 with it off, so it's not kept. A wild day for a ticker: its 20-day volatility of daily returns is above its own median 20-day volatility over the 252 days up to that close.

## The final account

| Way | Window | Return per year | Max drawdown | Return per drawdown | Trades per year | Most borrowed | Interest paid |
|---|---|---|---|---|---|---|---|
| on top (borrowing) | train | 15.9% | -27.2% | 0.59 | 12.7 | 40.5% | $2,265 |
| on top (borrowing) | test | 26.0% | -12.8% | 2.04 | 11.6 | 38.6% | $1,518 |
| inside (no loan) | train | 14.9% | -27.0% | 0.55 | 12.7 | 0.0% | $1 |
| inside (no loan) | test | 24.8% | -10.9% | 2.28 | 11.6 | 0.0% | $0 |
| core alone | train | 13.5% | -28.4% | 0.47 | 4.7 | 0% | $0 |
| core alone | test | 24.7% | -11.2% | 2.20 | 3.3 | 0% | $0 |

Trades per year counts sleeve round trips plus core switches (drift top-ups aren't counted).

## The locked test is a check, not a fresh test

The final account's locked test was run once. But the test window has been seen before: the core runs looked at it, and in Prompt 4 these sleeves failed the locked test and were already dropped: XLY breakout, XLC dip-buy, XLC breakout, GLD dip-buy. Every sleeve on the list here had passed its locked test, so the account's test result is a check that the pieces fit together, not an independent test. The inside way was also run on both windows, for accounts that can't borrow.

## Correlation of daily returns on training

| | core | USO dip-buy | QQQ breakout |
|---|---|---|---|
| core | 1.00 | 0.02 | 0.63 |
| USO dip-buy | 0.02 | 1.00 | 0.00 |
| QQQ breakout | 0.63 | 0.00 | 1.00 |

## Final rules

Written from config/system.yaml. Daily bars. Costs 0.05% of the traded value on every buy and sell. Every signal is worked out at a close and traded at the next open. Long only.

## Core

Hold QQQ while it closes above its 200-day simple moving average; otherwise hold GLD. Switch at the next open after the close that changes it. The core is fully invested: 100% of equity, set back to that at every switch and whenever it drifts more than 5 points away.

## Sleeves

- **USO dip-buy** (DIP-BUY): buy USO at the next open after a close with RSI(2) below 10 while it's above its 200-day line. Sell at the next open after a close above its 5-day simple moving average, or after the 10th close in the trade, whichever comes first. A stop held at the broker 8% below the entry price, from the entry day.
- **QQQ breakout** (BREAKOUT): buy QQQ at the next open after a close that's the highest close of the last 50 days (counting that day) while it's above its 200-day line. Sell at the next open after a close that's the lowest close of the last 20 days (counting that day) or a close below its line. A stop held at the broker 10% below the entry price, from the entry day.

## Money

- Slot: each sleeve trade uses 20% of the account's equity at its signal close.
- Funding: **on_top**. A sleeve trade is bought on top of the core with money borrowed from the broker, and the loan is paid back when the trade ends, so with 2 sleeves the account holds between 100% and 140% of its equity (more if a sleeve has gained while equity has fallen), inside the 2x a margin account can hold overnight.
- For an account that can't borrow, the inside way does the same with no loan: a sleeve trade takes its slot out of the core, and it goes back when the trade ends.
- Margin rate: 6.5% a year on borrowed money, charged each night on the amount borrowed, divided by 360.
- Size rule: **off**. When on, a sleeve trade whose entry signal comes on a wild day for its ticker (its 20-day volatility above its own one-year median) would use half its slot; it's off because it didn't improve training return per drawdown.
- Idle money sits in BIL. A sleeve and the core can hold the same ticker.
- AI layer: off.

