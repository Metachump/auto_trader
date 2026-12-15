"""Connect to the Alpaca paper account (TradingClient, paper=True) and print the account status,
equity, cash, buying power, margin multiplier, open positions and open orders. No orders.

    python -m src.connect
"""
from __future__ import annotations

import sys

from .bot import load_system
from .broker import AlpacaBroker


def main() -> int:
    b = AlpacaBroker()
    a = b.account()
    print("paper account (paper=True)")
    for k in ("status", "equity", "cash", "buying_power", "multiplier", "last_equity", "trading_blocked"):
        v = a[k]
        print(f"  {k:16s} {v:,.2f}" if isinstance(v, float) and k != "multiplier" else f"  {k:16s} {v}")
    pos = b.position_rows()
    print(f"open positions: {len(pos)}")
    for p in pos:
        print(f"  {p['symbol']:6s} {p['qty']:>8g} @ {p['avg_entry_price']:,.2f}  value {p['market_value']:,.2f}")
    oo = b.open_orders()
    print(f"open orders: {len(oo)}")
    for o in oo:
        print(f"  {o['client_order_id']}  {o['side']} {o['qty']:g} {o['symbol']} {o['type']} {o['tif']} {o['status']}")
    sysd, notes = load_system()
    for n in notes:
        print(n)
    if sysd.get("funding") == "on_top" and float(a["multiplier"]) <= 1:
        print("funding is on_top but the multiplier is 1: the account can't borrow, so the bot trades it the inside way until you change it")
    else:
        print(f"funding {sysd.get('funding')}: multiplier {a['multiplier']:g}, the account can borrow for the sleeves" if sysd.get("funding") == "on_top" else f"funding {sysd.get('funding')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
