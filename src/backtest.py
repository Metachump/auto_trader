"""The backtester. Takes bars and a signal, follows the house rules, returns equity,
the list of trades and the report numbers.

HOUSE RULES
1. A signal is decided at a bar's close and traded at the next bar's open. A signal on the
   last bar never trades.
2. Cost: the settings' cost rate (0.05%) of the traded value on every buy and every sell.
3. Starting money from the settings ($100,000). Long only, no leverage: weights are 0..1 and
   sum to at most 1. Idle money sits in the cash ticker when it is in the bars, otherwise it
   earns nothing.
4. Position signals trade only when the target changes. Equity is marked at every close.
5. Event signals: every True is its own trade, bought at the next open and sold at the open
   `hold_bars` bars later, even when trades overlap or touch. Each trade gets 1/hold_bars of
   equity, so overlapping trades never add leverage. A trade without an exit bar is dropped.
6. Before a signal is used the first time, the look-ahead guard runs (see `guard`). A signal
   that passed is not checked again unless its code changes.
"""
from __future__ import annotations

import hashlib
import inspect
import json
from dataclasses import dataclass, field
from datetime import datetime

import numpy as np
import pandas as pd

from . import settings as S

GUARD_FILE = S.ROOT / "results" / "guard_registry.json"
GUARD_DAYS, GUARD_SEED = 30, 7


class LookAheadError(RuntimeError):
    pass


@dataclass
class Result:
    equity: pd.Series
    trades: pd.DataFrame
    report: dict = field(default_factory=dict)


# ---------------- look-ahead guard ----------------
def _code_hash(fn) -> str:
    """Hash of the signal's code plus any helpers it lists in `guard_deps`."""
    src = inspect.getsource(fn) + "".join(inspect.getsource(d) for d in getattr(fn, "guard_deps", []))
    return hashlib.sha256(src.encode()).hexdigest()[:16]


def _registry() -> dict:
    return json.loads(GUARD_FILE.read_text()) if GUARD_FILE.exists() else {}


def _same(a, b) -> bool:
    a, b = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    both_nan = np.isnan(a) & np.isnan(b)
    return bool(np.all(both_nan | np.isclose(a, b, rtol=1e-9, atol=1e-12, equal_nan=True)))


def guard(fn, bars: dict[str, pd.DataFrame], params: dict | None = None, name: str | None = None,
          force: bool = False) -> dict:
    """Pick 30 random days (seed 7). On each, work the signal out from data up to that day
    only and compare with the signal worked out from all the data. Any difference stops
    everything with 'signal uses future data'."""
    params = params or {}
    name = name or fn.__name__
    h = _code_hash(fn)
    reg = _registry()
    if not force and reg.get(name, {}).get("code_hash") == h:
        return {"name": name, "status": "passed earlier", "code_hash": h, "days_checked": 0, "days_differ": 0}
    idx = next(iter(bars.values())).index
    full = fn(bars, **params)
    rng = np.random.default_rng(GUARD_SEED)
    picks = np.sort(rng.choice(len(idx), size=min(GUARD_DAYS, len(idx)), replace=False))
    differ = []
    for p in picks:
        day = idx[p]
        cut = {t: df.loc[:day] for t, df in bars.items()}
        part = fn(cut, **params)
        if not _same(part.loc[day], full.loc[day]):
            differ.append(str(day.date()))
    if differ:
        raise LookAheadError("signal uses future data")
    reg[name] = {"code_hash": h, "passed_at": datetime.now().isoformat(timespec="seconds"),
                 "days_checked": len(picks)}
    GUARD_FILE.parent.mkdir(exist_ok=True)
    GUARD_FILE.write_text(json.dumps(reg, indent=2))
    return {"name": name, "status": "passed", "code_hash": h, "days_checked": int(len(picks)), "days_differ": 0}


