import numpy as np

from src import gates as G
from src import idea_rules as R
import pandas as pd


def _bars(close):
    idx = pd.bdate_range("2020-01-01", periods=len(close))
    c = pd.Series(close, index=idx, dtype=float)
    o = c.shift(1).fillna(c.iloc[0])
    return {"X": pd.DataFrame({"open": o, "high": np.maximum(o, c), "low": np.minimum(c, o), "close": c})}


def test_ten_ideas_with_neighbors_for_every_number():
    assert len(R.IDEAS) == 10
    for _, _, fn, st, label, steps in R.IDEAS:
        assert label in ("snaps_back", "keeps_going")
        fields = set(st.__dataclass_fields__)
        assert set(steps) == fields                      # every number moves one step each way
        assert len(R.neighbors(steps)) == 2 * len(fields)


def test_trades_needed_by_hold():
    gs = G.GateSettings(None, None, None, None)
    assert G.trades_needed("dip_buy", {}, gs) == 15 and G.trades_needed("breakout", {}, gs) == 6
    assert G.trades_needed("x", {"avg_hold_days": 10.0}, gs) == 15
    assert G.trades_needed("x", {"avg_hold_days": 10.5}, gs) == 6


def test_three_down_enters_after_third_lower_close():
    c = list(np.linspace(50, 100, 220)) + [99, 98, 97, 120, 121]
    b = _bars(c)
    out = R.three_down(b, "X")
    assert out["enter"].iloc[223] and out["exit"].iloc[224]
