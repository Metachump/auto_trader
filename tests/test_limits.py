"""Risk limits (Prompt 8b) with made-up account histories."""
import json
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pytest

from src import account as A, bot, limits as L
from src import settings as S

NY = ZoneInfo("America/New_York")
SYS = {"core": {"engine": "QQQ", "safe": "GLD", "line_days": 200}, "cash": "BIL", "slot": 0.2, "size_rule": False,
       "sleeves": [{"name": "USO dip-buy", "ticker": "USO"}, {"name": "QQQ breakout", "ticker": "QQQ"}]}
CLOSE = {"QQQ": 500.0, "GLD": 300.0, "USO": 80.0, "BIL": 91.0}


# ---------------- a fake paper account that fills market-on-open orders at the next open ----------------
class FakeBroker:
    def __init__(self, days, equity):
        self.days, self.orders, self.pos = days, {}, {}
        self.equity, self.last_equity = equity, equity

    def calendar(self, start, end):
        return [{"date": d, "open": datetime.combine(d, time(9, 30), NY), "close": datetime.combine(d, time(16), NY)}
                for d in self.days if start <= d <= end]

    def account(self):
        return {"status": "ACTIVE", "equity": self.equity, "cash": 0.0, "buying_power": 2 * self.equity,
                "multiplier": 2.0, "last_equity": self.last_equity, "trading_blocked": False}

    def positions(self): return dict(self.pos)
    def position_rows(self): return [{"symbol": t, "qty": q, "avg_entry_price": 1.0, "market_value": q * CLOSE.get(t, 100),
                                      "current_price": 1.0, "unrealized_pl": 0.0} for t, q in self.pos.items()]
    def open_orders(self): return [o for o in self.orders.values() if o["status"] == "accepted"]
    def order_by_client_id(self, cid): return self.orders.get(cid)
    def order_by_id(self, oid): return next((o for o in self.orders.values() if o["id"] == oid), None)
    def cancel(self, oid): self.order_by_id(oid)["status"] = "canceled"

    def submit_opg(self, symbol, qty, side, cid):
        o = {"id": f"id{len(self.orders)}", "client_order_id": cid, "symbol": symbol, "side": side, "qty": float(qty),
             "status": "accepted", "filled_qty": 0.0, "filled_avg_price": None, "type": "market", "tif": "opg"}
        self.orders[cid] = o
        return o

    def open_session(self):
        for o in self.orders.values():
            if o["status"] == "accepted" and o["tif"] == "opg":
                o.update(status="filled", filled_qty=o["qty"], filled_avg_price=100.0)
                self.pos[o["symbol"]] = self.pos.get(o["symbol"], 0) + (o["qty"] if o["side"] == "buy" else -o["qty"])
                if not self.pos[o["symbol"]]:
                    self.pos.pop(o["symbol"])


@pytest.fixture()
def world(tmp_path, monkeypatch):
    monkeypatch.setattr(bot, "LOGS", tmp_path / "logs")
    monkeypatch.setattr(bot, "PAUSE_FILE", tmp_path / "PAUSE")
    monkeypatch.setattr("src.keys.load", lambda: ({"ALPACA_PAPER": "true"}, {}))
    monkeypatch.setattr("src.live_report.write", lambda *a, **k: None)
    sysd = A.load_system()
    bars = A._bars_for(sysd, S.load().data_end)
    idx = next(iter(bars.values())).index
    return tmp_path, bars, idx


def night(broker, bars, day, equity):
    broker.last_equity, broker.equity = broker.equity, equity
    cut = {t: df.loc[:day] for t, df in bars.items()}
    return bot.run(dry=False, broker=broker, bars=cut, now=datetime.combine(day.date(), time(19, 30), NY))


def test_six_percent_drop_makes_pause_and_only_removing_it_ends_the_pause(world):
    tmp, bars, idx = world
    from datetime import timedelta
    days = [d.date() for d in idx] + [idx[-1].date() + timedelta(days=3)]
    b = FakeBroker(days, 100_000.0)
    r = night(b, bars, idx[-4], 100_000.0)
    assert r["result"].startswith("ok") and r["limits"]["pause"] == "off"
    b.open_session()
    r = night(b, bars, idx[-3], 94_000.0)                       # a 6% drop
    pf = tmp / "PAUSE"
    assert pf.exists() and pf.read_text().startswith("bad-day stop") and "6.0%" in pf.read_text().splitlines()[0]
    assert any("bad-day stop" in a for a in r["alerts"])
    b.open_session()
    r = night(b, bars, idx[-2], 99_000.0)                       # a good day: still paused
    assert pf.exists() and r["limits"]["pause"].startswith("pause: bad-day stop")
    assert any(a.startswith("paused") for a in r["alerts"])
    b.open_session()
    pf.unlink()                                                 # only removing the file ends it
    r = night(b, bars, idx[-1], 99_500.0)
    assert r["limits"]["pause"] == "off" and not any(a.startswith("paused") for a in r["alerts"])
    rows = (tmp / "logs" / "runs.csv").read_text().splitlines()
    assert len(rows) == 5


