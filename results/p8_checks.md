# Prompt 8 checks, run on the Windows PC, 2026-12-15 (New York time)

- keys_check: ALPACA_API_KEY set, ALPACA_SECRET_KEY set, ALPACA_PAPER set (all Windows Credential Manager); ALPACA_PAPER is true: yes. Telegram fields not set (optional until Prompt 9).
- connect (paper=True): status ACTIVE, equity 100,000.00, cash 100,000.00, buying power 100,000.00, multiplier 1.0, last equity 100,000.00, trading blocked False, 0 open positions, 0 open orders.
  funding is on_top but the multiplier is 1: the account can't borrow, so the bot trades it the inside way until it's changed.
- tests: tests/test_signals.py, tests/test_orders.py, tests/test_ai_call.py: 12 passed.
- dry run (as of 2026-12-15, a trading day): first run, empty account; reconcile matches; AI call: no active call;
  core holds GLD tomorrow; USO dip-buy: no change; QQQ breakout: no change.
  Orders it would send: buy 294 GLD, market-on-open (opg) for 2026-12-16, id 2026-12-16-GLD-buy-core.
- test order: SPY last close 688.57; limit buy 1 share at 344.28, day order, id test-20261215-174617-SPY-buy-limit;
  placed (accepted), seen in open orders, canceled.

FINGERPRINT P8: paper=yes, signals test=pass, double-order test=pass, AI call test=pass, dry run orders=1, test order=placed and canceled

## 2026-12-18 first fill and the buying-power fix
- Morning check: 2026-12-18-GLD-buy-core expired after filling 147 of 294 (Alpaca paper fills part of an opening-auction order at times; the rest expires).
- Evening run: target core 300 GLD, so buy 153 for 2026-12-21. Rejected: Alpaca priced it at 51,255.01 (335.00 a share) against 51,009.31 buying power. The bot sizes at the close and Alpaca checks with its own, higher price.
- Fix (code only, no rule change): a core buy rejected for buying power is cut to floor(buying power x 0.998 / Alpaca's price) and sent once more under the same id. Sleeve parts are never cut. tests/test_resize.py.
