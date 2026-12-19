"""The bench (Prompt 12): every sleeve that passed every gate but isn't in the account with its
exact rules, with its return per drawdown, its locked test (or recent year) result, and its
correlation with the core and with each live sleeve.

Where the sleeves come from:
  P4      results/sleeve_candidates.csv, failed_at == "passed all" (results/sleeves.csv in the prompt)
  P4b     results/ideas.csv, stage_reached == "passed"
  repick  the roster of the latest results/repick/*.json
  results/ideas_log.csv is read too: its "pass" rows are the same P4 and P4b sleeves (and the core,
  the market filter and the Fed-call layer, which aren't sleeves).

Correlation: daily returns of each sleeve on its own money (all in while in a trade, flat otherwise)
against the core alone (results/account.py with no sleeves) and against each live sleeve, on the
sleeve's own tested window: training + locked test for P4/P4b, pick window + recent year for a
re-pick sleeve.

    python -m src.bench          writes results/bench.csv
"""
from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd

from . import account as A
from . import backtest as B
from . import settings as S
from .data import load_bars

ROOT = S.ROOT
OUT = ROOT / "results" / "bench.csv"
P4_RULES = {"dip_buy": ("DIP-BUY", "dip-buy", {"rsi_below": 10, "exit_above_avg_days": 5, "max_days": 10, "stop": 0.08}),
            "breakout": ("BREAKOUT", "breakout", {"high_days": 50, "low_days": 20, "stop": 0.10})}
DROP = ("name", "ticker", "family", "enabled")


def _years(a, b) -> float:
    return (pd.Timestamp(b) - pd.Timestamp(a)).days / 365.25


def latest_repick() -> Path:
    return sorted((ROOT / "results" / "repick").glob("*.json"))[-1]


def same_rules(a: dict, b: dict) -> bool:
    ka = {k: v for k, v in a.items() if k not in DROP}
    kb = {k: v for k, v in b.items() if k not in DROP}
    return a["ticker"] == b["ticker"] and a["family"] == b["family"] and \
        set(ka) == set(kb) and all(abs(float(ka[k]) - float(kb[k])) < 1e-12 for k in ka)


def candidates(cfg: S.Settings | None = None) -> list[dict]:
    """Every sleeve that passed every gate, as a system.yaml sleeve line plus its tested numbers."""
    cfg = cfg or S.load()
    tr = (str(cfg.train_start), str(cfg.train_end)); te = (str(cfg.test_start), str(cfg.test_end))
    ty, ey = _years(*tr), _years(*te)
    out = []
    sc = pd.read_csv(ROOT / "results" / "sleeve_candidates.csv")
    for _, r in sc[sc.failed_at == "passed all"].iterrows():
        fam, word, rules = P4_RULES[r.family]
        test_rpy = (1 + r.test_total_return) ** (1 / ey) - 1
        out.append({"source": "P4", "sleeve": {"name": f"{r.ticker} {word}", "ticker": r.ticker, "family": fam, "enabled": True, **rules},
                    "tested_window": f"{tr[0]}..{te[1]}", "window": tr, "check_window": "training",
                    "rpd": r.train_return_per_year / abs(r.train_max_dd), "rpd_window": "training",
                    "result_window": "locked test", "result_return": r.test_total_return, "result_max_dd": r.test_max_dd,
                    "result_rpd": test_rpy / abs(r.test_max_dd) if r.test_max_dd < 0 else np.nan,
                    "first_max_dd": r.train_max_dd, "second_max_dd": r.test_max_dd,
                    "trades_per_year": (r.train_trades + r.test_trades) / (ty + ey), "corr_start": tr[0], "corr_end": te[1]})
    ideas = pd.read_csv(ROOT / "results" / "ideas.csv")
    for _, r in ideas[ideas.stage_reached == "passed"].iterrows():
        fam = r.family.upper().replace("_", "-")
        test_rpy = (1 + r.test_total_return) ** (1 / ey) - 1
        out.append({"source": "P4b", "sleeve": {"name": f"{r.ticker} {r['name'].lower()}", "ticker": r.ticker, "family": fam,
                                                "enabled": True, **json.loads(r.settings)},
                    "tested_window": f"{tr[0]}..{te[1]}", "window": tr, "check_window": "training",
                    "rpd": r.train_return_per_year / abs(r.train_max_dd), "rpd_window": "training",
                    "result_window": "locked test", "result_return": r.test_total_return, "result_max_dd": r.test_max_dd,
                    "result_rpd": test_rpy / abs(r.test_max_dd) if r.test_max_dd < 0 else np.nan,
                    "first_max_dd": r.train_max_dd, "second_max_dd": r.test_max_dd,
                    "trades_per_year": (r.train_trades + r.test_trades) / (ty + ey), "corr_start": tr[0], "corr_end": te[1]})
    rp = latest_repick()
    d = json.loads(rp.read_text())
    w = d["windows"]
    p0, r0, r1 = w["pick_start"], w["recent_start"], w["recent_end"]
    cand = {(c["ticker"], c["family"]): c for c in d["candidates"]}
    for s in d["roster"]:
        c = cand[(s["ticker"], "dip_buy" if s["family"] == "DIP-BUY" else "breakout")]
        pk, rc = c["pick"], c["recent"]
        out.append({"source": f"repick {rp.stem}", "sleeve": s,
                    "tested_window": f"{p0}..{r1}", "window": (r0, r1), "check_window": "recent year",
                    "rpd": pk["return_per_year"] / abs(pk["max_drawdown"]), "rpd_window": "pick window",
                    "result_window": "recent year", "result_return": rc["total_return"], "result_max_dd": rc["max_drawdown"],
                    "result_rpd": rc["return_per_drawdown"],
                    "first_max_dd": pk["max_drawdown"], "second_max_dd": rc["max_drawdown"],
                    "trades_per_year": (pk["trades"] + rc["trades"]) / _years(p0, r1), "corr_start": p0, "corr_end": r1})
    return out


