"""The screener's stock list and bars.

Run:  .venv/bin/python -m src.stocks
List: today's S&P 500 members from Wikipedia ("List of S&P 500 companies"), saved with its source
and date to data/stock_list.csv and results/stock_list.json. Bars: yfinance, adjusted, the dates
in my settings, each download retried up to 3 times if it errors or comes back empty. A stock with
any bad or missing bar is left out whole, never patched. Saved to data/stocks.parquet (long form:
date, ticker, open, high, low, close).
"""
from __future__ import annotations

import io
import json
import time
from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import settings as S
from .data import DATA, load_bars

SOURCE = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
TRIES = 3
CHUNK = 50
HL_TOL = 0.001          # adjusted bars: high/low may miss open/close by rounding; more than 0.1% is bad


def get_list() -> pd.DataFrame:
    import requests
    r = requests.get(SOURCE, headers={"User-Agent": "Mozilla/5.0 auto_trader research"}, timeout=30)
    r.raise_for_status()
    t = pd.read_html(io.StringIO(r.text))[0]
    t["yahoo"] = t["Symbol"].str.replace(".", "-", regex=False)
    return t[["Symbol", "yahoo", "Security", "GICS Sector", "Date added"]]


def _download(tickers, first, last):
    import yfinance as yf
    raw = yf.download(tickers, start=str(first), end=str(last + timedelta(days=1)), auto_adjust=True,
                      progress=False, threads=True, group_by="column")
    out = {}
    for t in tickers:
        try:
            df = pd.DataFrame({c.lower(): raw[c][t] for c in ("Open", "High", "Low", "Close")})
        except KeyError:
            continue
        df.index = pd.to_datetime(df.index).tz_localize(None)
        df = df[df.index <= pd.Timestamp(last)].dropna(how="all")
        if len(df):
            out[t] = df
    return out


def download_all(tickers, first, last):
    got, tries = {}, {t: 0 for t in tickers}
    todo = list(tickers)
    while todo:
        batch = [t for t in todo if tries[t] < TRIES]
        if not batch:
            break
        for i in range(0, len(batch), CHUNK):
            part = batch[i:i + CHUNK]
            for t in part:
                tries[t] += 1
            try:
                got.update(_download(part, first, last))
            except Exception as e:  # noqa: BLE001  whole batch errored: all of it is retried
                print("download error:", e)
            time.sleep(1)
        todo = [t for t in batch if t not in got]
    return got, tries


def check(df: pd.DataFrame, calendar: pd.DatetimeIndex) -> str | None:
    """None if every bar is there and sane, else the reason it's left out."""
    if df.index.duplicated().any():
        return "duplicate dates"
    missing = calendar.difference(df.index)
    if len(missing):
        return f"missing {len(missing)} bars (first {missing[0].date()})"
    df = df.loc[calendar]
    v = df[["open", "high", "low", "close"]]
    if v.isna().any().any():
        return "empty values"
    if (v <= 0).any().any():
        return "zero or negative price"
    hi_ok = df["high"] >= df[["open", "close"]].max(axis=1) * (1 - HL_TOL)
    lo_ok = df["low"] <= df[["open", "close"]].min(axis=1) * (1 + HL_TOL)
    if not (hi_ok & lo_ok).all():
        return "high/low outside open/close"
    return None


def main():
    cfg = S.load()
    first, last = cfg.data_start, cfg.test_end
    lst = get_list()
    pulled = date.today()
    lst.to_csv(DATA / "stock_list.csv", index=False)
    cal = load_bars([cfg.market_ticker], first, last)[cfg.market_ticker].index
    got, tries = download_all(lst["yahoo"].tolist(), first, last)
    kept, left_out = [], {}
    for t in lst["yahoo"]:
        if t not in got:
            left_out[t] = f"no data after {tries[t]} tries"
            continue
        why = check(got[t], cal)
        if why:
            left_out[t] = why
        else:
            kept.append(t)
    long = pd.concat({t: got[t].loc[cal] for t in kept}, names=["ticker", "date"]).reset_index()
    long.to_parquet(DATA / "stocks.parquet", index=False)
    info = {"source": SOURCE, "list_name": "S&P 500 members (Wikipedia, today's list)", "pulled_on": str(pulled),
            "listed": int(len(lst)), "kept": len(kept), "left_out": left_out, "bars_from": str(first), "bars_to": str(last),
            "tickers_kept": kept, "retries_used": {t: n for t, n in tries.items() if n > 1}}
    (S.ROOT / "results" / "stock_list.json").write_text(json.dumps(info, indent=2))
    print(f"listed {len(lst)}, kept {len(kept)}, left out {len(left_out)}")
    return info


def load_stocks() -> dict[str, pd.DataFrame]:
    long = pd.read_parquet(DATA / "stocks.parquet")
    return {t: g.drop(columns="ticker").set_index("date") for t, g in long.groupby("ticker")}


if __name__ == "__main__":
    main()
