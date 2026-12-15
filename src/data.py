"""Daily prices from Yahoo Finance (yfinance), adjusted for splits and dividends.

`load_closes(last_day=...)` never returns a bar after `last_day`; the download itself
stops there (yfinance's end date is exclusive, so we pass the day after).
"""
from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from . import settings as _settings

DATA = _settings.ROOT / "data"


def load_closes(tickers, first_day: date, last_day: date, refresh: bool = False) -> pd.DataFrame:
    """Adjusted closes, one column per ticker, each ticker on its own trading days (NaN elsewhere)."""
    DATA.mkdir(exist_ok=True)
    cache = DATA / f"closes_{first_day}_{last_day}.csv"
    tickers = list(tickers)
    if cache.exists() and not refresh:
        df = pd.read_csv(cache, index_col=0, parse_dates=True)
        if set(tickers) <= set(df.columns):
            return _check(df[tickers], last_day)
    import yfinance as yf

    raw = yf.download(tickers, start=str(first_day), end=str(last_day + timedelta(days=1)),
                      auto_adjust=True, progress=False, threads=True)
    df = raw["Close"][tickers].dropna(how="all")
    df.index = pd.to_datetime(df.index).tz_localize(None)
    df = df[df.index <= pd.Timestamp(last_day)]
    df.to_csv(cache)
    return _check(df, last_day)


def _check(df: pd.DataFrame, last_day: date) -> pd.DataFrame:
    assert df.index.max() <= pd.Timestamp(last_day), "a bar after the allowed last day was read"
    missing = [c for c in df.columns if df[c].dropna().empty]
    if missing:
        raise RuntimeError(f"no data for {missing}")
    return df


def load_bars(tickers, first_day: date, last_day: date, refresh: bool = False) -> dict[str, pd.DataFrame]:
    """Adjusted daily open/high/low/close per ticker, each on its own trading days."""
    DATA.mkdir(exist_ok=True)
    tickers = list(tickers)
    out: dict[str, pd.DataFrame] = {}
    need = []
    for t in tickers:
        f = DATA / f"bars_{t}_{first_day}_{last_day}.csv"
        if f.exists() and not refresh:
            out[t] = pd.read_csv(f, index_col=0, parse_dates=True)
        else:
            need.append(t)
    if need:
        import yfinance as yf

        raw = yf.download(need, start=str(first_day), end=str(last_day + timedelta(days=1)),
                          auto_adjust=True, progress=False, threads=True, group_by="column")
        for t in need:
            df = pd.DataFrame({c.lower(): raw[c][t] for c in ("Open", "High", "Low", "Close")}).dropna()
            df.index = pd.to_datetime(df.index).tz_localize(None)
            df = df[df.index <= pd.Timestamp(last_day)]
            df.to_csv(DATA / f"bars_{t}_{first_day}_{last_day}.csv")
            out[t] = df
    for t, df in out.items():
        assert df.index.max() <= pd.Timestamp(last_day), f"{t}: a bar after the allowed last day was read"
    return {t: out[t] for t in tickers}


def load_live_bars(tickers, first_day: date, last_day: date) -> dict[str, pd.DataFrame]:
    """Fresh adjusted daily bars for the bot, straight from Yahoo, never cached, never past last_day."""
    import yfinance as yf

    tickers = list(dict.fromkeys(tickers))
    raw = yf.download(tickers, start=str(first_day), end=str(last_day + timedelta(days=1)),
                      auto_adjust=True, progress=False, threads=True, group_by="column")
    out = {}
    for t in tickers:
        df = pd.DataFrame({c.lower(): raw[c][t] for c in ("Open", "High", "Low", "Close")}).dropna()
        df.index = pd.to_datetime(df.index).tz_localize(None)
        out[t] = df[df.index <= pd.Timestamp(last_day)].astype(float)
    return out
