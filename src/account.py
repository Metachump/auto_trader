"""The account: the core plus its sleeves, backtested from whatever config/system.yaml holds,
over any dates, either funding way. Later prompts test the account through this one function.

  run(system, start, end, funding=None, size_rule=None) -> AccountResult

How the account holds them (daily bars; decided at a close, traded at the next open):
  Core     fully invested in the core's asset (the trend switch: engine above its line, else safe).
           on_top: the core's target is 100% of equity. inside: 100% minus what the sleeves hold.
           Set back to its target at every core switch and when it drifts more than 5 points.
  Sleeves  each has a slot of `slot` x equity. A sleeve trade buys its slot at the next open after
           the sleeve's entry signal, sized on the account's equity at that signal close (half the
           slot when the size rule is on and the signal close is a wild day for its ticker). It sells
           at the next open after the sleeve's exit signal, or at its broker stop during the day.
           on_top: bought with money borrowed from the broker; the loan is paid back when it sells.
           inside: the slot comes out of the core at that open and goes back when the trade ends.
           A sleeve and the core can hold the same ticker.
  Money    borrowed money pays `margin_rate` a year, charged each night on the amount borrowed,
           divided by 360, for each calendar day it's out. Idle money sits in the cash ticker
           (it earns the cash ticker's daily return, with no fill cost on those small amounts).
           Cost: `cost_per_fill` of the traded value on every buy and sell.
  Wild day for a ticker: its 20-day volatility of daily returns is above its own median 20-day
           volatility over the 252 days up to that close (nothing after the close is used).
  At the window's last close, holdings are valued at that close (no exit cost), like the core.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field

import numpy as np
import pandas as pd
import yaml

from . import backtest as B
from . import settings as S
from . import signals
from .data import load_bars

ROOT = S.ROOT
SYSTEM = ROOT / "config" / "system.yaml"
DRIFT = 0.05
MARGIN_LIMIT = 2.0        # a margin account can hold 2x equity overnight

FAMILY = {  # yaml family -> (signal, {yaml key: signal setting})
    "DIP-BUY": (signals.dip_buy, {"rsi_below": "rsi_below", "exit_above_avg_days": "exit_sma", "max_days": "max_closes", "stop": "stop_pct"}),
    "BREAKOUT": (signals.breakout, {"high_days": "high_bars", "low_days": "low_bars", "stop": "stop_pct"}),
}


def load_system(path=None) -> dict:
    return yaml.safe_load((path or SYSTEM).read_text())


NOT_PARAMS = ("name", "ticker", "family", "enabled")


def family_fn(family: str):
    """The signal for a yaml family: DIP-BUY and BREAKOUT, or a Prompt 4b idea from the bench
    (signals.BENCH), written like THREE-DOWN or SIX-MONTH-MOMENTUM, whose settings pass through as-is."""
    if family in FAMILY:
        return FAMILY[family][0]
    return signals.BENCH[family.lower().replace("-", "_")][0]


def sleeve_params(sl: dict) -> dict:
    if sl["family"] in FAMILY:
        fn, m = FAMILY[sl["family"]]
        return {v: sl[k] for k, v in m.items() if k in sl}
    return {k: v for k, v in sl.items() if k not in NOT_PARAMS}


wild_days = signals.wild_days   # lives in src/signals.py


@dataclass
class AccountResult:
    equity: pd.Series
    held: pd.DataFrame            # money in each book at each close, as a fraction of equity
    borrowed: pd.Series           # fraction of equity borrowed at each close
    trades: pd.DataFrame          # sleeve trades
    switches: list
    report: dict = field(default_factory=dict)


def _bars_for(system, last_day):
    cfg = S.load()
    core = system["core"]
    tick = list(dict.fromkeys([core["engine"], core["safe"], system.get("cash", cfg.cash_ticker),
                               *([system["market_filter"]["hold"]] if system.get("market_filter", {}).get("hold") else []),
                               *[s["ticker"] for s in system.get("sleeves", []) if s.get("enabled", True)]]))
    return B._align(load_bars(tick, cfg.data_start, last_day))


def run(system: dict, start, end, funding: str | None = None, size_rule: bool | None = None, bars=None,
        market_filter: dict | None | bool = None, filter_inputs=None, active: dict | None = None,
        core_override=None, fills: list | None = None) -> AccountResult:
    """core_override: a Series of tickers on the trading days (None/NaN = no override). Where it's set
    at a close, the core holds that ticker at the next open instead of what the trend switch says
    (the Fed-call layer, Prompt 7).
