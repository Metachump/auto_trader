"""Kill lines, statuses, the evening kill check and the rotation checks (Prompt 12)."""
import pandas as pd
import pytest
import yaml

from src import bot
from src import kill as K

SYS = """core: {engine: QQQ, safe: GLD, line_days: 200}
slot: 0.20
sleeves:            # one line per picked sleeve
  - {name: USO dip-buy, ticker: USO, family: DIP-BUY, enabled: true, rsi_below: 10, exit_above_avg_days: 5, max_days: 10, stop: 0.08}
  - {name: QQQ breakout, ticker: QQQ, family: BREAKOUT, enabled: true, high_days: 50, low_days: 20, stop: 0.10}
"""


class Log:
    def __init__(self):
        self.alerts, self.lines = [], []

    def alert(self, m):
        self.alerts.append(m)

    def info(self, m):
        self.lines.append(m)


def closes(vals, start="2026-12-17"):
    return pd.Series(vals, index=pd.bdate_range(start, periods=len(vals)), dtype=float)


def test_curve_marks_open_and_closed_trades():
    c = closes([100, 110, 99, 99, 105])
    tr = [{"entry_date": "2026-12-17", "entry_price": 100, "exit_date": "2026-12-21", "exit_price": 99}]
    eq = K.sleeve_curve(c, tr, "2026-12-17")
    assert eq.iloc[1] == pytest.approx(1.10)
    assert eq.iloc[-1] == pytest.approx(0.99)                     # flat after the exit
    now, worst = K.dd_now(eq)
    assert worst == pytest.approx(0.99 / 1.10 - 1)
    eq2 = K.sleeve_curve(c, [{"entry_date": "2026-12-21", "entry_price": 100, "exit_date": None}], "2026-12-17")
    assert eq2.iloc[-1] == pytest.approx(1.05) and eq2.iloc[1] == 1.0


def test_status_order():
    rv = K.load_review()
    assert K.status_of(-0.5, -0.3, 10, 400, 5, 5, True, rv)[0] == "out"
    assert K.status_of(0, -0.3, 10, 120, 1, 5, False, rv)[0] == "review"      # under half as often
    assert K.status_of(0, -0.3, 50, 120, 12, 5, False, rv)[0] == "review"     # over twice as often
    assert K.status_of(0, -0.3, 2, 60, 1, 5, False, rv)[0] == "watch"         # too soon for review, few trades
    assert K.status_of(-0.16, -0.3, 10, 400, 5, 5, False, rv)[0] == "watch"   # past half its line
    assert K.status_of(-0.10, -0.3, 10, 400, 5, 5, False, rv)[0] == "keep"


def test_set_enabled_keeps_comments(tmp_path):
    p = tmp_path / "system.yaml"; p.write_text(SYS)
    K.set_enabled("USO dip-buy", False, p)
    t = p.read_text()
    assert "# one line per picked sleeve" in t
    s = {x["name"]: x["enabled"] for x in yaml.safe_load(t)["sleeves"]}
    assert s == {"USO dip-buy": False, "QQQ breakout": True}


def _setup(tmp_path, monkeypatch):
    sysf = tmp_path / "system.yaml"; sysf.write_text(SYS)
    lines = {"core": {"line": -0.4262, "worst_tested_dd": -0.2841},
             "sleeves": [{"name": "USO dip-buy", "worst_tested_dd": -0.1618, "line": -0.3236, "tested_trades_per_year": 5.6,
                          "live_since": "2026-12-17"},
                         {"name": "QQQ breakout", "worst_tested_dd": -0.1105, "line": -0.221, "tested_trades_per_year": 2.5,
                          "live_since": "2026-12-17"}]}
    kf = tmp_path / "kill.yaml"; kf.write_text(yaml.safe_dump(lines))
    for k, v in {"SYSTEM": sysf, "KILL": kf, "CHANGES": tmp_path / "changes.csv", "TRADES": tmp_path / "t.csv",
                 "STATUS": tmp_path / "s.json", "LOGS": tmp_path}.items():
        monkeypatch.setattr(K, k, v)
    return sysf


