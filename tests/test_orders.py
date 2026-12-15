"""Running the order step twice sends nothing the second time (client_order_id dedupe)."""
from src import bot


class FakeBroker:
    def __init__(self):
        self.orders, self.sent = {}, []

    def order_by_client_id(self, cid):
        return self.orders.get(cid)

    def submit_opg(self, symbol, qty, side, cid):
        o = {"id": f"id{len(self.orders)}", "client_order_id": cid, "status": "accepted"}
        self.orders[cid] = o; self.sent.append(cid)
        return o


def plan():
    sysd = {"core": {"engine": "QQQ", "safe": "GLD"}, "cash": "BIL", "slot": 0.2, "size_rule": False,
            "sleeves": [{"name": "USO dip-buy", "ticker": "USO"}, {"name": "QQQ breakout", "ticker": "QQQ"}]}
    books = bot.empty_books(sysd)
    books["core"]["shares"] = {"GLD": 300}
    dec = {"core": "QQQ", "sleeves": {"USO dip-buy": "enter", "QQQ breakout": "enter"}}
    close = {"QQQ": 500.0, "GLD": 300.0, "USO": 80.0, "BIL": 91.0}
    tg, _, _ = bot.targets(sysd, "on_top", books, dec, close, 100_000.0, {}, False)
    return bot.plan_orders("2026-12-16", books, tg)


def test_second_run_sends_nothing():
    orders = plan()
    b = FakeBroker()
    log = bot.Log(dry=True)
    r1 = bot.send_orders(b, orders, dry=False, log=log)
    assert [r["status"] for r in r1] == ["sent"] * len(orders) and len(b.sent) == len(orders) > 0
    r2 = bot.send_orders(b, plan(), dry=False, log=log)
    assert len(b.sent) == len(orders)                      # nothing new
    assert all(r["status"] == "skipped (id exists)" for r in r2)


def test_ids_whole_shares_and_sides():
    orders = plan()
    ids = [o["client_order_id"] for o in orders]
    assert len(set(ids)) == len(ids)
    assert "2026-12-16-GLD-sell-core" in ids and "2026-12-16-USO-buy-USO-dip-buy" in ids
    assert all(isinstance(o["qty"], int) and o["qty"] > 0 for o in orders)
    q = {o["client_order_id"]: o["qty"] for o in orders}
    assert q["2026-12-16-QQQ-buy-core"] == 200 and q["2026-12-16-QQQ-buy-QQQ-breakout"] == 40
    assert q["2026-12-16-USO-buy-USO-dip-buy"] == 250


def test_opposite_sides_on_one_ticker_are_netted():
    books = {"core": {"shares": {"QQQ": 100}}, "QQQ breakout": {"ticker": "QQQ", "in_trade": True, "shares": 40}}
    tg = {"core": {"QQQ": 110}, "QQQ breakout": {"QQQ": 0}}
    o = bot.plan_orders("2026-12-16", books, tg)
    assert len(o) == 1 and o[0]["side"] == "sell" and o[0]["qty"] == 30
    assert o[0]["client_order_id"] == "2026-12-16-QQQ-sell-core+QQQ-breakout"
