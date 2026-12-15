import numpy as np
import pandas as pd

from src import account as A


def _bars(seed=1, n=600):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2020-01-01", periods=n)
    out = {}
    for t, mu in (("ENG", 0.0008), ("SAFE", 0.0002), ("BIL", 0.0001), ("SL", 0.0005)):
        c = pd.Series(100 * np.exp(np.cumsum(rng.normal(mu, 0.012, n))), index=idx)
        o = c.shift(1).fillna(100.0) * (1 + rng.normal(0, 0.002, n))
        out[t] = pd.DataFrame({"open": o, "high": np.maximum(o, c) * 1.004, "low": np.minimum(o, c) * 0.996, "close": c})
    return out


SYS = {"core": {"engine": "ENG", "safe": "SAFE", "line_days": 200}, "funding": "on_top", "slot": 0.2, "margin_rate": 0.065,
       "size_rule": False, "cash": "BIL", "cost_per_fill": 0.0005,
       "sleeves": [{"name": "SL dip-buy", "ticker": "SL", "family": "DIP-BUY", "enabled": True, "rsi_below": 10,
                    "exit_above_avg_days": 5, "max_days": 10, "stop": 0.08}]}


def test_on_top_borrows_and_inside_does_not():
    b = _bars()
    idx = b["ENG"].index
    on = A.run(SYS, idx[260], idx[-1], bars=b)
    ins = A.run(SYS, idx[260], idx[-1], funding="inside", bars=b)
    assert len(on.trades) > 0 and len(on.trades) == len(ins.trades)
    assert on.borrowed.max() > 0.15 and on.report["interest_paid"] > 0
    assert ins.borrowed.max() < 0.01
    assert on.report["max_gross"] < 1.3


def test_core_alone_never_borrows():
    b = _bars(2)
    idx = b["ENG"].index
    r = A.run({**SYS, "sleeves": []}, idx[260], idx[-1], bars=b)
    assert r.borrowed.max() < 1e-9 and len(r.trades) == 0


def test_sleeve_params_map():
    assert A.sleeve_params(SYS["sleeves"][0]) == {"rsi_below": 10, "exit_sma": 5, "max_closes": 10, "stop_pct": 0.08}
