"""Claude's sleeve ideas (Prompt 4b). Ten rules, each fitting a Prompt 1 label, none a plain
RSI(2) dip-buy or a plain 50-day breakout. Daily bars. Every number is a setting.

Shared mechanics (same as the standard sleeves, via signals._sleeve_machine):
  "above its line" = the close is above its 200-day simple moving average.
  Buy at the next open after the signal close; sell at the next open after the exit close.
  Broker stop below the entry price, counted from the entry day; one trade at a time.
STEPS gives each number's one-step-down and one-step-up neighbors.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .labels import line
from .signals import _sleeve_machine


def _sma(c, n):
    return c.rolling(n, min_periods=n).mean()


def _pos_in_range(df):
    rng = (df["high"] - df["low"]).replace(0, np.nan)
    return (df["close"] - df["low"]) / rng


# 1 ---------------------------------------------------------------- snaps back
@dataclass(frozen=True)
class ThreeDownSettings:
    down_closes: int = 3
    max_closes: int = 7
    stop_pct: float = 0.08
    line_bars: int = 200


def three_down(bars, ticker, **p):
    """Above its line and 3 lower closes in a row. Exit: a close above the prior day's high, or
    the 7th close in the trade. Stop 8%."""
    s = ThreeDownSettings(**p); df = bars[ticker]; c = df["close"]
    lower = (c < c.shift(1)).astype(float)
    entry = ((lower.rolling(s.down_closes, min_periods=s.down_closes).sum() == s.down_closes) & (c > line(c, s.line_bars))).to_numpy()
    exit_rule = (c > df["high"].shift(1)).to_numpy()
    return _sleeve_machine(df, entry, exit_rule, s.stop_pct, s.max_closes)


# 2 ----------------------------------------------------------------
@dataclass(frozen=True)
class LowerBandSettings:
    band_bars: int = 20
    band_sd: float = 2.0
    max_closes: int = 10
    stop_pct: float = 0.08
    line_bars: int = 200


def lower_band(bars, ticker, **p):
    """Above its line and a close below the 20-day SMA minus 2.0 standard deviations. Exit: a close
    above the 20-day SMA, or the 10th close. Stop 8%."""
    s = LowerBandSettings(**p); df = bars[ticker]; c = df["close"]
    m = _sma(c, s.band_bars); sd = c.rolling(s.band_bars, min_periods=s.band_bars).std()
    entry = ((c < m - s.band_sd * sd) & (c > line(c, s.line_bars))).to_numpy()
    exit_rule = (c > m).to_numpy()
    return _sleeve_machine(df, entry, exit_rule, s.stop_pct, s.max_closes)


# 3 ----------------------------------------------------------------
@dataclass(frozen=True)
class WeakCloseSettings:
    bottom_frac: float = 0.15
    max_closes: int = 5
    stop_pct: float = 0.06
    line_bars: int = 200


def weak_close(bars, ticker, **p):
    """Above its line and the close sits in the bottom 15% of the day's range, (close-low)/(high-low).
    Exit: a close above the prior day's high, or the 5th close. Stop 6%."""
    s = WeakCloseSettings(**p); df = bars[ticker]; c = df["close"]
    entry = ((_pos_in_range(df) < s.bottom_frac) & (c > line(c, s.line_bars))).to_numpy()
    exit_rule = (c > df["high"].shift(1)).to_numpy()
    return _sleeve_machine(df, entry, exit_rule, s.stop_pct, s.max_closes)


# 4 ----------------------------------------------------------------
@dataclass(frozen=True)
class TenDayLowSettings:
    low_bars: int = 10
    exit_sma: int = 10
    max_closes: int = 10
    stop_pct: float = 0.08
    line_bars: int = 200


def ten_day_low(bars, ticker, **p):
    """Above its line and the lowest close of the last 10 days, counting that day. Exit: a close
    above the 10-day SMA, or the 10th close. Stop 8%."""
    s = TenDayLowSettings(**p); df = bars[ticker]; c = df["close"]
    entry = ((c <= c.rolling(s.low_bars, min_periods=s.low_bars).min()) & (c > line(c, s.line_bars))).to_numpy()
    exit_rule = (c > _sma(c, s.exit_sma)).to_numpy()
    return _sleeve_machine(df, entry, exit_rule, s.stop_pct, s.max_closes)


