"""Prompt 4c: a screener sleeve. One rule checks the whole stock list every night and buys the
ones that pass, inside one sleeve slot split into 10 equal parts.

The rule (every number a setting, see ScreenerSettings):
  List   today's S&P 500 members with complete, clean bars (src/stocks.py, data/stocks.parquet).
  Entry  a close at least 8% under its 20-day simple moving average, while the close is above its
         200-day line and above the close 60 trading days earlier. Buy at the next open.
  Size   one slot, 10 equal parts: each buy is 1/10 of the slot's value at the prior close (or the
         cash left, if less). At most 10 stocks at a time; already-held stocks aren't bought again.
         When more pass than there's room for, it takes the ones furthest under their 20-day average.
  Exit   two stops held at the broker, from the entry day:
           trailing stop 10% below the highest price since entry (the entry open, then each day's
           high, which moves the stop from the next day on, since a daily bar can't say whether the
           high came before the low);
           break-even stop at the purchase price, switched on after the first close above it.
         The stop in force is the higher of the two. A stop fills at the stop price, or at the open
         if the stock opens below it.
Costs 0.05% per buy and per sell. Positions open at a window's last close are sold there.
"""
from __future__ import annotations

import csv
import json
from dataclasses import asdict, dataclass, replace
from datetime import datetime

import numpy as np
import pandas as pd

from . import backtest as B
from . import gates as G
from . import labels as L
from . import settings as S
from .stocks import load_stocks

ROOT = S.ROOT
RES = ROOT / "results"
NAME = "screener_dip"


@dataclass(frozen=True)
class ScreenerSettings:
    dip_pct: float = 0.08
    avg_bars: int = 20
    line_bars: int = 200
    up_bars: int = 60
    trail_pct: float = 0.10
    parts: int = 10


STEPS = {"dip_pct": (0.07, 0.09), "avg_bars": (15, 25), "line_bars": (150, 250), "up_bars": (40, 80), "trail_pct": (0.08, 0.12)}


def screen(bars: dict[str, pd.DataFrame], **p) -> pd.DataFrame:
    """How far each stock closed under its average (as a fraction) on days it passes, else NaN."""
    s = ScreenerSettings(**p)
    c = pd.DataFrame({t: df["close"] for t, df in bars.items()})
    avg = c.rolling(s.avg_bars, min_periods=s.avg_bars).mean()
    under = 1 - c / avg
    ok = (c <= avg * (1 - s.dip_pct)) & (c > c.rolling(s.line_bars, min_periods=s.line_bars).mean()) & (c > c.shift(s.up_bars))
    return under.where(ok)


def simulate(bars, params=None, start=None, end=None, cost=None, money=None):
    cfg = S.load()
    s = ScreenerSettings(**(params or {}))
    c = cfg.cost_rate if cost is None else cost
    money = cfg.starting_money if money is None else money
    tick = list(bars)
    sig = screen(bars, **asdict(s))
    idx = sig.index
    lo = max(int(idx.searchsorted(pd.Timestamp(start))) - 1, 0)
    hi = int(idx.searchsorted(pd.Timestamp(end), side="right")) - 1
    O, H, Lo, C = (np.column_stack([bars[t][k].to_numpy(float) for t in tick]) for k in ("open", "high", "low", "close"))
    SG = sig.to_numpy()
    cash, pos, pend, trades = money, {}, [], []
    eq, held = [], []
    for d in range(lo, hi + 1):
        if d > lo:
            part = eq[-1] / s.parts
            for j in pend:                                     # buys at the open
                if len(pos) >= s.parts or cash <= 1e-9:
                    break
                spend = min(part, cash)
                pos[j] = {"sh": spend / (1 + c) / O[d, j], "entry": O[d, j], "peak": O[d, j], "armed": False,
                          "spent": spend, "d0": d}
                cash -= spend
            for j in list(pos):                                # broker stops
                p = pos[j]
                stop = p["peak"] * (1 - s.trail_pct)
                if p["armed"]:
                    stop = max(stop, p["entry"])
                if Lo[d, j] <= stop:
                    fill = min(O[d, j], stop)
                    got = p["sh"] * fill * (1 - c)
                    cash += got
                    trades.append(_trade(tick[j], idx, p, d, fill, got, "break-even stop" if p["armed"] and stop == p["entry"] else "trailing stop"))
                    del pos[j]
            for j, p in pos.items():                           # at the close
                p["peak"] = max(p["peak"], H[d, j])
                if C[d, j] > p["entry"]:
                    p["armed"] = True
        e = cash + sum(p["sh"] * C[d, j] for j, p in pos.items())
        if d == hi:                                            # window end
            for j, p in list(pos.items()):
                got = p["sh"] * C[d, j] * (1 - c)
                cash += got
                trades.append(_trade(tick[j], idx, p, d, C[d, j], got, "window end"))
            pos = {}
            e = cash
        eq.append(e)
        held.append(sorted(tick[j] for j in pos) if d < hi else [])
        row = SG[d]
        room = s.parts - len(pos)
        cand = [j for j in np.flatnonzero(~np.isnan(row)) if j not in pos]
        pend = sorted(cand, key=lambda j: -row[j])[:max(room, 0)]
    equity = pd.Series(eq, index=idx[lo:hi + 1], name="equity")
    t = pd.DataFrame(trades)
    if len(t):
        t["ret"] = t["pnl"] / t["spent"]
    rep = B.report(equity, t)
    rep["avg_hold_days"] = float(t["days"].mean()) if len(t) else float("nan")
    rep["stops"] = {k: int(v) for k, v in t["how"].value_counts().items()} if len(t) else {}
    rep["avg_held"] = float(np.mean([len(h) for h in held]))
    return {"report": rep, "equity": equity, "trades": t, "held": pd.Series(held, index=equity.index)}


