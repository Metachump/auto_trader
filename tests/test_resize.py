"""A core buy rejected for buying power is cut to what fits and sent once more (Dec 18 2026: 153 GLD
cost 51,255.01 against 51,009.31 of buying power)."""
from src import bot

ERR = ('{"buying_power":"51009.31","code":40310000,"cost_basis":"51255.01",'
       '"message":"insufficient buying power"}')


class Log:
    def __init__(self):
        self.alerts = []

    def alert(self, m):
        self.alerts.append(m)

    def info(self, m):
        pass


class Broker:
    def __init__(self, reject_all=False):
        self.sent, self.reject_all = [], reject_all

    def order_by_client_id(self, cid):
        return None

    def submit_opg(self, symbol, qty, side, cid):
        self.sent.append(qty)
        if qty * 335.0 > 51009.31 or self.reject_all:
            raise Exception(ERR)
        return {"id": "x1", "status": "accepted"}


def order(parts):
    return {"session": "2026-12-21", "client_order_id": "2026-12-21-GLD-buy-core", "symbol": "GLD", "side": "buy",
            "qty": sum(parts.values()), "books": "core", "parts": dict(parts), "limit": ""}


def test_resized_and_sent():
    o, b, log = order({"core": 153}), Broker(), Log()
    rows = bot.send_orders(b, [o], False, log)
    assert b.sent == [153, 151]
    assert rows[0]["status"] == "sent" and rows[0]["qty"] == 151
    assert o["qty"] == 151 and o["parts"]["core"] == 151      # pending records the smaller order


def test_resize_rejected_too():
    o, b, log = order({"core": 153}), Broker(reject_all=True), Log()
    rows = bot.send_orders(b, [o], False, log)
    assert b.sent == [153, 151] and rows[0]["status"] == "rejected"


def test_no_core_part_no_resize():
    o = order({"QQQ-breakout": 153})
    assert bot.fit_qty(o, Exception(ERR)) is None


def test_sleeve_part_kept():
    o = order({"core": 2, "USO-dip-buy": 151})
    assert bot.fit_qty(o, Exception(ERR)) is None or bot.fit_qty(o, Exception(ERR)) >= 151
