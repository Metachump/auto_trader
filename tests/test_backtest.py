import numpy as np
import pandas as pd
import pytest

from src import backtest as B
from src.engine_check import fake_bars, flag_signal, cheating_signal

C = 0.0005


def _manual_avg(b):
    df = b["FAKE"]; o = df["open"].to_numpy(); f = df["flag"].to_numpy()
    t = np.flatnonzero(f); t = t[t + 2 < len(o)]
    return float(np.mean(o[t + 2] / o[t + 1] * (1 - C) / (1 + C) - 1)), len(t)


@pytest.mark.parametrize("seed,plant", [(7, 0.01), (8, 0.0)])
def test_events_match_hand_calculation(seed, plant):
    b = fake_bars(seed, plant)
    r = B.run(b, flag_signal, kind="events", ticker="FAKE", cash_ticker="", cost_rate=C, skip_guard=True)
    avg, n = _manual_avg(b)
    assert r.report["trades"] == n
    assert r.report["avg_trade"] == pytest.approx(avg, rel=1e-9)


def test_buy_and_hold_pays_one_buy_cost():
    b = {k: v.drop(columns="flag") for k, v in fake_bars(8).items()}
    hold = lambda bars: pd.DataFrame({"FAKE": 1.0}, index=bars["FAKE"].index)
    r = B.run(b, hold, cash_ticker="", cost_rate=C, skip_guard=True)
    o1, cl = b["FAKE"]["open"].iloc[1], b["FAKE"]["close"].iloc[-1]
    assert r.equity.iloc[-1] == pytest.approx(100_000 / (1 + C) * cl / o1, rel=1e-9)


def test_guard_stops_cheating(tmp_path, monkeypatch):
    monkeypatch.setattr(B, "GUARD_FILE", tmp_path / "g.json")
    with pytest.raises(B.LookAheadError, match="signal uses future data"):
        B.guard(cheating_signal, fake_bars(7, 0.01))
    assert B.guard(flag_signal, fake_bars(7, 0.01))["status"] == "passed"
    assert B.guard(flag_signal, fake_bars(7, 0.01))["status"] == "passed earlier"
