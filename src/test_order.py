"""Prove the connection with one test order: a limit buy for 1 share of the market ticker at half
its last close, as a day order. Shows it's in the account, then cancels it and shows it's canceled.

    python -m src.test_order
"""
from __future__ import annotations

import math
import sys
import time
from datetime import date, datetime, timedelta

from . import settings as S
from .broker import NY, AlpacaBroker


def main() -> int:
    cfg = S.load()
    t = cfg.market_ticker
    import yfinance as yf
    last = float(yf.download(t, period="10d", auto_adjust=True, progress=False)["Close"][t].dropna().iloc[-1])
    limit = math.floor(last / 2 * 100) / 100
    b = AlpacaBroker()
    cid = f"test-{datetime.now(NY):%Y%m%d-%H%M%S}-{t}-buy-limit"
    print(f"{t} last close {last:,.2f}; limit buy 1 share at {limit:,.2f}, day order, id {cid}")
    o = b.submit_limit_day(t, 1, "buy", limit, cid)
    print("placed:", o["id"], o["status"])
    time.sleep(2)
    seen = [x for x in b.open_orders() if x["client_order_id"] == cid]
    print("in the account's open orders:", "yes" if seen else "no", seen[0]["status"] if seen else b.order_by_client_id(cid)["status"])
    b.cancel(o["id"])
    for _ in range(10):
        time.sleep(1)
        s = b.order_by_client_id(cid)["status"]
        if s in ("canceled", "cancelled"):
            break
    print("after cancel:", s)
    ok = s in ("canceled", "cancelled")
    print("test order:", "placed and canceled" if ok else "failed")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
