"""Signals. Each signal is a function of bars only:  f(bars, **params).

bars: dict ticker -> DataFrame(open, high, low, close) on one shared index.
A "position" signal returns a DataFrame of target weights (one column per ticker),
decided at each close and traded at the next open by the backtester.
An "events" signal returns a bool Series: True at a close means buy at the next open.
"""
from __future__ import annotations

import pandas as pd

from .labels import line


def trend_switch(bars: dict[str, pd.DataFrame], engine: str, safe: str, line_bars: int = 200) -> pd.DataFrame:
    """At each close, hold the engine if it closes above its line, otherwise hold the safe asset."""
    c = bars[engine]["close"]
    above = c > line(c, line_bars)              # False while the line doesn't exist yet -> safe
    w = pd.DataFrame(0.0, index=c.index, columns=[engine, safe])
    w.loc[above, engine] = 1.0
    w.loc[~above, safe] = 1.0
    return w
