"""The quarterly re-pick: choose the sleeves at a date D using only data up to D's close.

  .venv/bin/python -m src.repick --as-of 2026-09-30
prints the roster and saves it to results/repick/<D>.json. The quarterly review runs this same
routine. It is the one exception to the house-rule windows: its windows move with D.

Windows (calendar months, ending at D's close)
  recent year   the 12 months ending at D:          (D - 12 months, D]
  pick window   the 24 months before that:           (D - 36 months, D - 12 months]

Steps
  1 Label every sleeve ticker on the pick window (src/labels.py) with minimums of 4 events for
    KEEPS GOING and 8 for SNAPS BACK; everything else in the labels is unchanged.
  2 Candidates: each sleeve ticker with each family whose label it has (KEEPS GOING -> breakout,
    SNAPS BACK -> dip-buy), with the family's standard settings (src/signals.py).
  3 On the pick window (each on its own money, src/gates.py run_one): profitable after costs,
    at least 10 trades for a dip-buy and 4 for a breakout, and every one-setting-at-a-time
    neighbor (src/gates.py FAMILIES) profitable.
  4 On the recent year: profitable after costs.
  5 Rank what's left by return per drawdown on the recent year (return per year / |max
    drawdown|; a run with no drawdown ranks by its return per year, ahead of the rest) and take
    up to 3, one per ticker, skipping any whose daily returns have a correlation above 0.6 with
    one already picked, measured over both windows together (the pick-window run's daily returns
    followed by the recent-year run's).
  Fewer than 3 is fine. An empty slot follows the funding way in config/system.yaml (on_top: no
  sleeve, so nothing is borrowed for it; inside: its share stays in the core).

Data: for D on or before the data end date in CLAUDE.md, the saved bars are cut at D's close.
For a later D, the sleeve tickers and the cash ticker are first downloaded through D into
data/live_prices.parquet. The prices are adjusted for splits and dividends as of the download,
so a back-adjustment for a dividend after D scales earlier prices slightly; returns between
dividends are unchanged.
"""
from __future__ import annotations

import argparse
import json
from dataclasses import replace
from datetime import date, timedelta

import numpy as np
import pandas as pd

from . import account as A
from . import gates as G
from . import labels as L
from . import settings as S
from .data import load_bars

ROOT = S.ROOT
OUT = ROOT / "results" / "repick"
LIVE = ROOT / "data" / "live_prices.parquet"

RECENT_MONTHS = 12
PICK_MONTHS = 24
LABELS = replace(L.DEFAULT, keeps_min_events=4, snap_min_events=8)
MIN_TRADES = {"dip_buy": 10, "breakout": 4}
FAMILY_FOR = {"keeps_going": "breakout", "snaps_back": "dip_buy"}
MAX_SLEEVES = 3
MAX_CORR = 0.6
YAML_FAMILY = {"dip_buy": "DIP-BUY", "breakout": "BREAKOUT"}


def windows(as_of) -> dict:
    d = pd.Timestamp(as_of)
    rec_end = d
    rec_start_excl = d - pd.DateOffset(months=RECENT_MONTHS)
    pick_start_excl = rec_start_excl - pd.DateOffset(months=PICK_MONTHS)
    return {"pick_start": (pick_start_excl + pd.Timedelta(days=1)).date(), "pick_end": rec_start_excl.date(),
            "recent_start": (rec_start_excl + pd.Timedelta(days=1)).date(), "recent_end": rec_end.date()}


def sleeve_line(ticker: str, family: str) -> dict:
    """The roster entry, in config/system.yaml's sleeve format (the family's standard settings)."""
    if family == "dip_buy":
        return {"name": f"{ticker} dip-buy", "ticker": ticker, "family": "DIP-BUY", "enabled": True,
                "rsi_below": 10, "exit_above_avg_days": 5, "max_days": 10, "stop": 0.08}
    return {"name": f"{ticker} breakout", "ticker": ticker, "family": "BREAKOUT", "enabled": True,
            "high_days": 50, "low_days": 20, "stop": 0.10}


