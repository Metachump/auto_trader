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


def _switch(engine_on: pd.Series, engine: str, safe: str) -> pd.DataFrame:
    w = pd.DataFrame(0.0, index=engine_on.index, columns=[engine, safe])
    on = engine_on.fillna(False).astype(bool)
    w.loc[on, engine] = 1.0
    w.loc[~on, safe] = 1.0
    return w


def trend_switch_ema(bars: dict[str, pd.DataFrame], engine: str, safe: str, line_bars: int = 200) -> pd.DataFrame:
    """Same switch with an exponential moving average as the line (needs line_bars of history)."""
    c = bars[engine]["close"]
    ema = c.ewm(span=line_bars, adjust=False, min_periods=line_bars).mean()
    return _switch(c > ema, engine, safe)


def cross_switch(bars: dict[str, pd.DataFrame], engine: str, safe: str, fast: int = 50, slow: int = 200) -> pd.DataFrame:
    """Hold the engine while its 50-bar average is above its 200-bar average, otherwise the safe asset."""
    c = bars[engine]["close"]
    return _switch(line(c, fast) > line(c, slow), engine, safe)
