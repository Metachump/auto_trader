"""The three asset labels: KEEPS GOING, SNAPS BACK, HOLDS UP.

Every later prompt imports these so the definitions never drift. The window and the
event minimums are settings (LabelSettings plus start/end arguments), because the
quarterly re-pick reuses this code with different ones.

A "day" is one bar. Each series is measured on its own bars; HOLDS UP compares against
the market ticker, so its inputs must already be lined up on the market ticker's days.
"Its line" is the 200-bar simple moving average of the close.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class LabelSettings:
    line_bars: int = 200            # "its line"
    # KEEPS GOING
    high_bars: int = 50             # close is the highest close of the last 50 bars, counting that bar
    keeps_hold_bars: int = 20       # return measured to the close 20 bars later
    keeps_gap_bars: int = 20        # skip events fewer than 20 bars after the last kept one
    keeps_min_events: int = 6
    # SNAPS BACK
    rsi_bars: int = 2
    rsi_below: float = 10.0
    snap_hold_bars: int = 5
    snap_gap_bars: int = 5
    snap_min_events: int = 12
    # HOLDS UP
    holds_max_corr: float = 0.5


DEFAULT = LabelSettings()


# ---------- building blocks ----------
def line(close: pd.Series, bars: int = DEFAULT.line_bars) -> pd.Series:
    return close.rolling(bars, min_periods=bars).mean()


def rsi(close: pd.Series, bars: int = 2) -> pd.Series:
    """Wilder's RSI."""
    d = close.diff()
    up = d.clip(lower=0).ewm(alpha=1 / bars, adjust=False, min_periods=bars).mean()
    dn = (-d.clip(upper=0)).ewm(alpha=1 / bars, adjust=False, min_periods=bars).mean()
    rs = up / dn
    out = 100 - 100 / (1 + rs)
    out[(dn == 0) & up.notna()] = 100.0
    return out


def uptrend(close: pd.Series, s: LabelSettings = DEFAULT) -> pd.Series:
    """True when the close is above its line, False below, NaN before the line exists."""
    ln = line(close, s.line_bars)
    return (close > ln).where(ln.notna())


def _window_positions(close: pd.Series, start, end) -> np.ndarray:
    idx = close.index
    return np.flatnonzero((idx >= pd.Timestamp(start)) & (idx <= pd.Timestamp(end)))


def _event_study(close: pd.Series, signal: pd.Series, start, end, hold: int, gap: int) -> dict:
    """Events where `signal` is True inside the window, spaced at least `gap` bars apart,
    whose `hold`-bar forward close is also inside the window. Edge = mean event return
    minus mean of every `hold`-bar return inside the window."""
    close = close.dropna()
    signal = signal.reindex(close.index).fillna(False).astype(bool).to_numpy()
    pos = _window_positions(close, start, end)
    if len(pos) <= hold:
        return {"edge": np.nan, "events": 0, "event_mean": np.nan, "base_mean": np.nan}
    first, last = pos[0], pos[-1]
    c = close.to_numpy()
    starts = np.arange(first, last - hold + 1)
    base = c[starts + hold] / c[starts] - 1
    kept, prev = [], None
    for p in starts:
        if signal[p] and (prev is None or p - prev >= gap):
            kept.append(p)
            prev = p
    kept = np.array(kept, dtype=int)
    ev = c[kept + hold] / c[kept] - 1 if len(kept) else np.array([])
    em = float(ev.mean()) if len(ev) else np.nan
    bm = float(base.mean())
    return {"edge": em - bm if len(ev) else np.nan, "events": int(len(kept)),
            "event_mean": em, "base_mean": bm}


# ---------- the labels ----------
def keeps_going(close: pd.Series, start, end, s: LabelSettings = DEFAULT) -> dict:
    close = close.dropna()
    hi = close.rolling(s.high_bars, min_periods=s.high_bars).max()
    sig = (close >= hi) & (close > line(close, s.line_bars))
    r = _event_study(close, sig, start, end, s.keeps_hold_bars, s.keeps_gap_bars)
    r["label"] = bool(r["events"] >= s.keeps_min_events and r["edge"] > 0)
    return r


def snaps_back(close: pd.Series, start, end, s: LabelSettings = DEFAULT, side: str = "above") -> dict:
    """side='above' is the label; side='below' is the same test for closes below the line."""
    close = close.dropna()
    ln = line(close, s.line_bars)
    trend = close > ln if side == "above" else close < ln
    sig = (rsi(close, s.rsi_bars) < s.rsi_below) & trend
    r = _event_study(close, sig, start, end, s.snap_hold_bars, s.snap_gap_bars)
    r["label"] = bool(r["events"] >= s.snap_min_events and r["edge"] > 0)
    return r


def annualized(returns: pd.Series, bars_per_year: float) -> float:
    r = returns.dropna()
    if r.empty:
        return np.nan
    return float(np.prod(1 + r) ** (bars_per_year / len(r)) - 1)


def market_downtrend_days(market_close: pd.Series, start, end, s: LabelSettings = DEFAULT) -> pd.Index:
    """Market-ticker days inside the window whose return is earned while the market was in a
    downtrend, i.e. the previous close was below its line (known before the day starts)."""
    prev_up = uptrend(market_close, s).shift(1)
    w = market_close.index[(market_close.index >= pd.Timestamp(start)) & (market_close.index <= pd.Timestamp(end))]
    return w[(prev_up.reindex(w) == False).to_numpy()]  # noqa: E712


def holds_up(asset_close: pd.Series, market_close: pd.Series, cash_close: pd.Series,
             start, end, s: LabelSettings = DEFAULT, bars_per_year: float | None = None) -> dict:
    """All three series must be lined up on the market ticker's days."""
    idx = market_close.dropna().index
    a = asset_close.reindex(idx).ffill().pct_change()
    m = market_close.reindex(idx).pct_change()
    c = cash_close.reindex(idx).ffill().pct_change()
    inw = (idx >= pd.Timestamp(start)) & (idx <= pd.Timestamp(end))
    if bars_per_year is None:
        span = (idx[inw][-1] - idx[inw][0]).days / 365.25
        bars_per_year = inw.sum() / span
    down = market_downtrend_days(market_close.dropna(), start, end, s)
    a_down = annualized(a.reindex(down), bars_per_year)
    c_down = annualized(c.reindex(down), bars_per_year)
    corr = float(a[inw].corr(m[inw]))
    return {"down_return": a_down, "cash_down_return": c_down, "corr": corr, "down_days": int(len(down)),
            "label": bool(a_down > c_down and corr < s.holds_max_corr)}
