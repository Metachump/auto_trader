"""The sleeve gates. One place, so Prompt 4 (this), 4b, 4c, /backtest and the quarterly
re-pick all judge candidates the same way. Windows and minimums are settings.

Gates, in order (a candidate stops at the first one it fails):
  1 fits         its ticker has the family's label (on the training window, src/labels.py)
  2 profitable   makes money after costs on training
  3 trades       enough trades on training (dip-buy 15, breakout 6; any other family: 15 if its
                 average hold on training is 10 days or less, 6 otherwise)
  4 pf           profit factor of at least 1.3 on training
  5 neighbors    every one-setting-at-a-time neighbor is profitable on training
  6 locked test  run once, only for candidates that passed 1-5: profitable after costs and a
                 max drawdown no deeper than 2x its training max drawdown
Each candidate is tested on its own money: fully in the trade when it has one, flat and
earning nothing when it doesn't, one trade at a time.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import date, datetime

import numpy as np
import pandas as pd

from . import backtest as B
from . import labels as L
from . import settings as S
from . import signals

GATES = ["fits", "profitable", "trades", "pf", "neighbors", "locked test"]


@dataclass(frozen=True)
class Family:
    name: str
    fn: object
    label: str                       # labels.py label it needs
    neighbors: tuple                 # one-setting-at-a-time changes
    min_trades: int | None = None    # None: set by the average hold (see GateSettings)
    rules: str = ""


FAMILIES = {
    "dip_buy": Family("dip_buy", signals.dip_buy, "snaps_back",
                      ({"rsi_below": 5}, {"rsi_below": 15}, {"exit_sma": 3}, {"exit_sma": 10}), 15),
    "breakout": Family("breakout", signals.breakout, "keeps_going",
                       ({"high_bars": 20}, {"high_bars": 100}, {"low_bars": 10}, {"low_bars": 50}), 6),
}


@dataclass(frozen=True)
class GateSettings:
    train_start: date
    train_end: date
    test_start: date
    test_end: date
    min_trades: dict = field(default_factory=lambda: {"dip_buy": 15, "breakout": 6})
    short_hold_days: float = 10.0    # average hold of this many days or less counts as short
    min_trades_short: int = 15
    min_trades_long: int = 6
    min_trades_screener: int = 30    # a screener sleeve (many stocks, one slot)
    min_profit_factor: float = 1.3
    test_max_dd_multiple: float = 2.0
    label_settings: L.LabelSettings = L.DEFAULT

    @classmethod
    def from_settings(cls, cfg: S.Settings | None = None, **kw):
        cfg = cfg or S.load()
        return cls(cfg.train_start, cfg.train_end, cfg.test_start, cfg.test_end, **kw)


def register(f: Family) -> Family:
    FAMILIES[f.name] = f
    return f


def trades_needed(family: str, rep: dict, gs: GateSettings) -> int:
    if family in gs.min_trades:
        return gs.min_trades[family]
    h = rep.get("avg_hold_days", float("nan"))
    return gs.min_trades_short if not (h > gs.short_hold_days) else gs.min_trades_long


def label_ticker(close: pd.Series, gs: GateSettings) -> dict:
    s = gs.label_settings
    kg = L.keeps_going(close, gs.train_start, gs.train_end, s)
    sb = L.snaps_back(close, gs.train_start, gs.train_end, s)
    return {"keeps_going": kg["label"], "snaps_back": sb["label"],
            "keeps_edge": kg["edge"], "keeps_events": kg["events"], "snaps_edge": sb["edge"], "snaps_events": sb["events"]}


def run_one(bars, ticker, family: str, params: dict | None, start, end, cost=None) -> dict:
    f = FAMILIES[family]
    res = B.run({ticker: bars[ticker]}, f.fn, kind="sleeve", ticker=ticker, params={"ticker": ticker, **(params or {})},
                start=start, end=end, cost_rate=cost, name=family, cash_ticker="")
    rep = {k: v for k, v in res.report.items() if k != "guard"}
    rep["exposure"] = res.exposure
    rep["stops"] = int((res.trades["how"] == "stop").sum()) if len(res.trades) else 0
    if len(res.trades):   # trading days held: entry open to exit open (a stop day counts as held)
        idx = bars[ticker].index
        a = idx.searchsorted(res.trades["entry_date"]); b = idx.searchsorted(res.trades["exit_date"])
        rep["avg_hold_days"] = float(np.mean(b - a + (res.trades["how"] != "exit").to_numpy()))
    else:
        rep["avg_hold_days"] = float("nan")
    return {"report": rep, "equity": res.equity, "trades": res.trades}


def train_gates(bars_train, ticker: str, family: str, labels: dict, gs: GateSettings) -> dict:
    """Gates 1-5 on the training window. Every candidate gets its training numbers."""
    f = FAMILIES[family]
    r = run_one(bars_train, ticker, family, None, gs.train_start, gs.train_end)
    rep = r["report"]
    out = {"ticker": ticker, "family": family, "label_needed": f.label, "train": rep, "gates": {}, "failed_at": None,
           "trades_needed": trades_needed(family, rep, gs)}
    checks = [
        ("fits", bool(labels.get(f.label))),
        ("profitable", rep["total_return"] > 0),
        ("trades", rep["trades"] >= trades_needed(family, rep, gs)),
        ("pf", rep["profit_factor"] >= gs.min_profit_factor),
    ]
    for g, ok in checks:
        out["gates"][g] = bool(ok)
        if not ok:
            out["failed_at"] = g
            return out
    nb = {}
    for p in f.neighbors:
        k = ", ".join(f"{a}={b}" for a, b in p.items())
        nb[k] = run_one(bars_train, ticker, family, p, gs.train_start, gs.train_end)["report"]["total_return"]
    out["neighbors"] = nb
    out["gates"]["neighbors"] = all(v > 0 for v in nb.values())
    if not out["gates"]["neighbors"]:
        out["failed_at"] = "neighbors"
    out["_train_equity"] = r["equity"]
    return out


def locked_gate(bars_full, cand: dict, gs: GateSettings, log_file=None) -> dict:
    """Gate 6. Runs once per candidate (same ticker, family and code); a repeat is refused."""
    log_file = log_file or (S.ROOT / "results" / "locked_test_log.json")
    f = FAMILIES[cand["family"]]
    rule = f"{cand['family']} ticker={cand['ticker']} code={B._code_hash(f.fn)} test={gs.test_start}..{gs.test_end}"
    log = json.loads(log_file.read_text()) if log_file.exists() else []
    if any(e["rule"] == rule for e in log):
        raise RuntimeError(f"locked test already run for: {rule}")
    r = run_one(bars_full, cand["ticker"], cand["family"], None, gs.test_start, gs.test_end)
    rep = r["report"]
    limit = gs.test_max_dd_multiple * cand["train"]["max_drawdown"]
    ok = rep["total_return"] > 0 and rep["max_drawdown"] >= limit
    log.append({"rule": rule, "ran_at": datetime.now().isoformat(timespec="seconds"),
                "total_return": rep["total_return"], "max_drawdown": rep["max_drawdown"], "pass": bool(ok)})
    log_file.write_text(json.dumps(log, indent=2))
    cand["test"] = rep
    cand["test_dd_limit"] = limit
    cand["gates"]["locked test"] = bool(ok)
    if not ok:
        cand["failed_at"] = "locked test"
    cand["_test_equity"] = r["equity"]
    return cand


def funnel(cands: list[dict]) -> list[dict]:
    """How many are left after each gate."""
    out, left = [{"gate": "candidates", "left": len(cands)}], cands
    for g in GATES:
        left = [c for c in left if c["gates"].get(g)]
        out.append({"gate": g, "left": len(left)})
    return out


# ---------------- the same gates for sleeves that aren't one ticker (Prompt 4c screener) ----------------
def judge_training(rep: dict, fits: bool, min_trades: int, neighbor_returns, gs: GateSettings) -> dict:
    """Gates 1-5 for any sleeve, given its training report. `neighbor_returns()` is only called
    when gates 1-4 pass and returns {neighbor: training total return}."""
    out = {"train": rep, "gates": {}, "failed_at": None, "trades_needed": min_trades}
    checks = [("fits", bool(fits)), ("profitable", rep["total_return"] > 0),
              ("trades", rep["trades"] >= min_trades), ("pf", rep["profit_factor"] >= gs.min_profit_factor)]
    for g, ok in checks:
        out["gates"][g] = bool(ok)
        if not ok:
            out["failed_at"] = g
            return out
    nb = neighbor_returns()
    out["neighbors"] = nb
    out["gates"]["neighbors"] = all(v > 0 for v in nb.values())
    if not out["gates"]["neighbors"]:
        out["failed_at"] = "neighbors"
    return out


def judge_locked(rule: str, run_test, cand: dict, gs: GateSettings, log_file=None) -> dict:
    """Gate 6 for any sleeve. `run_test()` returns the test report; it is only called once per rule id."""
    log_file = log_file or (S.ROOT / "results" / "locked_test_log.json")
    log = json.loads(log_file.read_text()) if log_file.exists() else []
    if any(e["rule"] == rule for e in log):
        raise RuntimeError(f"locked test already run for: {rule}")
    rep = run_test()
    limit = gs.test_max_dd_multiple * cand["train"]["max_drawdown"]
    ok = rep["total_return"] > 0 and rep["max_drawdown"] >= limit
    log.append({"rule": rule, "ran_at": datetime.now().isoformat(timespec="seconds"),
                "total_return": rep["total_return"], "max_drawdown": rep["max_drawdown"], "pass": bool(ok)})
    log_file.write_text(json.dumps(log, indent=2))
    cand.update(test=rep, test_dd_limit=limit)
    cand["gates"]["locked test"] = bool(ok)
    if not ok:
        cand["failed_at"] = "locked test"
    return cand
