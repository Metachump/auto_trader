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


# ======================= SLEEVES =======================
# Sleeve signals are a small state machine run on one ticker's bars. Each day's row is
# worked out from bars up to that day only (the entry price is that day's open, the stop
# is checked against that day's low), so they go through the same look-ahead guard.
# Columns returned, one row per bar:
#   enter    buy at this bar's open (decided at the previous close)
#   exit     sell at this bar's open (decided at the previous close)
#   stopped  the broker stop was hit during this bar; fill = the fill price
#   holding  in a trade at this bar's close
#   pos      what to hold going into the next open (1 or 0)
from dataclasses import dataclass, asdict  # noqa: E402

import numpy as np  # noqa: E402

from .labels import rsi as _rsi  # noqa: E402


@dataclass(frozen=True)
class DipBuySettings:
    rsi_bars: int = 2
    rsi_below: float = 10.0
    line_bars: int = 200
    exit_sma: int = 5          # sell after a close above the 5-day simple moving average
    max_closes: int = 10       # ...or after the 10th close in the trade
    stop_pct: float = 0.08     # broker stop 8% below the entry price, from the entry day


@dataclass(frozen=True)
class BreakoutSettings:
    high_bars: int = 50        # buy after the highest close of the last 50 days, counting that day
    low_bars: int = 20         # sell after the lowest close of the last 20 days, counting that day
    line_bars: int = 200       # ...or a close below the line
    stop_pct: float = 0.10


def _sleeve_machine(df: pd.DataFrame, entry: np.ndarray, exit_rule: np.ndarray, stop_pct: float,
                    max_closes: int | None = None) -> pd.DataFrame:
    o, lo = df["open"].to_numpy(float), df["low"].to_numpy(float)
    n = len(df)
    out = {k: np.zeros(n, bool) for k in ("enter", "exit", "stopped", "holding")}
    fill, pos = np.full(n, np.nan), np.zeros(n)
    in_trade = pend_in = pend_out = False
    stop = np.nan
    closes = 0
    for d in range(n):
        if pend_out:                                   # sell at this open
            out["exit"][d], in_trade, pend_out = True, False, False
        if pend_in:                                    # buy at this open
            out["enter"][d], in_trade, pend_in = True, True, False
            stop, closes = o[d] * (1 - stop_pct), 0
        if in_trade and lo[d] <= stop:                 # broker stop, counts from the entry day
            out["stopped"][d], fill[d], in_trade = True, min(o[d], stop), False
        if in_trade:
            closes += 1
            if exit_rule[d] or (max_closes is not None and closes >= max_closes):
                pend_out = True
        elif entry[d]:
            pend_in = True
        out["holding"][d] = in_trade
        pos[d] = 1.0 if (in_trade and not pend_out) or pend_in else 0.0
    res = pd.DataFrame(out, index=df.index)
    res["fill"], res["pos"] = fill, pos
    return res


def dip_buy(bars: dict[str, pd.DataFrame], ticker: str, **params) -> pd.DataFrame:
    """DIP-BUY (for SNAPS BACK tickers): buy at the next open after a close with RSI(2) below 10
    while above its line. Sell at the next open after a close above the 5-day SMA or after the
    10th close in the trade, whichever is first. Broker stop 8% below the entry price."""
    s = DipBuySettings(**params)
    df = bars[ticker]
    c = df["close"]
    entry = ((_rsi(c, s.rsi_bars) < s.rsi_below) & (c > line(c, s.line_bars))).to_numpy()
    exit_rule = (c > c.rolling(s.exit_sma, min_periods=s.exit_sma).mean()).to_numpy()
    return _sleeve_machine(df, entry, exit_rule, s.stop_pct, s.max_closes)