active: {sleeve name: bool Series on the trading days} for a roster that changes (the quarterly
    re-pick). A sleeve may only hold at an open where it's active: on the first open it isn't, a
    trade it holds is sold at that open (how="dropped"); while it's active it waits for its next
    entry signal; a sleeve that stays active keeps its trade. None = every sleeve always active.
market_filter: None = use system["market_filter"] if it's there and enabled; False = off;
    a dict = use those settings. While the filter's `gold` flag is on at a close, the core holds
    the filter's `hold` ticker at the next open instead of what the trend switch says."""
    cfg = S.load()
    funding = funding or system.get("funding", "on_top")
    assert funding in ("on_top", "inside")
    size_rule = system.get("size_rule", False) if size_rule is None else size_rule
    slot = float(system.get("slot", 0.20))
    rate = float(system.get("margin_rate", 0.065))
    c = float(system.get("cost_per_fill", cfg.cost_rate))
    cash_t = system.get("cash", cfg.cash_ticker)
    core = system["core"]
    sleeves = [s for s in system.get("sleeves", []) if s.get("enabled", True)]
    bars = bars or _bars_for(system, pd.Timestamp(end).date())
    idx = next(iter(bars.values())).index
    lo = max(int(idx.searchsorted(pd.Timestamp(start))) - 1, 0)
    hi = int(idx.searchsorted(pd.Timestamp(end), side="right")) - 1

    cp = {"engine": core["engine"], "safe": core["safe"], "line_bars": int(core.get("line_days", 200))}
    B.guard(signals.trend_switch, {t: bars[t] for t in (core["engine"], core["safe"])}, cp, name="trend_switch")
    core_pick = signals.core_holding(bars, **cp).to_numpy(object)
    mf = system.get("market_filter") if market_filter is None else (market_filter or None)
    if mf and mf.get("enabled", True):
        from .market import filter_inputs as _fi
        fin = filter_inputs or _fi(idx)
        fin = {k: v.reindex(idx) for k, v in fin.items()}
        fp = {k: mf[k] for k in ("vix_days", "breadth_above", "line_bars", "hold_days") if k in mf}
        B.guard(signals.market_filter, fin, fp, name="market_filter")
        gold = signals.market_filter(fin, **fp)["gold"].to_numpy() > 0
        core_pick[gold] = mf.get("hold", core["safe"])
    if core_override is not None:
        ov = core_override.reindex(idx).to_numpy(object)
        on = np.array([isinstance(v, str) for v in ov])
        core_pick[on] = ov[on]
    sigs = []
    for s in sleeves:
        fn = family_fn(s["family"])
        p = {"ticker": s["ticker"], **sleeve_params(s)}
        B.guard(fn, {s["ticker"]: bars[s["ticker"]]}, p, name=fn.__name__)
        sg = fn(bars, **p)
        sigs.append({"name": s["name"], "t": s["ticker"], "en": sg["enter"].to_numpy(), "ex": sg["exit"].to_numpy(),
                     "st": sg["stopped"].to_numpy(), "fill": sg["fill"].to_numpy(),
                     "wild": signals.wild_days(bars[s["ticker"]]["close"]).to_numpy(),
                     "act": (np.ones(len(idx), bool) if active is None else
                             active[s["name"]].reindex(idx).fillna(False).astype(bool).to_numpy())})
    O = {t: df["open"].to_numpy(float) for t, df in bars.items()}
    C = {t: df["close"].to_numpy(float) for t, df in bars.items()}
    bil = C[cash_t]

    money = cfg.starting_money
    cash, core_t, core_sh = money, None, 0.0
    sl_sh = [0.0] * len(sigs); sl_tr = [None] * len(sigs)
    eq_prev, drift_flag = money, False
    eqs, held, borrowed, trades, switches = [], [], [], [], []
    interest = costs = 0.0
    max_gross = 0.0

    def log(d, t, side, sh, px, book):                     # fills: optional list, every trade (Prompt 11)
        if fills is not None and sh > 1e-12:
            fills.append({"date": idx[d], "ticker": t, "side": side, "shares": float(sh), "price": float(px), "book": book})

    def sleeve_val(d, at):
        return sum(sh * at[g["t"]][d] for sh, g in zip(sl_sh, sigs))

    for d in range(lo, hi + 1):
        if d > lo:
            if cash < 0:                                   # overnight interest on the loan
                days = (idx[d] - idx[d - 1]).days
                i = -cash * rate / 360 * days
                cash -= i; interest += i
            elif cash > 0:                                 # idle money in the cash ticker
                cash *= bil[d] / bil[d - 1]
            moved = False
            for k, g in enumerate(sigs):                   # sleeves dropped from the roster sell at the open
                if not g["act"][d] and sl_sh[k] > 0:
                    log(d, g["t"], "sell", sl_sh[k], O[g["t"]][d], g["name"])
                    got = sl_sh[k] * O[g["t"]][d] * (1 - c); costs += sl_sh[k] * O[g["t"]][d] * c
                    cash += got
                    trades.append({**sl_tr[k], "exit_date": idx[d], "exit_price": O[g["t"]][d], "how": "dropped",
                                   "pnl": got - sl_tr[k]["spent"]})
                    sl_sh[k], sl_tr[k], moved = 0.0, None, True
            for k, g in enumerate(sigs):                   # sleeve exits at the open
                if g["ex"][d] and sl_sh[k] > 0:
                    log(d, g["t"], "sell", sl_sh[k], O[g["t"]][d], g["name"])
                    got = sl_sh[k] * O[g["t"]][d] * (1 - c); costs += sl_sh[k] * O[g["t"]][d] * c
                    cash += got
                    trades.append({**sl_tr[k], "exit_date": idx[d], "exit_price": O[g["t"]][d], "how": "exit",
                                   "pnl": got - sl_tr[k]["spent"]})
                    sl_sh[k], sl_tr[k], moved = 0.0, None, True
            for k, g in enumerate(sigs):                   # sleeve entries at the open
                if g["en"][d] and g["act"][d] and sl_sh[k] == 0 and d - 1 >= lo:
                    half = size_rule and bool(g["wild"][d - 1])
                    spend = slot * eq_prev * (0.5 if half else 1.0)
                    sl_sh[k] = spend / (1 + c) / O[g["t"]][d]; costs += spend - spend / (1 + c)
                    cash -= spend
                    log(d, g["t"], "buy", sl_sh[k], O[g["t"]][d], g["name"])
                    sl_tr[k] = {"sleeve": g["name"], "ticker": g["t"], "signal_date": idx[d - 1], "entry_date": idx[d],
                                "entry_price": O[g["t"]][d], "spent": spend, "half_slot": half}
                    moved = True
            want_t = core_pick[d - 1]
            switch = core_t is not None and want_t != core_t
            if core_t is None or switch or drift_flag or (funding == "inside" and moved):
                if core_t is not None and switch:
                    log(d, core_t, "sell", core_sh, O[core_t][d], "core")
                    got = core_sh * O[core_t][d] * (1 - c); costs += core_sh * O[core_t][d] * c
                    cash += got; core_sh = 0.0
                    switches.append({"date": idx[d], "from": core_t, "to": want_t})
                core_t = want_t
                eq_open = cash + core_sh * O[core_t][d] + sleeve_val(d, O)
                target = eq_open - (sleeve_val(d, O) if funding == "inside" else 0.0)
                have = core_sh * O[core_t][d]
                diff = target - have
                if diff > 0:
                    spend = diff
                    log(d, core_t, "buy", spend / (1 + c) / O[core_t][d], O[core_t][d], "core")
                    core_sh += spend / (1 + c) / O[core_t][d]; costs += spend - spend / (1 + c); cash -= spend
                elif diff < 0:
                    sell = -diff / O[core_t][d]
                    log(d, core_t, "sell", sell, O[core_t][d], "core")
                    cash += sell * O[core_t][d] * (1 - c); costs += sell * O[core_t][d] * c; core_sh -= sell
                drift_flag = False
            for k, g in enumerate(sigs):                   # broker stops during the day
                if g["st"][d] and sl_sh[k] > 0:
                    f = g["fill"][d]
                    log(d, g["t"], "sell", sl_sh[k], f, g["name"] + " stop")
                    got = sl_sh[k] * f * (1 - c); costs += sl_sh[k] * f * c
                    cash += got
                    trades.append({**sl_tr[k], "exit_date": idx[d], "exit_price": f, "how": "stop", "pnl": got - sl_tr[k]["spent"]})
                    sl_sh[k], sl_tr[k] = 0.0, None
                    if funding == "inside":
                        drift_flag = True                  # the slot goes back to the core at the next open
        core_v = core_sh * C[core_t][d] if core_t else 0.0
        sv = [sh * C[g["t"]][d] for sh, g in zip(sl_sh, sigs)]
        e = cash + core_v + sum(sv)
        if d > lo:
            tgt = 1.0 - (sum(sv) / e if funding == "inside" else 0.0)
            if abs(core_v / e - tgt) > DRIFT:
                drift_flag = True
        gross = (core_v + sum(sv)) / e
        max_gross = max(max_gross, gross)
        row = {"core": core_v / e, **{g["name"]: v / e for g, v in zip(sigs, sv)}, "cash": max(cash, 0) / e}
        held.append(row); borrowed.append(max(-cash, 0) / e); eqs.append(e)
        eq_prev = e
    for k, g in enumerate(sigs):                           # trades still open: valued at the last close
        if sl_sh[k] > 0:
            trades.append({**sl_tr[k], "exit_date": pd.NaT, "exit_price": C[g["t"]][hi], "how": "open",
                           "pnl": sl_sh[k] * C[g["t"]][hi] - sl_tr[k]["spent"]})
    ix = idx[lo:hi + 1]
    equity = pd.Series(eqs, index=ix, name="equity")
    tr = pd.DataFrame(trades)
    if len(tr):
        tr["ret"] = tr["pnl"] / tr["spent"]
    res = AccountResult(equity, pd.DataFrame(held, index=ix), pd.Series(borrowed, index=ix, name="borrowed"), tr, switches)
    res.report = report(res, funding, size_rule, interest, costs, max_gross)
    if max_gross > MARGIN_LIMIT + 1e-9:
        raise RuntimeError(f"account held {max_gross:.2f}x equity, above the {MARGIN_LIMIT}x overnight limit")
    return res