# 5 ----------------------------------------------------------------
@dataclass(frozen=True)
class SharpDropSettings:
    drop_pct: float = 0.04
    drop_bars: int = 5
    exit_sma: int = 5
    max_closes: int = 10
    stop_pct: float = 0.08
    line_bars: int = 200


def sharp_drop(bars, ticker, **p):
    """Above its line and the close is at least 4% below the close 5 days earlier. Exit: a close
    above the 5-day SMA, or the 10th close. Stop 8%."""
    s = SharpDropSettings(**p); df = bars[ticker]; c = df["close"]
    entry = ((c <= c.shift(s.drop_bars) * (1 - s.drop_pct)) & (c > line(c, s.line_bars))).to_numpy()
    exit_rule = (c > _sma(c, s.exit_sma)).to_numpy()
    return _sleeve_machine(df, entry, exit_rule, s.stop_pct, s.max_closes)


# 6 ---------------------------------------------------------------- keeps going
@dataclass(frozen=True)
class TightBreakoutSettings:
    high_bars: int = 20          # highest close of the last 20 days; the 20 closes before it set the range
    max_range: float = 0.06
    low_bars: int = 20
    stop_pct: float = 0.10
    line_bars: int = 200


def tight_breakout(bars, ticker, **p):
    """Above its line, the highest close of the last 20 days, and the 20 closes before it spanned
    no more than 6% ((high close - low close) / close). Exit: the lowest close of the last 20 days,
    or a close below its line. Stop 10%."""
    s = TightBreakoutSettings(**p); df = bars[ticker]; c = df["close"]; ln = line(c, s.line_bars)
    prev = c.shift(1)
    span = (prev.rolling(s.high_bars, min_periods=s.high_bars).max() - prev.rolling(s.high_bars, min_periods=s.high_bars).min()) / c
    entry = ((c >= c.rolling(s.high_bars, min_periods=s.high_bars).max()) & (span <= s.max_range) & (c > ln)).to_numpy()
    exit_rule = ((c <= c.rolling(s.low_bars, min_periods=s.low_bars).min()) | (c < ln)).to_numpy()
    return _sleeve_machine(df, entry, exit_rule, s.stop_pct, None)


# 7 ----------------------------------------------------------------
@dataclass(frozen=True)
class MomentumSettings:
    look_bars: int = 126
    sma_bars: int = 50
    stop_pct: float = 0.10
    line_bars: int = 200


def six_month_momentum(bars, ticker, **p):
    """Above its line, the close is above the close 126 days earlier, and above the 50-day SMA.
    Exit: a close below the 50-day SMA. Stop 10%."""
    s = MomentumSettings(**p); df = bars[ticker]; c = df["close"]; m = _sma(c, s.sma_bars)
    entry = ((c > c.shift(s.look_bars)) & (c > m) & (c > line(c, s.line_bars))).to_numpy()
    exit_rule = (c < m).to_numpy()
    return _sleeve_machine(df, entry, exit_rule, s.stop_pct, None)


# 8 ----------------------------------------------------------------
@dataclass(frozen=True)
class StackSettings:
    fast: int = 10
    mid: int = 20
    slow: int = 50
    stop_pct: float = 0.10
    line_bars: int = 200


def average_stack(bars, ticker, **p):
    """Above its line, on the first close where the 10-day SMA is above the 20-day and the 20-day is
    above the 50-day. Exit: a close where the 10-day SMA falls below the 20-day. Stop 10%."""
    s = StackSettings(**p); df = bars[ticker]; c = df["close"]
    f, m, sl = _sma(c, s.fast), _sma(c, s.mid), _sma(c, s.slow)
    stack = (f > m) & (m > sl)
    entry = (stack & ~stack.shift(1, fill_value=False) & (c > line(c, s.line_bars))).to_numpy()
    exit_rule = (f < m).to_numpy()
    return _sleeve_machine(df, entry, exit_rule, s.stop_pct, None)


# 9 ----------------------------------------------------------------
@dataclass(frozen=True)
class StrongCloseSettings:
    high_bars: int = 20
    top_frac: float = 0.20
    exit_sma: int = 10
    stop_pct: float = 0.08
    line_bars: int = 200