def _trade(ticker, idx, p, d, fill, got, how):
    return {"ticker": ticker, "entry_date": idx[p["d0"]], "entry_price": p["entry"], "exit_date": idx[d], "exit_price": fill,
            "how": how, "spent": p["spent"], "pnl": got - p["spent"], "days": d - p["d0"] + (1 if how != "window end" else 0)}


def fits(bars, gs: G.GateSettings) -> dict:
    """The rule buys dips, so it needs the SNAPS BACK label. For a list, the label's event study is
    pooled over every stock on training: label holds if the pooled events reach the label's
    minimum and the event-weighted edge is above zero."""
    ev, w = 0, 0.0
    per = {}
    for t, df in bars.items():
        r = L.snaps_back(df["close"], gs.train_start, gs.train_end, gs.label_settings)
        per[t] = r["label"]
        if r["events"] and not np.isnan(r["edge"]):
            ev += r["events"]; w += r["edge"] * r["events"]
    edge = w / ev if ev else float("nan")
    return {"label": bool(ev >= gs.label_settings.snap_min_events and edge > 0), "events": ev, "edge": edge,
            "stocks_labeled": int(sum(per.values())), "stocks": len(per)}


def main():
    cfg = S.load()
    gs = G.GateSettings.from_settings(cfg)
    allb = load_stocks()
    train_b = {t: df[df.index <= pd.Timestamp(gs.train_end)] for t, df in allb.items()}
    info = json.loads((RES / "stock_list.json").read_text())
    g = B.guard(screen, train_b, {}, name=NAME, force=True)
    fit = fits(train_b, gs)
    base = simulate(train_b, None, gs.train_start, gs.train_end)

    def nbrs():
        out = {}
        for k, (a, b) in STEPS.items():
            for v in (a, b):
                out[f"{k}={v}"] = simulate(train_b, {k: v}, gs.train_start, gs.train_end)["report"]["total_return"]
        return out
    cand = G.judge_training(base["report"], fit["label"], gs.min_trades_screener, nbrs, gs)
    cand.update(name=NAME, family=NAME, fits_detail=fit)
    test = None
    if cand["failed_at"] is None:
        rule = f"{NAME} code={B._code_hash(screen)}+{B._code_hash(simulate)} list={info['pulled_on']} test={gs.test_start}..{gs.test_end}"
        def run_test():
            nonlocal test
            test = simulate(allb, None, gs.test_start, gs.test_end)
            return test["report"]
        G.judge_locked(rule, run_test, cand, gs)
    funnel = [{"gate": "candidates", "left": 1}] + [
        {"gate": k, "left": int(all(cand["gates"].get(x) for x in G.GATES[:i + 1]))} for i, k in enumerate(G.GATES)]
    out = {"rule": asdict(ScreenerSettings()), "steps": STEPS, "list": {k: info[k] for k in ("source", "list_name", "pulled_on", "listed", "kept")},
           "left_out": info["left_out"], "guard": f"got through ({g['days_checked']} days matched)",
           "candidate": cand, "funnel": funnel, "passed": cand["failed_at"] is None}
    (RES / "screener.json").write_text(json.dumps(out, indent=2, default=str))
    base["trades"].to_csv(RES / "screener_trades_train.csv", index=False)
    if test is not None:
        test["trades"].to_csv(RES / "screener_trades_test.csv", index=False)
    _log(cand)
    return out, base, test


def _log(cand):
    t = cand["train"]
    with (RES / "ideas_log.csv").open("a", newline="") as fh:
        csv.writer(fh).writerow([datetime.now().isoformat(timespec="seconds"), "P4c", "screener: S&P 500 dip under 20-day average",
                                 "train+locked test" if "test" in cand else "train",
                                 "pass" if cand["failed_at"] is None else f"fail ({cand['failed_at']})",
                                 f"train {t['total_return']:.4f} total, {t['trades']} trades, pf {t['profit_factor']:.2f}"])


if __name__ == "__main__":
    o, b, t = main()
    c = o["candidate"]
    print(json.dumps({k: c[k] for k in ("gates", "failed_at", "trades_needed")}, default=str))
    print(json.dumps(c["train"], default=str)); print(c.get("neighbors")); print(c.get("test")); print(c["fits_detail"])