def books_with(core=None, uso=0, qqq=0):
    b = bot.empty_books(SYS)
    b["core"]["shares"] = dict(core or {})
    if uso:
        b["USO dip-buy"].update(in_trade=True, shares=uso, entry_date="2026-12-10", funded="on_top")
    if qqq:
        b["QQQ breakout"].update(in_trade=True, shares=qqq, entry_date="2026-12-10", funded="on_top")
    return b


def plan(books, dec, lim, equity=100_000.0):
    tg, notes, funded = bot.targets(SYS, "on_top", books, dec, CLOSE, equity, {}, False, lim)
    return {o["client_order_id"]: o for o in bot.plan_orders("2026-12-16", books, tg, funded)}, tg


def test_paused_core_still_switches_and_exits_still_go_out():
    books = books_with(core={"QQQ": 200}, uso=250)              # core in QQQ, USO trade open on borrowed money
    dec = {"core": "GLD", "sleeves": {"USO dip-buy": "exit", "QQQ breakout": "enter"}}
    o, tg = plan(books, json.loads(json.dumps(dec)), {"pause": True, "borrowed_now": 20_000.0})
    assert "2026-12-16-QQQ-sell-core" in o and o["2026-12-16-QQQ-sell-core"]["qty"] == 200
    assert "2026-12-16-GLD-buy-core" in o                         # the core switches
    assert "2026-12-16-USO-sell-USO-dip-buy" in o                 # the exit goes out
    assert not any("breakout" in k and "buy" in k for k in o)     # no new sleeve trade
    total = sum(q * CLOSE[t] for b in tg.values() for t, q in b.items())
    assert total <= 100_000 + 20_000                              # nothing new borrowed


def test_paused_open_trade_keeps_running_and_no_new_borrowing():
    books = books_with(core={"QQQ": 200}, uso=250)
    dec = {"core": "QQQ", "sleeves": {"USO dip-buy": "no change", "QQQ breakout": "enter"}}
    o, tg = plan(books, dec, {"pause": True, "borrowed_now": 20_000.0})
    assert tg["USO dip-buy"]["USO"] == 250 and o == {}


def test_sell_all_queues_a_sell_for_every_position():
    books = books_with(core={"GLD": 300}, uso=250, qqq=40)
    dec = {"core": "QQQ", "sleeves": {"USO dip-buy": "no change", "QQQ breakout": "no change"}}
    o, tg = plan(books, dec, {"pause": True, "sell_all": True})
    held = bot.expected_positions(books)
    sells = {v["symbol"]: v["qty"] for v in o.values() if v["side"] == "sell"}
    assert sells == held and not any(v["side"] == "buy" for v in o.values())
    assert dec["sleeves"] == {"USO dip-buy": "sell all", "QQQ breakout": "sell all"}


def test_drawdown_past_the_limit_funds_new_sleeve_trades_inside_and_recovery_brings_borrowing_back():
    lim = L.borrow_limit()
    st = {}
    hist = [100_000, 120_000, 95_000, 120_000 * (1 - lim) - 1, 100_000, 120_000 * (1 - lim / 2) + 1]
    on = [L.update_borrow_stop(st, e, lim)[0] for e in hist]
    assert on == [False, False, False, True, True, False]
    assert st["high_equity"] == 120_000
    books = books_with(core={"QQQ": 200})
    dec = {"core": "QQQ", "sleeves": {"USO dip-buy": "enter", "QQQ breakout": "no change"}}
    o_on, tg_on = plan(books, json.loads(json.dumps(dec)), {"borrow_stop": True})
    o_off, tg_off = plan(books, json.loads(json.dumps(dec)), {})
    assert tg_on["USO dip-buy"]["USO"] == tg_off["USO dip-buy"]["USO"] == 250
    assert tg_off["core"]["QQQ"] == 200                            # borrowing: the core keeps 100%
    assert tg_on["core"]["QQQ"] == 160                             # inside: the slot comes out of the core
    assert o_on["2026-12-16-QQQ-sell-core"]["qty"] == 40
    _, _, f_on = bot.targets(SYS, "on_top", books, json.loads(json.dumps(dec)), CLOSE, 100_000.0, {}, False, {"borrow_stop": True})
    assert f_on["USO dip-buy"] == "inside"


def test_borrow_resume_by_hand_rearms_after_recovery():
    lim = L.borrow_limit()
    st = {}
    L.update_borrow_stop(st, 100_000, lim)
    assert L.update_borrow_stop(st, 100_000 * (1 - lim) - 1, lim)[0]
    L.borrow_resume(st)
    assert not L.update_borrow_stop(st, 100_000 * (1 - lim) - 2, lim)[0]   # stays off after you say so
    L.update_borrow_stop(st, 100_000, lim)                                  # recovery re-arms it
    assert L.update_borrow_stop(st, 100_000 * (1 - lim) - 1, lim)[0]


def test_pause_file_modes(tmp_path):
    p = tmp_path / "PAUSE"
    assert L.read_pause(p) is None
    L.write_pause("sell all", p)
    assert L.read_pause(p)["mode"] == "sell all"
    L.write_pause("just a pause", p)
    assert L.read_pause(p)["mode"] == "pause"
    assert L.remove_pause(p) and L.read_pause(p) is None