def report(res: AccountResult, funding, size_rule, interest, costs, max_gross) -> dict:
    e = res.equity
    years = (e.index[-1] - e.index[0]).days / 365.25
    rpy = (e.iloc[-1] / e.iloc[0]) ** (1 / years) - 1
    dd = float((e / e.cummax() - 1).min())
    n_tr = int(len(res.trades)); n_sw = len(res.switches)
    r = e.pct_change().dropna()
    return {"start": str(e.index[0].date()), "end": str(e.index[-1].date()), "funding": funding, "size_rule": bool(size_rule),
            "start_equity": float(e.iloc[0]), "end_equity": float(e.iloc[-1]), "total_return": float(e.iloc[-1] / e.iloc[0] - 1),
            "return_per_year": float(rpy), "max_drawdown": dd, "return_per_drawdown": float(rpy / abs(dd)) if dd < 0 else float("nan"),
            "sharpe": float(r.mean() / r.std() * np.sqrt(252)) if r.std() > 0 else float("nan"),
            "sleeve_trades": n_tr, "core_switches": n_sw, "trades_per_year": float((n_tr + n_sw) / years),
            "most_borrowed": float(res.borrowed.max()), "avg_borrowed": float(res.borrowed.mean()),
            "max_gross": float(max_gross), "interest_paid": float(interest), "costs_paid": float(costs)}