# ---------------- data ----------------
def download_live(tickers, last_day: date, first_day: date) -> dict[str, pd.DataFrame]:
    import yfinance as yf
    raw = yf.download(list(tickers), start=str(first_day), end=str(last_day + timedelta(days=1)),
                      auto_adjust=True, progress=False, threads=True, group_by="column")
    rows = []
    for t in tickers:
        df = pd.DataFrame({c.lower(): raw[c][t] for c in ("Open", "High", "Low", "Close")}).dropna()
        df.index = pd.to_datetime(df.index).tz_localize(None)
        df = df[df.index <= pd.Timestamp(last_day)]
        if df.empty:
            raise RuntimeError(f"no live data for {t}")
        rows.append(df.assign(ticker=t).rename_axis("date").reset_index())
    pd.concat(rows).to_parquet(LIVE, index=False)
    long = pd.read_parquet(LIVE)
    return {t: g.drop(columns="ticker").set_index("date") for t, g in long.groupby("ticker")}


def bars_as_of(as_of, cfg: S.Settings | None = None) -> dict[str, pd.DataFrame]:
    cfg = cfg or S.load()
    d = pd.Timestamp(as_of).date()
    tick = list(dict.fromkeys([*cfg.sleeve_tickers, cfg.cash_ticker]))
    if d > cfg.data_end:
        bars = download_live(tick, d, cfg.data_start)
    else:
        bars = load_bars(tick, cfg.data_start, cfg.data_end)
    return cut(bars, d)


def cut(bars, as_of) -> dict[str, pd.DataFrame]:
    d = pd.Timestamp(as_of)
    return {t: df.loc[:d] for t, df in bars.items()}


# ---------------- the routine ----------------
def _rpd(rep) -> float:
    dd = rep["max_drawdown"]
    return rep["return_per_year"] / abs(dd) if dd < 0 else float("inf")