# ---------------- backtest ----------------
def _align(bars: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    idx = None
    for df in bars.values():
        idx = df.index if idx is None else idx.intersection(df.index)
    out = {}
    for t, df in bars.items():
        df = df.loc[idx].copy()
        df[["open", "high", "low", "close"]] = df[["open", "high", "low", "close"]].astype(float)
        out[t] = df  # extra columns (e.g. test flags) ride along for signals
    return out


def run(bars: dict[str, pd.DataFrame], signal, *, kind: str = "position", params: dict | None = None,
        ticker: str | None = None, hold_bars: int = 1, cost_rate: float | None = None,
        starting_money: float | None = None, cash_ticker: str | None = None,
        name: str | None = None, skip_guard: bool = False, start=None, end=None) -> Result:
    """start/end: the signal is worked out on all the bars given (so lines have history),
    but money starts on the close before `start` and the first trade is at `start`'s open."""
    cfg = S.load()
    c = cfg.cost_rate if cost_rate is None else cost_rate
    money = cfg.starting_money if starting_money is None else starting_money
    if cash_ticker is None:
        cash_ticker = cfg.cash_ticker
    bars = _align(bars)
    params = params or {}
    guard_info = None if skip_guard else guard(signal, bars, params, name)
    sig = signal(bars, **params)
    if start is not None or end is not None:
        idx = next(iter(bars.values())).index
        lo = 0 if start is None else max(int(idx.searchsorted(pd.Timestamp(start))) - 1, 0)
        hi = len(idx) if end is None else int(idx.searchsorted(pd.Timestamp(end), side="right"))
        keep = idx[lo:hi]
        bars = {t: df.loc[keep] for t, df in bars.items()}
        sig = sig.loc[keep]
    if kind == "sleeve":
        res = _run_sleeve(bars, sig, ticker or next(iter(bars)), c, money)
    elif kind == "events":
        res = _run_events(bars, sig, ticker or next(iter(bars)), hold_bars, c, money)
    else:
        res = _run_positions(bars, sig, c, money, cash_ticker if cash_ticker in bars else None)
    res.report = report(res.equity, res.trades)
    res.report["guard"] = guard_info
    return res


def _run_events(bars, sig, ticker, hold, c, money) -> Result:
    df = bars[ticker]
    o, cl = df["open"].to_numpy(), df["close"].to_numpy()
    flags = sig.reindex(df.index).fillna(False).astype(bool).to_numpy()
    n = len(df)
    cash, open_tr, trades, eq = money, [], [], np.empty(n)
    for d in range(n):
        # exits at this open
        keep = []
        for tr in open_tr:
            if tr["exit_i"] == d:
                proceeds = tr["shares"] * o[d] * (1 - c)
                cash += proceeds
                trades.append({"ticker": ticker, "signal_date": df.index[tr["sig_i"]], "entry_date": df.index[tr["entry_i"]],
                               "entry_price": tr["entry_price"], "exit_date": df.index[d], "exit_price": o[d],
                               "ret": proceeds / tr["spent"] - 1})
            else:
                keep.append(tr)
        open_tr = keep
        # entries at this open from yesterday's flag
        if d >= 1 and flags[d - 1] and d + hold < n:
            equity_open = cash + sum(t["shares"] * o[d] for t in open_tr)
            spent = min(cash, equity_open / hold)
            shares = spent / (1 + c) / o[d]
            cash -= spent
            open_tr.append({"sig_i": d - 1, "entry_i": d, "exit_i": d + hold, "shares": shares,
                            "spent": spent, "entry_price": o[d]})
        eq[d] = cash + sum(t["shares"] * cl[d] for t in open_tr)
    return Result(pd.Series(eq, index=df.index, name="equity"), pd.DataFrame(trades))


def _run_positions(bars, w, c, money, cash_ticker) -> Result:
    tick = list(bars)
    idx = next(iter(bars.values())).index
    w = w.reindex(index=idx, columns=tick).fillna(0.0).clip(lower=0.0)
    tot = w.sum(axis=1)
    if (tot > 1 + 1e-9).any():
        raise ValueError("weights sum above 1: no leverage allowed")
    if cash_ticker:
        w[cash_ticker] += 1 - w.sum(axis=1)
    O = np.column_stack([bars[t]["open"].to_numpy() for t in tick])
    C = np.column_stack([bars[t]["close"].to_numpy() for t in tick])
    W = w.to_numpy()
    n, k = O.shape
    shares, cash, eq = np.zeros(k), money, np.empty(n)
    vals = np.zeros((n, k))
    cur_target = np.zeros(k)
    entry = [None] * k  # (entry_i, entry_price, spent, signal_i)
    trades, costs = [], 0.0

    def close_trade(j, d, price, proceeds):
        e_i, e_p, spent, s_i = entry[j]
        trades.append({"ticker": tick[j], "signal_date": idx[s_i], "entry_date": idx[e_i], "entry_price": e_p,
                       "exit_date": idx[d], "exit_price": price, "ret": proceeds / spent - 1})
        entry[j] = None

    for d in range(n):
        if d >= 1 and not np.allclose(W[d - 1], cur_target):
            tgt = W[d - 1]
            eq_open = cash + shares @ O[d]
            want = eq_open * tgt
            have = shares * O[d]
            for j in range(k):                       # sells first
                if have[j] > want[j] + 1e-9:
                    sell_sh = shares[j] if tgt[j] == 0 else (have[j] - want[j]) / O[d, j]
                    proceeds = sell_sh * O[d, j] * (1 - c)
                    costs += sell_sh * O[d, j] * c
                    if entry[j] is not None and tgt[j] == 0:
                        close_trade(j, d, O[d, j], proceeds + 0.0)
                    shares[j] -= sell_sh
                    cash += proceeds
            for j in range(k):                       # then buys
                if want[j] > have[j] + 1e-9:
                    spend = min(cash, (want[j] - have[j]) * (1 + c))
                    buy_sh = spend / (1 + c) / O[d, j]
                    costs += buy_sh * O[d, j] * c
                    shares[j] += buy_sh
                    cash -= spend
                    if entry[j] is None:
                        entry[j] = (d, O[d, j], spend, d - 1)
            cur_target = tgt.copy()
        eq[d] = cash + shares @ C[d]
        vals[d] = shares * C[d]
    for j in range(k):  # mark open trades at the last close (no exit cost), flagged open
        if entry[j] is not None and shares[j] > 0:
            e_i, e_p, spent, s_i = entry[j]
            trades.append({"ticker": tick[j], "signal_date": idx[s_i], "entry_date": idx[e_i], "entry_price": e_p,
                           "exit_date": pd.NaT, "exit_price": C[-1, j], "ret": shares[j] * C[-1, j] / spent - 1,
                           "open": True})
    res = Result(pd.Series(eq, index=idx, name="equity"), pd.DataFrame(trades))
    res.costs = costs
    res.values = pd.DataFrame(vals, index=idx, columns=tick)   # money in each ticker at each close
    return res


def _run_sleeve(bars, sig, ticker, c, money) -> Result:
    """One ticker on its own money: fully in when the signal has a trade, flat earning nothing
    otherwise, one trade at a time. A trade already open before the window starts is skipped;
    a trade still open at the window's end is closed at the last close (with the sell cost)."""
    df = bars[ticker]
    o, cl = df["open"].to_numpy(float), df["close"].to_numpy(float)
    en, ex, st, fl = (sig[k].to_numpy() for k in ("enter", "exit", "stopped", "fill"))
    n = len(df)
    cash, sh, eq, trades = money, 0.0, np.empty(n), []
    tr = None
    for d in range(n):
        if d >= 1 and ex[d] and sh > 0:
            cash += sh * o[d] * (1 - c); trades.append({**tr, "exit_date": df.index[d], "exit_price": o[d], "how": "exit",
                                                        "pnl": sh * o[d] * (1 - c) - tr["spent"]}); sh = 0.0
        if d >= 1 and en[d] and sh == 0:
            tr = {"ticker": ticker, "entry_date": df.index[d], "entry_price": o[d], "spent": cash}
            sh, cash = cash / (1 + c) / o[d], 0.0
        if st[d] and sh > 0:
            cash += sh * fl[d] * (1 - c); trades.append({**tr, "exit_date": df.index[d], "exit_price": fl[d], "how": "stop",
                                                         "pnl": sh * fl[d] * (1 - c) - tr["spent"]}); sh = 0.0
        eq[d] = cash + sh * cl[d]
    if sh > 0:
        cash += sh * cl[-1] * (1 - c)
        trades.append({**tr, "exit_date": df.index[-1], "exit_price": cl[-1], "how": "window end",
                       "pnl": sh * cl[-1] * (1 - c) - tr["spent"]})
        eq[-1] = cash
    t = pd.DataFrame(trades)
    if len(t):
        t["ret"] = t["pnl"] / t["spent"]
    res = Result(pd.Series(eq, index=df.index, name="equity"), t)
    held = np.zeros(n, bool)
    for r in trades:
        held[(df.index >= r["entry_date"]) & (df.index < r["exit_date"])] = True
    res.exposure = float(held[1:].mean()) if n > 1 else 0.0
    return res


def report(equity: pd.Series, trades: pd.DataFrame) -> dict:
    r = equity.pct_change().dropna()
    years = max((equity.index[-1] - equity.index[0]).days / 365.25, 1e-9)
    bpy = len(equity) / years
    dd = equity / equity.cummax() - 1
    closed = trades[trades.get("open", pd.Series(False, index=trades.index)).fillna(False) == False] if len(trades) else trades  # noqa: E712
    tr = closed["ret"] if len(closed) else pd.Series(dtype=float)
    return {
        "start": str(equity.index[0].date()), "end": str(equity.index[-1].date()),
        "start_equity": float(equity.iloc[0]), "end_equity": float(equity.iloc[-1]),
        "total_return": float(equity.iloc[-1] / equity.iloc[0] - 1),
        "return_per_year": float((equity.iloc[-1] / equity.iloc[0]) ** (1 / years) - 1),
        "volatility": float(r.std() * np.sqrt(bpy)) if len(r) > 1 else float("nan"),
        "sharpe": float(r.mean() / r.std() * np.sqrt(bpy)) if len(r) > 1 and r.std() > 0 else float("nan"),
        "max_drawdown": float(dd.min()),
        "trades": int(len(tr)), "avg_trade": float(tr.mean()) if len(tr) else float("nan"),
        "median_trade": float(tr.median()) if len(tr) else float("nan"),
        "win_rate": float((tr > 0).mean()) if len(tr) else float("nan"),
        "profit_factor": _profit_factor(closed),
    }


def _profit_factor(trades: pd.DataFrame) -> float:
    if not len(trades):
        return float("nan")
    p = trades["pnl"] if "pnl" in trades else trades["ret"]
    gain, loss = float(p[p > 0].sum()), float(-p[p < 0].sum())
    return gain / loss if loss > 0 else (float("inf") if gain > 0 else float("nan"))