def rpd(rep: dict) -> float:
    return rep["return_per_drawdown"]


# ---------------- recheck: rerun the saved account and compare with results/account.json ----------------
def recheck() -> dict:
    """Reruns every run saved in results/account.json with the system saved there and compares each
    number. Writes nothing to results/account.json (the locked test is not logged again)."""
    cfg = S.load()
    o = json.loads((ROOT / "results" / "account.json").read_text())
    system = o["system"]
    tr0, tr1, te0, te1 = cfg.train_start, cfg.train_end, cfg.test_start, cfg.test_end
    bars = _bars_for(system, te1)
    core_sys = {**system, "sleeves": []}
    runs = {("final", "on_top", "train"): (system, tr0, tr1, None), ("final", "on_top", "test"): (system, te0, te1, None),
            ("final", "inside", "train"): (system, tr0, tr1, "inside"), ("final", "inside", "test"): (system, te0, te1, "inside"),
            ("core_alone", "train"): (core_sys, tr0, tr1, None), ("core_alone", "test"): (core_sys, te0, te1, None),
            ("whole_run",): (system, tr0, te1, None), ("whole_run_core",): (core_sys, tr0, te1, None)}
    keys = ("end_equity", "return_per_year", "max_drawdown", "return_per_drawdown", "sleeve_trades", "core_switches")
    rows, same = [], True
    for path, (sysd, a, b, fund) in runs.items():
        saved = o
        for p in path:
            saved = saved[p]
        now = run(sysd, a, b, funding=fund, bars=bars, market_filter=False).report
        for k in keys:
            ok = abs(float(now[k]) - float(saved[k])) <= 1e-9 * max(1.0, abs(float(saved[k])))
            same &= ok
            rows.append({"run": "/".join(path), "number": k, "saved": saved[k], "rerun": now[k], "same": ok})
    return {"same": bool(same), "rows": rows}


if __name__ == "__main__":
    r = recheck()
    for x in r["rows"]:
        if x["number"] in ("end_equity", "return_per_drawdown"):
            print(f"{x['run']:24s} {x['number']:20s} saved {x['saved']:>14.6f}  rerun {x['rerun']:>14.6f}  {'same' if x['same'] else 'DIFFERENT'}")
    print("all numbers the same:", r["same"], f"({len(r['rows'])} checked)")