def strong_close_breakout(bars, ticker, **p):
    """Above its line, the highest close of the last 20 days, and the close sits in the top 20% of
    the day's range. Exit: a close below the 10-day SMA. Stop 8%."""
    s = StrongCloseSettings(**p); df = bars[ticker]; c = df["close"]
    entry = ((c >= c.rolling(s.high_bars, min_periods=s.high_bars).max()) & (_pos_in_range(df) > 1 - s.top_frac)
             & (c > line(c, s.line_bars))).to_numpy()
    exit_rule = (c < _sma(c, s.exit_sma)).to_numpy()
    return _sleeve_machine(df, entry, exit_rule, s.stop_pct, None)


# 10 ---------------------------------------------------------------
@dataclass(frozen=True)
class PauseSettings:
    pause_bars: int = 5
    take_bars: int = 20
    sma_bars: int = 50
    stop_pct: float = 0.10
    line_bars: int = 200


def uptrend_pause(bars, ticker, **p):
    """Above its line, the 50-day SMA is above the 200-day, and the close is the lowest of the last
    5 days. Exit: the highest close of the last 20 days, or a close below the 50-day SMA. Stop 10%."""
    s = PauseSettings(**p); df = bars[ticker]; c = df["close"]; ln = line(c, s.line_bars); m = _sma(c, s.sma_bars)
    entry = ((c > ln) & (m > ln) & (c <= c.rolling(s.pause_bars, min_periods=s.pause_bars).min())).to_numpy()
    exit_rule = ((c >= c.rolling(s.take_bars, min_periods=s.take_bars).max()) | (c < m)).to_numpy()
    return _sleeve_machine(df, entry, exit_rule, s.stop_pct, None)


LINE = {"line_bars": (150, 250)}
IDEAS = [  # (number, name, function, settings, label, steps)
    (1, "Three down closes", three_down, ThreeDownSettings, "snaps_back",
     {"down_closes": (2, 4), "max_closes": (5, 10), "stop_pct": (0.06, 0.10), **LINE}),
    (2, "Lower band touch", lower_band, LowerBandSettings, "snaps_back",
     {"band_bars": (15, 25), "band_sd": (1.5, 2.5), "max_closes": (7, 15), "stop_pct": (0.06, 0.10), **LINE}),
    (3, "Weak close", weak_close, WeakCloseSettings, "snaps_back",
     {"bottom_frac": (0.10, 0.20), "max_closes": (3, 7), "stop_pct": (0.04, 0.08), **LINE}),
    (4, "10-day low in an uptrend", ten_day_low, TenDayLowSettings, "snaps_back",
     {"low_bars": (7, 15), "exit_sma": (7, 15), "max_closes": (7, 15), "stop_pct": (0.06, 0.10), **LINE}),
    (5, "Sharp 5-day drop", sharp_drop, SharpDropSettings, "snaps_back",
     {"drop_pct": (0.03, 0.05), "drop_bars": (4, 6), "exit_sma": (3, 7), "max_closes": (7, 15), "stop_pct": (0.06, 0.10), **LINE}),
    (6, "Tight-range breakout", tight_breakout, TightBreakoutSettings, "keeps_going",
     {"high_bars": (15, 30), "max_range": (0.04, 0.08), "low_bars": (15, 30), "stop_pct": (0.08, 0.12), **LINE}),
    (7, "Six-month momentum", six_month_momentum, MomentumSettings, "keeps_going",
     {"look_bars": (100, 150), "sma_bars": (40, 60), "stop_pct": (0.08, 0.12), **LINE}),
    (8, "Average stack", average_stack, StackSettings, "keeps_going",
     {"fast": (7, 15), "mid": (15, 30), "slow": (40, 60), "stop_pct": (0.08, 0.12), **LINE}),
    (9, "Strong-close breakout", strong_close_breakout, StrongCloseSettings, "keeps_going",
     {"high_bars": (15, 30), "top_frac": (0.15, 0.25), "exit_sma": (7, 15), "stop_pct": (0.06, 0.10), **LINE}),
    (10, "Pause in an uptrend", uptrend_pause, PauseSettings, "keeps_going",
     {"pause_bars": (3, 7), "take_bars": (15, 30), "sma_bars": (40, 60), "stop_pct": (0.08, 0.12), **LINE}),
]
for _i in IDEAS:
    _i[2].guard_deps = [_sleeve_machine, line]


def neighbors(steps: dict) -> tuple:
    return tuple({k: v} for k, pair in steps.items() for v in pair)
