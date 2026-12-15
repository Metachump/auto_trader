import numpy as np
import pandas as pd

from src import gates as G
from src import signals


def _bars(close, low=None):
    idx = pd.bdate_range("2020-01-01", periods=len(close))
    c = pd.Series(close, index=idx, dtype=float)
    o = c.shift(1).fillna(c.iloc[0])
    lo = c if low is None else pd.Series(low, index=idx, dtype=float)
    return {"X": pd.DataFrame({"open": o, "high": np.maximum(o, c), "low": np.minimum(lo, o), "close": c})}


def test_stop_counts_from_entry_day():
    b = _bars([100.0] * 10)
    df = b["X"]
    entry = np.zeros(10, bool); entry[2] = True
    out = signals._sleeve_machine(df.assign(low=df["low"].where(df.index != df.index[3], 50.0)),
                                  entry, np.zeros(10, bool), 0.08, 10)
    assert out["stopped"].iloc[3] and np.isclose(out["fill"].iloc[3], 92.0)


def test_max_closes_exit():
    b = _bars([100.0] * 20)
    entry = np.zeros(20, bool); entry[1] = True
    out = signals._sleeve_machine(b["X"], entry, np.zeros(20, bool), 0.5, 10)
    assert out["enter"].iloc[2] and out["exit"].iloc[12]


def test_gate_settings_and_families():
    assert G.FAMILIES["dip_buy"].min_trades == 15 and G.FAMILIES["breakout"].min_trades == 6
    assert len(G.FAMILIES["dip_buy"].neighbors) == 4 and len(G.FAMILIES["breakout"].neighbors) == 4
    assert G.GATES[-1] == "locked test"


def test_funnel_counts():
    c = [{"gates": {"fits": True, "profitable": False}}, {"gates": {g: True for g in G.GATES}}]
    f = G.funnel(c)
    assert [x["left"] for x in f] == [2, 2, 1, 1, 1, 1, 1]
