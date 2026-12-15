"""Inputs for the market filter: VIX from FRED (VIXCLS) and S&P 500 closes for breadth.

  .venv/bin/python -m src.market     downloads data/vix.csv (with retries)
FRED refuses direct downloads from the build sandbox (HTTP 502), so data/vix.csv was saved from
the same URL through a web fetch on 2026-12-15 (1990-01-02..2026-12-14, 9,640 rows) and is kept in
the repo. load_vix() reads that file and only downloads if it's missing.
VIX dates FRED leaves blank are carried forward from the last value (past data only).
Breadth uses the stocks in data/stocks.parquet (today's S&P 500 list: survivorship bias).
"""
from __future__ import annotations

import io
import time

import pandas as pd
import requests

from . import settings as S

URL = "https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS"
VIX_FILE = S.ROOT / "data" / "vix.csv"


def download_vix(tries: int = 5) -> pd.Series:
    err = None
    for k in range(tries):
        try:
            r = requests.get(URL, timeout=60, headers={"User-Agent": "auto_trader"})
            r.raise_for_status()
            df = pd.read_csv(io.StringIO(r.text), na_values=".")
            s = df.set_index(pd.to_datetime(df.iloc[:, 0])).iloc[:, 1].astype(float).rename("vix")
            s.index.name = "date"
            s.to_csv(VIX_FILE)
            return s
        except Exception as e:  # noqa: BLE001
            err = e; time.sleep(2 * (k + 1))
    raise RuntimeError(f"VIX download failed: {err}")


def load_vix() -> pd.Series:
    if not VIX_FILE.exists():
        return download_vix()
    return pd.read_csv(VIX_FILE, index_col=0, parse_dates=True)["vix"]


def filter_inputs(idx: pd.DatetimeIndex) -> dict[str, pd.DataFrame]:
    """VIX and stock closes on the account's trading calendar `idx`."""
    from .stocks import load_stocks
    v = load_vix()
    v = v.reindex(v.index.union(idx)).ffill().reindex(idx)
    closes = pd.DataFrame({t: df["close"] for t, df in load_stocks().items()}).reindex(idx)
    return {"VIX": pd.DataFrame({"close": v}), "STOCKS": closes}


if __name__ == "__main__":
    s = download_vix()
    print(len(s), s.index.min().date(), s.index.max().date())
