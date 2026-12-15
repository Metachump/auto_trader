import numpy as np
import pandas as pd

from src import backtest as B
from src import signals


def _inputs(n=700, seed=3):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2020-01-01", periods=n)
    vix = pd.Series(20 + np.cumsum(rng.normal(0, 1, n)), index=idx).clip(9, 80)
    st = pd.DataFrame(100 * np.exp(np.cumsum(rng.normal(0.0003, 0.015, (n, 40)), axis=0)), index=idx)
    return {"VIX": pd.DataFrame({"close": vix}), "STOCKS": st}


def test_holds_five_days_from_each_fresh_start():
    f = signals.market_filter(_inputs())
    starts = np.flatnonzero(f["start"].to_numpy() > 0)
    assert len(starts) > 0
    g = f["gold"].to_numpy() > 0
    for s in starts:
        assert g[s:s + 5].all()
        assert f["on"].iloc[s] > 0 and (s == 0 or f["on"].iloc[s - 1] == 0 or g[s - 1])
    assert g.sum() == sum(min(5, len(g) - s) for s in starts)


def test_no_lookahead():
    B._same  # guard compares cut vs full on 30 days
    inp = _inputs()
    full = signals.market_filter(inp)
    for day in inp["VIX"].index[[250, 400, 650]]:
        part = signals.market_filter({k: v.loc[:day] for k, v in inp.items()})
        assert B._same(part.loc[day], full.loc[day])
