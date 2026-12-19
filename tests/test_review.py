"""The review (Prompt 13): due parts, state, short months, quarterly proposals that change nothing."""
import csv
from datetime import date

import pytest

from src import kill as K
from src import review as RV


def _status():
    return {"as_of": "x", "core": {"drawdown": -0.02, "deepest": -0.03, "line": -0.4262, "stopped_entries": False},
            "sleeves": [{"name": "USO dip-buy", "drawdown": -0.05, "line": -0.3236, "live_trades": 6, "status": "keep",
                         "why": "no removal rule applies"},
                        {"name": "QQQ breakout", "drawdown": 0.0, "line": -0.221, "live_trades": 1, "status": "watch",
                         "why": "1 live trades (under 5)"}]}


def _replay():
    return {"equity": [{"date": "2026-09-28", "paper_equity": 101000.0}, {"date": "2026-10-02", "paper_equity": 101500.0}],
            "paper_fills": [{"date": "2026-09-29", "ticker": "USO", "side": "buy", "shares": 250, "price": 80.0, "client_order_id": "a"}],
            "trades": [{"date": "2026-09-29", "group": "fills", "gap_usd": -12.5}],
            "by_group": {"fills": -40.0, "timing": 0.0, "data": 0.0, "rounding": 3.0, "limits": 0.0, "rules": 0.0},
            "total_gap": -37.0, "tracking_pct": -0.04, "rules_gaps": 0, "days": 40}


@pytest.fixture
def tmp(tmp_path, monkeypatch):
    logs = tmp_path / "logs"; logs.mkdir()
    for k, v in {"LOGS": logs, "REV": tmp_path / "reviews", "STATE": tmp_path / "reviews" / "state.json",
                 "REPORTS": tmp_path / "reports", "SECTION": tmp_path / "13.html"}.items():
        monkeypatch.setattr(RV, k, v)
    monkeypatch.setattr(K, "TRADES", logs / "sleeve_trades.csv")
    monkeypatch.setattr(K, "CHANGES", logs / "changes.csv")
    monkeypatch.setattr(RV, "section", lambda *a, **k: None)
    return tmp_path


def _runs(logs, first, last):
    with (logs / "runs.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["run_at", "as_of", "mode", "result", "equity", "core", "ai_call"])
        w.writeheader()
        for d in RV.trading_days(first, last):
            w.writerow({"run_at": f"{d}T19:15:00", "as_of": str(d), "mode": "paper", "result": "ok", "equity": 100500,
                        "core": "QQQ", "ai_call": "no active call"})


def test_dates():
    assert RV.week_of(date(2026, 12, 19)) == (date(2026, 12, 14), date(2026, 12, 18))
    assert RV.saturday_on_or_after(date(2027, 1, 1)) == date(2027, 1, 2)
    assert max(RV.trading_days(*RV.quarter_bounds("2026-Q4"))) == date(2026, 12, 31)
    assert len(RV.trading_days(date(2026, 12, 18), date(2026, 12, 31))) == 9     # Christmas closed


def test_before_trading_nothing_to_compare(tmp):
    r = RV.run(date(2026, 12, 19), send=False, status_fn=_status)
    w = next(p for p in r["parts"] if p["part"] == "weekly")
    assert w["status"] == "nothing to compare yet"
    text = (tmp / "reports" / "weekly" / "2026-12-19.md").read_text()
    assert "Nothing to compare yet" in text.splitlines()[1]
    assert r["due"]["monthly"]["next"] == "2027-01-02" and r["due"]["quarterly"]["next"] == "2027-01-02"
    assert "short report: 9 live trading days" in text


def test_all_parts_due_and_once(tmp, monkeypatch):
    _runs(tmp / "logs", date(2026, 8, 3), date(2026, 10, 2))
    with (tmp / "logs" / "sleeve_trades.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=K.TRADE_COLS); w.writeheader()
        w.writerow({"sleeve": "USO dip-buy", "ticker": "USO", "entry_date": "2026-08-10", "entry_price": 70, "exit_date": "2026-08-14",
                    "exit_price": 72.1, "how": "exit", "ret": 0.03})
    sys_before = K.SYSTEM.read_text()
    called = []
    r = RV.run(date(2026, 10, 3), send=False, replay_fn=_replay, status_fn=_status, run_repick=lambda d: called.append(d) or "")
    mon = [p for p in r["parts"] if p["part"] == "monthly"]
    assert [p["status"] for p in mon] == ["done", "done"], r["parts"]
    assert called == [date(2026, 9, 30)]
    q = (tmp / "reports" / "quarterly" / "2026-Q3.md").read_text()
    assert "--retire" in q and "nothing was changed" in q
    assert K.SYSTEM.read_text() == sys_before                                  # rule changes: 0
    st = RV.load_state()
    assert set(st["monthly"]["done"]) == {"2026-08", "2026-09"} and "2026-Q3" in st["quarterly"]["done"]
    assert st["quarterly"]["proposals"]["2026-Q3"]["status"] == "waiting for your yes"
    m = (tmp / "reports" / "monthly" / "2026-08.md").read_text()
    assert "| USO dip-buy | 1 (" in m and "100.0%" in m
    wk = (tmp / "reports" / "weekly" / "2026-10-03.md").read_text().splitlines()
    assert wk[1].startswith("Return +1.00% this week") and "1 fill." in wk[1]
    # the next run doesn't do a part twice
    called.clear()
    r2 = RV.run(date(2026, 10, 3), send=False, replay_fn=_replay, status_fn=_status, run_repick=lambda d: called.append(d) or "")
    assert not called and "already done" in r2["parts"][0]["status"]


def test_missing_data_stays_pending(tmp):
    _runs(tmp / "logs", date(2026, 8, 3), date(2026, 10, 2))
    def boom(d):
        raise RuntimeError("no data yet")
    r = RV.run(date(2026, 10, 3), send=False, replay_fn=_replay, status_fn=_status, run_repick=boom)
    assert any(p["part"] == "quarterly" and p["status"].startswith("pending") for p in r["parts"])
    st = RV.load_state()
    assert "2026-Q3" in st["quarterly"]["pending"] and "2026-Q3" not in st["quarterly"]["done"]
