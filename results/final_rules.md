# Final rules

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
