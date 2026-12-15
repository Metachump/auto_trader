import numpy as np
import pandas as pd

from src import labels as L


def _series(values, start="2020-01-01"):
    return pd.Series(values, index=pd.bdate_range(start, periods=len(values)), dtype=float)


def test_rsi_bounds_and_drop():
    c = _series(np.r_[np.linspace(100, 110, 30), [105, 100]])
    r = L.rsi(c, 2).dropna()
    assert ((r >= 0) & (r <= 100)).all()
    assert r.iloc[-1] < 10


def test_event_spacing_and_window_end():
    c = _series(np.linspace(100, 200, 400))           # every bar is a new high above the line
    idx = c.index
    start, end = idx[250], idx[349]
    s = L.LabelSettings()
    r = L.keeps_going(c, start, end, s)
    # events at 250, 270, ... and only if the 20-bar exit is still inside the window
    expected = len(range(250, 349 - 20 + 1, 20))
    assert r["events"] == expected


def test_nothing_after_window_changes_result():
    rng = np.random.default_rng(0)
    c = _series(100 * np.cumprod(1 + rng.normal(0.0005, 0.01, 600)))
    start, end = c.index[250], c.index[450]
    a = L.snaps_back(c, start, end)
    c2 = c.copy(); c2.iloc[451:] *= 3                  # change the future
    b = L.snaps_back(c2, start, end)
    assert a == b


def test_holds_up_cash_never_beats_itself():
    rng = np.random.default_rng(1)
    m = _series(100 * np.cumprod(1 + rng.normal(0, 0.01, 600)))
    cash = _series(100 * np.cumprod(np.full(600, 1.0001)))
    r = L.holds_up(cash, m, cash, m.index[250], m.index[-1])
    assert r["label"] is False