def sleeve_returns(sleeve: dict, bars: dict, start, end) -> pd.Series:
    """Daily returns of one sleeve on its own money."""
    t = sleeve["ticker"]
    res = B.run({t: bars[t]}, A.family_fn(sleeve["family"]), kind="sleeve", ticker=t,
                params={"ticker": t, **A.sleeve_params(sleeve)}, start=start, end=end, name=A.family_fn(sleeve["family"]).__name__, cash_ticker="")
    return res.equity.pct_change().dropna()


def core_returns(system: dict, bars: dict, start, end) -> pd.Series:
    return A.run({**system, "sleeves": []}, start, end, bars=bars, market_filter=False).equity.pct_change().dropna()


def corr(a: pd.Series, b: pd.Series) -> float:
    j = pd.concat([a, b], axis=1, join="inner").dropna()
    if len(j) < 20 or j.iloc[:, 0].std() == 0 or j.iloc[:, 1].std() == 0:
        return float("nan")
    return float(j.iloc[:, 0].corr(j.iloc[:, 1]))


def all_bars(system: dict, extra: list[str], last_day) -> dict:
    cfg = S.load()
    core = system["core"]
    tick = list(dict.fromkeys([core["engine"], core["safe"], system.get("cash", cfg.cash_ticker),
                               *[s["ticker"] for s in system.get("sleeves", [])], *extra]))
    return B._align(load_bars(tick, cfg.data_start, last_day))


def build(system: dict | None = None, write: bool = True) -> pd.DataFrame:
    cfg = S.load()
    system = system or A.load_system()
    live = [s for s in system.get("sleeves", []) if s.get("enabled", True)]
    cands = [c for c in candidates(cfg) if not any(same_rules(c["sleeve"], s) for s in system.get("sleeves", []))]
    bars = all_bars(system, [c["sleeve"]["ticker"] for c in cands], cfg.test_end)
    rows, cache = [], {}
    for c in cands:
        a, b = c["corr_start"], c["corr_end"]
        if (a, b) not in cache:
            cache[(a, b)] = {"core": core_returns(system, bars, a, b),
                             **{s["name"]: sleeve_returns(s, bars, a, b) for s in live}}
        mine = sleeve_returns(c["sleeve"], bars, a, b)
        s = c["sleeve"]
        row = {"sleeve": s["name"], "source": c["source"], "ticker": s["ticker"], "family": s["family"],
               "rules": json.dumps({k: v for k, v in s.items() if k not in DROP}),
               "tested_window": c["tested_window"], "check_window": c["check_window"],
               "rpd_window": c["rpd_window"], "return_per_drawdown": c["rpd"],
               "result_window": c["result_window"], "result_return": c["result_return"],
               "result_max_dd": c["result_max_dd"], "result_return_per_drawdown": c["result_rpd"],
               "worst_tested_dd": min(c["first_max_dd"], c["second_max_dd"]),
               "tested_trades_per_year": c["trades_per_year"],
               "corr_core": corr(mine, cache[(a, b)]["core"])}
        for sl in live:
            row[f"corr {sl['name']}"] = corr(mine, cache[(a, b)][sl["name"]])
        row["yaml"] = "{" + ", ".join(f"{k}: {str(v).lower() if isinstance(v, bool) else v}" for k, v in s.items()) + "}"
        rows.append(row)
    df = pd.DataFrame(rows).sort_values("result_return_per_drawdown", ascending=False).reset_index(drop=True)
    if write:
        df.to_csv(OUT, index=False)
    return df


def load() -> pd.DataFrame:
    return pd.read_csv(OUT) if OUT.exists() else pd.DataFrame()


def sleeve_from_row(r) -> dict:
    return {"name": r["sleeve"], "ticker": r["ticker"], "family": r["family"], "enabled": True, **json.loads(r["rules"])}


if __name__ == "__main__":
    df = build()
    cols = ["sleeve", "source", "return_per_drawdown", "result_window", "result_return", "result_max_dd",
            "result_return_per_drawdown", "corr_core"] + [c for c in df.columns if c.startswith("corr ")]
    with pd.option_context("display.width", 250, "display.max_columns", 30):
        print(df[cols].round(3).to_string())
    print(f"bench: {len(df)} sleeves -> {OUT.relative_to(ROOT)}")
