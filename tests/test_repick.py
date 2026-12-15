"""The re-pick never reads the future: as of a quarter end in the middle of the data, the roster
from the full data, from data cut at that date, and from data whose later bars are noise all match."""
import json

import numpy as np
import pandas as pd
import pytest

from src import repick as R
from src import settings as S

D = pd.Timestamp("2023-09-29")   # last trading day of 2023 Q3, the middle of 2020-07-01..2026-10-23


def _full():
    cfg = S.load()
    try:
        return R.bars_as_of(cfg.data_end, cfg)
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"saved bars not available: {e}")


def _strip(r):
    return json.loads(json.dumps({k: r[k] for k in ("roster", "candidates", "labels", "ranking", "windows")}, default=float))


def test_roster_full_vs_cut():
    full = _full()
    a = R.pick(D, full)
    b = R.pick(D, {t: df.loc[:D] for t, df in full.items()})
    assert _strip(a) == _strip(b)
    assert a["last_bar"] == str(D.date())


def test_roster_ignores_noise_after_D():
    full = _full()
    rng = np.random.default_rng(0)
    noisy = {}
    for t, df in full.items():
        df = df.copy()
        after = df.index > D
        df.loc[after, ["open", "high", "low", "close"]] = rng.uniform(1, 500, (after.sum(), 4))
        noisy[t] = df
    assert _strip(R.pick(D, full)) == _strip(R.pick(D, noisy))


def test_windows():
    w = R.windows("2026-09-30")
    assert (w["recent_start"], w["recent_end"]) == (pd.Timestamp("2025-10-01").date(), pd.Timestamp("2026-09-30").date())
    assert (w["pick_start"], w["pick_end"]) == (pd.Timestamp("2023-10-01").date(), pd.Timestamp("2025-09-30").date())
