import numpy as np
import pandas as pd

from src import screener as SC


def _stock(close, low=None, high=None):
    idx = pd.bdate_range("2020-01-01", periods=len(close))
    c = pd.Series(close, index=idx, dtype=float)
    o = c.shift(1).fillna(c.iloc[0])
    lo = np.minimum(o, c) if low is None else pd.Series(low, index=idx, dtype=float)
    hi = np.maximum(o, c) if high is None else pd.Series(high, index=idx, dtype=float)
    return pd.DataFrame({"open": o, "high": hi, "low": lo, "close": c})


def test_screen_passes_only_dips_in_uptrends():
    up = list(np.linspace(50, 100, 230))
    b = {"A": _stock(up + [88.0]), "B": _stock(up + [99.0])}
    s = SC.screen(b)
    assert not np.isnan(s["A"].iloc[-1]) and np.isnan(s["B"].iloc[-1])


def test_break_even_stop_after_close_above_entry():
    up = list(np.linspace(50, 100, 230))
    close = up + [88.0, 90.0, 92.0, 89.0, 89.0]      # signal close 88 -> buy at open 88 next day
    df = _stock(close)
    df.iloc[-2, df.columns.get_loc("low")] = 85.0    # dips to 85 after a close above entry
    b = {"A": df}
    idx = df.index
    r = SC.simulate(b, None, idx[200], idx[-1], cost=0.0, money=1000.0)
    t = r["trades"]
    assert t.iloc[0]["how"] == "break-even stop" and np.isclose(t.iloc[0]["exit_price"], 88.0)