def breakout(bars: dict[str, pd.DataFrame], ticker: str, **params) -> pd.DataFrame:
    """BREAKOUT (for KEEPS GOING tickers): buy at the next open after a close that's the highest
    close of the last 50 days (counting that day) while above its line. Sell at the next open
    after a close that's the lowest close of the last 20 days (counting that day) or a close
    below its line. Broker stop 10% below the entry price."""
    s = BreakoutSettings(**params)
    df = bars[ticker]
    c = df["close"]
    ln = line(c, s.line_bars)
    entry = ((c >= c.rolling(s.high_bars, min_periods=s.high_bars).max()) & (c > ln)).to_numpy()
    exit_rule = ((c <= c.rolling(s.low_bars, min_periods=s.low_bars).min()) | (c < ln)).to_numpy()
    return _sleeve_machine(df, entry, exit_rule, s.stop_pct, None)


dip_buy.guard_deps = [_sleeve_machine]
breakout.guard_deps = [_sleeve_machine]


# ---------------- bench: Claude's ideas that passed every gate (Prompt 4b) ----------------
# The rules live in src/idea_rules.py, imported here unchanged so the code that was tested (and
# whose hash is in results/locked_test_log.json) is the code on the bench. Bench only: nothing
# here goes into the account. Each rule is listed with the tickers it passed on.
from .idea_rules import (three_down, ten_day_low, tight_breakout, six_month_momentum,  # noqa: E402
                         average_stack, strong_close_breakout, uptrend_pause)

BENCH = {
    "three_down": (three_down, ["XLK"]),
    "ten_day_low": (ten_day_low, ["QQQ", "XLI", "XLC"]),
    "tight_breakout": (tight_breakout, ["XLF", "XLC", "SHY"]),
    "six_month_momentum": (six_month_momentum, ["QQQ", "XLK", "XLF", "XLC", "SHY"]),
    "average_stack": (average_stack, ["QQQ", "XLK", "XLC", "SHY", "USO"]),
    "strong_close_breakout": (strong_close_breakout, ["QQQ", "XLC"]),
    "uptrend_pause": (uptrend_pause, ["XLK"]),
}


# ---------------- market filter (Prompt 6) ----------------
def market_filter(bars: dict[str, pd.DataFrame], vix_days: int = 365, breadth_above: float = 0.50,
                  line_bars: int = 200, hold_days: int = 5) -> pd.DataFrame:
    """A condition on the whole market that sends the core to gold for a while.

    bars["VIX"]["close"]  VIX close (FRED VIXCLS) on the trading calendar.
    bars["STOCKS"]        one column of closes per S&P 500 stock (NaN where a stock has no bar).
    At each close:
      vix_high  VIX is above the median of its values in the `vix_days` calendar days before
                that close (that close itself not included).
      breadth   share of stocks closing above their own `line_bars`-day line, out of the stocks
                that have a line that day.
      on        vix_high and breadth > `breadth_above`.
    The filter starts on a close where `on` turns true (it was false the close before) and no
    hold is running. It then holds gold for `hold_days` days: `gold` is True on that close and
    the next hold_days-1 closes, so the core holds gold for hold_days opens and then goes back to
    normal trading. A new start needs `on` to turn true again after the hold.
    """
    v = bars["VIX"]["close"].astype(float)
    med = v.rolling(f"{vix_days}D", closed="left").median()
    vix_high = (v > med) & med.notna() & v.notna()
    st = bars["STOCKS"].astype(float)
    ln = st.rolling(line_bars, min_periods=line_bars).mean()
    has = ln.notna() & st.notna()
    above = (st > ln) & has
    n = has.sum(axis=1)
    breadth = (above.sum(axis=1) / n.where(n > 0)).astype(float)
    on = (vix_high & (breadth > breadth_above)).to_numpy()
    gold = [False] * len(on)
    start = [False] * len(on)
    left = 0
    for i in range(len(on)):
        if left > 0:
            gold[i] = True; left -= 1
        elif on[i] and (i == 0 or not on[i - 1]):
            start[i] = gold[i] = True; left = hold_days - 1
    return pd.DataFrame({"vix": v, "vix_median": med, "breadth": breadth, "on": on.astype(float),
                         "start": pd.Series(start, index=v.index).astype(float),
                         "gold": pd.Series(gold, index=v.index).astype(float)}, index=v.index)
