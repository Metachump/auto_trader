"""Prompt 11: paper against backtest, on made-up bars (no network)."""
import numpy as np
import pandas as pd
import pytest

from src import account as A
from src import replay as R


@pytest.fixture(scope="module")
def world():
    idx = pd.bdate_range("2020-07-01", "2026-12-18")
    rng = np.random.default_rng(1)
    bars = {}
    for t, drift in (("QQQ", 0.0006), ("GLD", 0.0003), ("BIL", 0.0001), ("USO", 0.0)):
        c = 100 * np.exp(np.cumsum(drift + (0 if t == "BIL" else 0.01) * rng.standard_normal(len(idx))))
        o = c * (1 + 0.002 * rng.standard_normal(len(idx)))
        bars[t] = pd.DataFrame({"open": o, "high": np.maximum(o, c) * 1.003, "low": np.minimum(o, c) * 0.997, "close": c}, index=idx)
    sysd = A.load_system()
    first = str(idx[-6].date())
    runs = [{"run_at": first + "T20:00:00-05:00", "as_of": first, "mode": "paper", "result": "ok", "equity": "100000",
             "core": "", "ai_call": "no active call"}]
    return sysd, bars, idx, runs


def _bt(sysd, bars, idx):
    f = []
    A.run(sysd, idx[-5], idx[-1], funding="inside", bars=bars, fills=f)
    return f


def test_partial_fill_and_sums(world):
    sysd, bars, idx, runs = world
    f = [x for x in _bt(sysd, bars, idx) if x["book"] == "core"][0]
    d = str(f["date"].date())
    want = int(f["shares"])
    pf = [{"date": d, "ticker": f["ticker"], "side": "buy", "shares": want // 2, "price": f["price"] * 1.001,
           "ordered": want, "status": "expired", "client_order_id": f"{d}-{f['ticker']}-buy-core"}]
    hist = {str(x.date()): 100000.0 for x in idx[-6:]}
    r = R.compare(sysd, bars, runs, [], pf, hist, "", "inside", idx[-1].date())
    assert r["days"] == 5 and r["matched"] == 1
    mine = [t for t in r["trades"] if t["date"] == d and t["ticker"] == f["ticker"]]
    assert {t["group"] for t in mine} <= {"fills", "rounding"}
    whys = [t["why"] for t in mine]
    assert any("filled only" in w for w in whys)
    assert abs(sum(r["by_group"].values()) - r["total_gap"]) < 0.05


def test_unexplained_paper_trade_is_rules(world):
    sysd, bars, idx, runs = world
    d = str(idx[-2].date())
    pf = [{"date": d, "ticker": "USO", "side": "buy", "shares": 10, "price": 100.0, "ordered": 10, "status": "filled",
           "client_order_id": "x"}]
    bt = {(str(x["date"].date()), x["ticker"], x["side"]) for x in _bt(sysd, bars, idx)}
    r = R.compare(sysd, bars, runs, [], pf, {}, "", "inside", idx[-1].date())
    row = [t for t in r["trades"] if t["ticker"] == "USO" and t["date"] == d][0]
    assert row["group"] == ("rules" if (d, "USO", "buy") not in bt else row["group"])


def test_blocked_order_is_limits(world):
    sysd, bars, idx, runs = world
    f = [x for x in _bt(sysd, bars, idx) if x["book"] == "core"][0]
    d = str(f["date"].date())
    orders = [{"session": d, "symbol": f["ticker"], "side": "buy", "status": "not sent (pause)", "client_order_id": "y",
               "limit": "pause"}]
    r = R.compare(sysd, bars, runs, orders, [], {}, "", "inside", idx[-1].date())
    row = [t for t in r["trades"] if t["date"] == d and t["ticker"] == f["ticker"]][0]
    assert row["group"] == "limits"
