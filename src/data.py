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
