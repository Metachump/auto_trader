"""Signals. Each signal is a function of bars only:  f(bars, **params).

bars: dict ticker -> DataFrame(open, high, low, close) on one shared index.
A "position" signal returns a DataFrame of target weights (one column per ticker),
decided at each close and traded at the next open by the backtester.
An "events" signal returns a bool Series: True at a close means buy at the next open.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


# ======================= BUILDING BLOCKS =======================
# Every rule the backtest and the bot use is built from these, here and only here.
WILD_VOL_BARS = 20
WILD_MEDIAN_BARS = 252


def line(close: pd.Series, bars: int = 200) -> pd.Series:
    """The line: simple moving average of the last `bars` closes (NaN until there are enough)."""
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


def wild_days(close: pd.Series) -> pd.Series:
    """Wild at a close: the 20-day volatility of daily returns is above its own median over the
    252 days up to that close. Calm otherwise."""
    vol = close.pct_change().rolling(WILD_VOL_BARS, min_periods=WILD_VOL_BARS).std()
    med = vol.rolling(WILD_MEDIAN_BARS, min_periods=WILD_MEDIAN_BARS).median()
    return (vol > med).fillna(False)


def regime(close: pd.Series, line_bars: int = 200) -> pd.DataFrame:
    """Per close: above (close above its line) and wild (see wild_days)."""
    return pd.DataFrame({"above": close > line(close, line_bars), "wild": wild_days(close)}, index=close.index)


def trend_switch(bars: dict[str, pd.DataFrame], engine: str, safe: str, line_bars: int = 200) -> pd.DataFrame:
    """At each close, hold the engine if it closes above its line, otherwise hold the safe asset."""
    c = bars[engine]["close"]
    above = c > line(c, line_bars)              # False while the line doesn't exist yet -> safe
    w = pd.DataFrame(0.0, index=c.index, columns=[engine, safe])
    w.loc[above, engine] = 1.0
    w.loc[~above, safe] = 1.0
    return w


def core_holding(bars: dict[str, pd.DataFrame], engine: str, safe: str, line_bars: int = 200) -> pd.Series:
    """The ticker the core holds at the next open, decided at each close (the trend switch)."""
    w = trend_switch(bars, engine, safe, line_bars)
    return pd.Series(np.where(w[engine].to_numpy() > 0, engine, safe), index=w.index, dtype=object)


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


_rsi = rsi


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


def dip_buy_rules(bars: dict[str, pd.DataFrame], ticker: str, **params) -> dict:
    """DIP-BUY rules at each close: entry, exit_rule, plus the stop and the most closes in a trade."""
    s = DipBuySettings(**params)
    c = bars[ticker]["close"]
    entry = ((_rsi(c, s.rsi_bars) < s.rsi_below) & (c > line(c, s.line_bars))).to_numpy()
    exit_rule = (c > c.rolling(s.exit_sma, min_periods=s.exit_sma).mean()).to_numpy()
    return {"entry": entry, "exit_rule": exit_rule, "stop_pct": s.stop_pct, "max_closes": s.max_closes}


def dip_buy(bars: dict[str, pd.DataFrame], ticker: str, **params) -> pd.DataFrame:
    """DIP-BUY (for SNAPS BACK tickers): buy at the next open after a close with RSI(2) below 10
    while above its line. Sell at the next open after a close above the 5-day SMA or after the
    10th close in the trade, whichever is first. Broker stop 8% below the entry price."""
    r = dip_buy_rules(bars, ticker, **params)
    return _sleeve_machine(bars[ticker], r["entry"], r["exit_rule"], r["stop_pct"], r["max_closes"])


def breakout_rules(bars: dict[str, pd.DataFrame], ticker: str, **params) -> dict:
    """BREAKOUT rules at each close: entry, exit_rule, plus the stop (no closes limit)."""
    s = BreakoutSettings(**params)
    c = bars[ticker]["close"]
    ln = line(c, s.line_bars)
    entry = ((c >= c.rolling(s.high_bars, min_periods=s.high_bars).max()) & (c > ln)).to_numpy()
    exit_rule = ((c <= c.rolling(s.low_bars, min_periods=s.low_bars).min()) | (c < ln)).to_numpy()
    return {"entry": entry, "exit_rule": exit_rule, "stop_pct": s.stop_pct, "max_closes": None}


def breakout(bars: dict[str, pd.DataFrame], ticker: str, **params) -> pd.DataFrame:
    """BREAKOUT (for KEEPS GOING tickers): buy at the next open after a close that's the highest
    close of the last 50 days (counting that day) while above its line. Sell at the next open
    after a close that's the lowest close of the last 20 days (counting that day) or a close
    below its line. Broker stop 10% below the entry price."""
    r = breakout_rules(bars, ticker, **params)
    return _sleeve_machine(bars[ticker], r["entry"], r["exit_rule"], r["stop_pct"], r["max_closes"])


RULES = {dip_buy: dip_buy_rules, breakout: breakout_rules}


def sleeve_tonight(rules: dict, d: int, in_trade: bool, closes_in_trade: int = 0) -> str:
    """What a sleeve does at the next open, decided at close d. The same steps as _sleeve_machine
    after its open: in a trade, exit after a close that meets the exit rule or the closes limit
    (closes_in_trade counts the entry day); flat, enter after an entry close. A sleeve in a trade
    ignores new entry signals. Returns "enter", "exit" or "no change"."""
    if in_trade:
        mc = rules["max_closes"]
        if rules["exit_rule"][d] or (mc is not None and closes_in_trade >= mc):
            return "exit"
        return "no change"
    return "enter" if rules["entry"][d] else "no change"


def stop_price(fill: float, stop_pct: float) -> float:
    """The broker stop for a sleeve entry: stop_pct below the fill price, rounded down to the cent."""
    return float(np.floor(round(fill * (1 - stop_pct) * 100, 6)) / 100)


# ---------------- AI call coverage (Prompt 7 calls, used live by the bot) ----------------
def ai_call_starts(calls: list[dict], opens: list) -> list[tuple[int, dict]]:
    """calls: dicts with saved_at (tz-aware, New York), action and days. opens: the session open
    times in order (tz-aware). A call starts at the first open after it was saved."""
    out = []
    for c in calls:
        i = next((k for k, o in enumerate(opens) if o > c["saved_at"]), None)
        if i is not None:
            out.append((i, c))
    return out


def ai_call_covering(calls: list[dict], opens: list, session: int) -> dict | None:
    """The call that covers session number `session` (an index into opens), or None. A call covers
    `days` sessions from its first open; a newer call (later saved_at) replaces an older one, so
    only the newest call that has started counts, and it covers only its own days. A hold call
    covers its sessions with "no change"."""
    started = [(i, c) for i, c in ai_call_starts(calls, opens) if i <= session]
    if not started:
        return None
    i, c = max(started, key=lambda x: x[1]["saved_at"])
    days = int(c.get("days") or 0)
    if c["action"] == "hold":
        return c if session < i + max(days, 1) else None
    return c if session < i + days else None


dip_buy.guard_deps = [dip_buy_rules, _sleeve_machine]
breakout.guard_deps = [breakout_rules, _sleeve_machine]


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