def test_kill_check_switches_a_sleeve_off(tmp_path, monkeypatch):
    sysf = _setup(tmp_path, monkeypatch)
    sysd = yaml.safe_load(SYS)
    bars = {"USO": pd.DataFrame({"close": closes([100, 90, 75, 66])}), "QQQ": pd.DataFrame({"close": closes([500] * 4)})}
    state = {"books": {"USO dip-buy": {"in_trade": True, "entry_date": "2026-12-17", "entry_price": 100, "ticker": "USO"},
                       "QQQ breakout": {"in_trade": False}}}
    sent, log = [], Log()
    r = K.check(sysd, bars, state, 99_000, "2026-12-22", False, log, send=sent.append)
    assert r["killed"] == ["USO dip-buy"] and not r["core_kill"]
    assert next(s for s in sysd["sleeves"] if s["name"] == "USO dip-buy")["enabled"] is False
    assert yaml.safe_load(sysf.read_text())["sleeves"][0]["enabled"] is False
    ch = K.kill_rows()
    assert len(ch) == 1 and ch[0]["what"].startswith("switched off USO dip-buy") and ch[0]["by"] == "kill check"
    assert sent and log.alerts
    # a dry run changes nothing on disk
    sysf.write_text(SYS); (tmp_path / "changes.csv").unlink()
    sysd = yaml.safe_load(SYS)
    r = K.check(sysd, bars, state, 99_000, "2026-12-22", True, Log())
    assert r["killed"] == ["USO dip-buy"] and yaml.safe_load(sysf.read_text())["sleeves"][0]["enabled"] is True
    assert not (tmp_path / "changes.csv").exists()


def test_core_line_latches_and_blocks_entries(tmp_path, monkeypatch):
    _setup(tmp_path, monkeypatch)
    sysd = yaml.safe_load(SYS)
    bars = {"USO": pd.DataFrame({"close": closes([100] * 3)}), "QQQ": pd.DataFrame({"close": closes([500] * 3)})}
    state = {"books": {"USO dip-buy": {}, "QQQ breakout": {}}}
    r = K.check(sysd, bars, state, 55_000, "2026-12-22", False, Log())     # 45% below $100,000
    assert r["core_kill"] and state["core_kill"]["on"] and r["killed"] == []
    r = K.check(sysd, bars, state, 99_000, "2026-12-23", False, Log())     # recovered: still stopped until you lift it
    assert r["core_kill"]
    books = {"core": {"shares": {}}, "USO dip-buy": {"shares": 0, "ticker": "USO"}, "QQQ breakout": {"shares": 0, "ticker": "QQQ"}}
    dec = {"core": "QQQ", "sleeves": {"USO dip-buy": "enter", "QQQ breakout": "no change"}}
    tg, notes, _ = bot.targets({**sysd, "core": {"engine": "QQQ", "safe": "GLD"}}, "inside", books, dec,
                               {"USO": 100, "QQQ": 500, "GLD": 300}, 100_000, {}, False, {"core_kill": True})
    assert tg["USO dip-buy"] == {"USO": 0} and dec["sleeves"]["USO dip-buy"] == "entry blocked (core kill line)"
    assert tg["core"]                                              # the core keeps running


def test_trade_row():
    r = bot.trade_row("USO dip-buy", {"ticker": "USO", "entry_date": "2026-12-18", "entry_price": 80.0}, "2026-12-22", 84.0, "exit")
    assert r["ret"] == pytest.approx(0.05) and list(r) == K.TRADE_COLS


def test_rotation_ticker_and_correlation_checks():
    from src import account as A, bench as BN, rotate as R
    b = BN.load()
    if b.empty:
        pytest.skip("no results/bench.csv")
    system = A.load_system()
    row = b[b.sleeve == "QQQ average stack"].iloc[0]                 # QQQ is the live breakout's ticker, corr 0.86
    cks = {c["check"].split(" on ")[0]: c for c in R.checks(system, "USO dip-buy", row)}
    assert not cks["ticker free"]["pass"] and not cks["correlation 0.6 or lower"]["pass"]
    assert not cks["the evening run can trade it"]["pass"]           # AVERAGE-STACK has backtest rules only
    row = b[b.sleeve == "QQQ average stack"].iloc[0]
    cks = {c["check"].split(" on ")[0]: c for c in R.checks(system, "QQQ breakout", row)}
    assert cks["ticker free"]["pass"]                                # the retired sleeve's ticker doesn't count