def pick(as_of, bars: dict[str, pd.DataFrame], cfg: S.Settings | None = None, system: dict | None = None) -> dict:
    """The roster at D, from `bars` cut at D's close (anything later is dropped here too)."""
    cfg = cfg or S.load()
    system = system or A.load_system()
    D = pd.Timestamp(as_of)
    bars = cut(bars, D)
    W = windows(D)
    tick = [t for t in cfg.sleeve_tickers if t in bars]
    labels, cands = {}, []
    for t in tick:
        c = bars[t]["close"]
        kg = L.keeps_going(c, W["pick_start"], W["pick_end"], LABELS)
        sb = L.snaps_back(c, W["pick_start"], W["pick_end"], LABELS)
        labels[t] = {"keeps_going": kg["label"], "keeps_events": kg["events"], "keeps_edge": kg["edge"],
                     "snaps_back": sb["label"], "snaps_events": sb["events"], "snaps_edge": sb["edge"]}
        for lab, fam in FAMILY_FOR.items():
            if labels[t][lab]:
                cands.append({"ticker": t, "family": fam, "label": lab})
    rets = {}
    for cd in cands:
        t, fam = cd["ticker"], cd["family"]
        one = {t: bars[t]}
        pk = G.run_one(one, t, fam, None, W["pick_start"], W["pick_end"])
        p = pk["report"]
        cd["pick"] = {k: p[k] for k in ("total_return", "return_per_year", "max_drawdown", "trades", "profit_factor")}
        checks = [("profitable", p["total_return"] > 0), ("trades", p["trades"] >= MIN_TRADES[fam])]
        cd["failed_at"] = next((g for g, ok in checks if not ok), None)
        if cd["failed_at"] is None:
            nb = {}
            for q in G.FAMILIES[fam].neighbors:
                k = ", ".join(f"{a}={b}" for a, b in q.items())
                nb[k] = G.run_one(one, t, fam, q, W["pick_start"], W["pick_end"])["report"]["total_return"]
            cd["neighbors"] = nb
            if not all(v > 0 for v in nb.values()):
                cd["failed_at"] = "neighbors"
        if cd["failed_at"] is None:
            rc = G.run_one(one, t, fam, None, W["recent_start"], W["recent_end"])
            r = rc["report"]
            cd["recent"] = {k: r[k] for k in ("total_return", "return_per_year", "max_drawdown", "trades", "profit_factor")}
            cd["recent"]["return_per_drawdown"] = _rpd(r)
            if not r["total_return"] > 0:
                cd["failed_at"] = "recent year"
            else:
                rets[(t, fam)] = pd.concat([pk["equity"].pct_change().dropna(), rc["equity"].pct_change().dropna()])
    left = [cd for cd in cands if cd["failed_at"] is None]
    left.sort(key=lambda x: (-x["recent"]["return_per_drawdown"]
                             if np.isfinite(x["recent"]["return_per_drawdown"]) else -1e9 - x["recent"]["return_per_year"],
                             x["ticker"], x["family"]))
    nm = lambda x: f"{x['ticker']} {x['family'].replace('_', '-')}"
    picked, steps = [], []
    for cd in left:
        if len(picked) >= MAX_SLEEVES:
            steps.append({"candidate": nm(cd), "result": "roster full"}); continue
        if any(p["ticker"] == cd["ticker"] for p in picked):
            steps.append({"candidate": nm(cd), "result": "ticker already has a sleeve"}); continue
        corr = {nm(p): float(rets[(cd["ticker"], cd["family"])].corr(rets[(p["ticker"], p["family"])]))
                for p in picked}
        hi = {k: v for k, v in corr.items() if v > MAX_CORR}
        if hi:
            k = max(hi, key=hi.get)
            steps.append({"candidate": nm(cd), "result": f"correlation {hi[k]:.2f} with {k}"}); continue
        picked.append(cd)
        steps.append({"candidate": nm(cd), "result": "picked", "correlations": corr})
    roster = [sleeve_line(p["ticker"], p["family"]) for p in picked]
    return {"as_of": str(D.date()), "last_bar": str(max(df.index.max() for df in bars.values()).date()),
            "windows": {k: str(v) for k, v in W.items()}, "funding": system.get("funding", "on_top"),
            "empty_slots": MAX_SLEEVES - len(roster),
            "empty_slot_rule": ("on_top: no sleeve in the slot, so nothing is borrowed for it" if system.get("funding", "on_top") == "on_top"
                                else "inside: the slot's share stays in the core"),
            "settings": {"keeps_min_events": LABELS.keeps_min_events, "snap_min_events": LABELS.snap_min_events,
                         "min_trades": MIN_TRADES, "max_sleeves": MAX_SLEEVES, "max_corr": MAX_CORR, "cost_rate": cfg.cost_rate},
            "labels": labels, "candidates": cands, "ranking": steps, "roster": roster}


def save(res: dict) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{res['as_of']}.json").write_text(json.dumps(res, indent=2, default=float))


def show(res: dict) -> str:
    L_ = [f"Roster as of {res['as_of']} (data through {res['last_bar']}; pick window {res['windows']['pick_start']}..{res['windows']['pick_end']}, "
          f"recent year {res['windows']['recent_start']}..{res['windows']['recent_end']}):"]
    by = {f"{c['ticker']} {c['family']}": c for c in res["candidates"]}
    for s in res["roster"]:
        c = by[f"{s['ticker']} {'dip_buy' if s['family'] == 'DIP-BUY' else 'breakout'}"]
        L_.append(f"  {s['name']:<16} recent year {c['recent']['return_per_year']*100:6.1f}%/yr, max DD {c['recent']['max_drawdown']*100:6.1f}%, "
                  f"return/DD {c['recent']['return_per_drawdown']:.2f}")
    if res["empty_slots"]:
        L_.append(f"  {res['empty_slots']} empty slot(s): {res['empty_slot_rule']}")
    return "\n".join(L_)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--as-of", required=True, help="YYYY-MM-DD")
    a = ap.parse_args(argv)
    cfg = S.load()
    D = pd.Timestamp(a.as_of)
    bars = bars_as_of(D, cfg)
    res = pick(D, bars, cfg)
    save(res)
    print(show(res))
    return res


if __name__ == "__main__":
    main()
