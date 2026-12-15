"""Prompt 5: core and sleeves together. Picks the sleeves on training, checks the size rule,
writes config/system.yaml, runs the locked test once, and the inside way on both windows.

Run:  .venv/bin/python -m src.account_build
"""
from __future__ import annotations

import csv
import json
from datetime import datetime

import numpy as np
import pandas as pd

from . import account as A
from . import backtest as B
from . import gates as G
from . import settings as S
from .data import load_bars

ROOT = S.ROOT
RES = ROOT / "results"
MAX_SLEEVES = 3
MAX_CORR = 0.6
FAM = {"dip_buy": "DIP-BUY", "breakout": "BREAKOUT"}


def sleeve_line(ticker, family):
    if family == "dip_buy":
        return {"name": f"{ticker} dip-buy", "ticker": ticker, "family": "DIP-BUY", "enabled": True,
                "rsi_below": 10, "exit_above_avg_days": 5, "max_days": 10, "stop": 0.08}
    return {"name": f"{ticker} breakout", "ticker": ticker, "family": "BREAKOUT", "enabled": True,
            "high_days": 50, "low_days": 20, "stop": 0.10}


def base_system(cfg, core):
    return {"core": core, "funding": "on_top", "slot": 0.20, "margin_rate": 0.065, "size_rule": False,
            "ai_layer": False, "cash": cfg.cash_ticker, "cost_per_fill": cfg.cost_rate, "sleeves": []}


def log(rows):
    with (RES / "ideas_log.csv").open("a", newline="") as fh:
        w = csv.writer(fh)
        now = datetime.now().isoformat(timespec="seconds")
        for r in rows:
            w.writerow([now, "P5", *r])


def write_yaml(system):
    core = system["core"]
    L = [f"core: {{engine: {core['engine']}, safe: {core['safe']}, line_days: {core['line_days']}}}",
         f"funding: {system['funding']}     # on_top = sleeves bought on top of the core with borrowed money, inside = a sleeve's slot comes out of the core",
         f"slot: {system['slot']:.2f}",
         f"margin_rate: {system['margin_rate']}   # a year, on borrowed money",
         f"size_rule: {'true' if system['size_rule'] else 'false'}    # true = a sleeve trade that starts on a wild day uses half its slot",
         f"ai_layer: {'true' if system['ai_layer'] else 'false'}     # true = the bot follows saved Fed calls for the core",
         f"cash: {system['cash']}",
         f"cost_per_fill: {system['cost_per_fill']}",
         "sleeves:            # one line per picked sleeve"]
    for s in system["sleeves"]:
        fmt = lambda v: str(v).lower() if isinstance(v, bool) else f"{v:.2f}" if isinstance(v, float) else v
        L.append("  - {" + ", ".join(f"{k}: {fmt(v)}" for k, v in s.items()) + "}")
    (ROOT / "config" / "system.yaml").write_text("\n".join(L) + "\n")


def main():
    cfg = S.load()
    gs = G.GateSettings.from_settings(cfg)
    tr0, tr1, te0, te1 = cfg.train_start, cfg.train_end, cfg.test_start, cfg.test_end
    cur = A.load_system()
    core = cur["core"]
    cand = pd.read_csv(RES / "sleeve_candidates.csv")
    passed = cand[cand.failed_at == "passed all"]
    lines = [sleeve_line(r.ticker, r.family) for r in passed.itertuples()]
    allt = list(dict.fromkeys([core["engine"], core["safe"], cfg.cash_ticker, *[s["ticker"] for s in lines]]))
    tb = B._align(load_bars(allt, cfg.data_start, tr1))
    fb = B._align(load_bars(allt, cfg.data_start, te1))

    # standalone daily returns on training, for the correlation rule
    rets = {}
    for r in passed.itertuples():
        eq = G.run_one(tb, r.ticker, r.family, None, tr0, tr1)["equity"]
        rets[f"{r.ticker} {r.family.replace('_', '-')}"] = eq.pct_change().dropna()
    corr = pd.DataFrame(rets).corr()

    sysd = base_system(cfg, core)
    run = lambda s, **k: A.run(s, tr0, tr1, bars=tb, **k)
    core_rep = run(sysd).report
    steps = [{"step": 0, "added": "core alone", "rpd": core_rep["return_per_drawdown"], "report": core_rep, "tried": {}}]
    picked, logrows = [], [("account: core alone", "train", "base", f"rpd {core_rep['return_per_drawdown']:.3f}")]
    best_rpd = core_rep["return_per_drawdown"]
    while len(picked) < MAX_SLEEVES:
        tried, skipped = {}, {}
        for s in lines:
            if s in picked:
                continue
            if any(p["ticker"] == s["ticker"] for p in picked):
                skipped[s["name"]] = "ticker already has a sleeve"; continue
            hi_c = [p["name"] for p in picked if corr.loc[s["name"], p["name"]] > MAX_CORR]
            if hi_c:
                skipped[s["name"]] = f"correlation {corr.loc[s['name'], hi_c[0]]:.2f} with {hi_c[0]}"; continue
            rep = run({**sysd, "sleeves": picked + [s]}).report
            tried[s["name"]] = rep
            logrows.append((f"account: add {s['name']} to [{', '.join(p['name'] for p in picked) or 'core'}]", "train",
                            "tried", f"rpd {rep['return_per_drawdown']:.3f}"))
        if not tried:
            steps.append({"step": len(picked) + 1, "added": None, "why": "no sleeve left to try", "skipped": skipped, "tried": {}})
            break
        name = max(tried, key=lambda k: tried[k]["return_per_drawdown"])
        if tried[name]["return_per_drawdown"] <= best_rpd:
            steps.append({"step": len(picked) + 1, "added": None, "why": "nothing improves return per drawdown",
                          "tried": {k: v["return_per_drawdown"] for k, v in tried.items()}, "skipped": skipped})
            break
        s = next(x for x in lines if x["name"] == name)
        picked.append(s); best_rpd = tried[name]["return_per_drawdown"]
        steps.append({"step": len(picked), "added": name, "rpd": best_rpd, "report": tried[name],
                      "tried": {k: v["return_per_drawdown"] for k, v in tried.items()}, "skipped": skipped})
    sysd["sleeves"] = picked

    # size check
    off = run(sysd, size_rule=False).report
    on = run(sysd, size_rule=True).report
    keep = on["return_per_drawdown"] > off["return_per_drawdown"]
    sysd["size_rule"] = bool(keep)
    logrows.append(("account: size rule (half slot on wild days)", "train", "keep" if keep else "drop",
                    f"rpd on {on['return_per_drawdown']:.3f} vs off {off['return_per_drawdown']:.3f}"))
    write_yaml(sysd)
    system = A.load_system()
    assert system["core"] == core

    # locked test, once
    rule = "account " + json.dumps(system, sort_keys=True) + f" code={B._code_hash(A.run)} test={te0}..{te1}"
    lf = RES / "locked_test_log.json"
    ll = json.loads(lf.read_text()) if lf.exists() else []
    if any(e["rule"] == rule for e in ll):
        raise RuntimeError("locked test already run for this account")
    tr_full = A.run(system, tr0, tr1, bars=fb)
    te_full = A.run(system, te0, te1, bars=fb)
    ll.append({"rule": rule, "ran_at": datetime.now().isoformat(timespec="seconds"), "total_return": te_full.report["total_return"],
               "max_drawdown": te_full.report["max_drawdown"], "pass": None, "note": "account check, not a gate"})
    lf.write_text(json.dumps(ll, indent=2))
    tr_in = A.run(system, tr0, tr1, funding="inside", bars=fb)
    te_in = A.run(system, te0, te1, funding="inside", bars=fb)
    core_sys = {**system, "sleeves": []}
    core_tr = A.run(core_sys, tr0, tr1, bars=fb); core_te = A.run(core_sys, te0, te1, bars=fb)
    whole = A.run(system, tr0, te1, bars=fb)
    whole_core = A.run(core_sys, tr0, te1, bars=fb)
    logrows += [("account: final (on top)", "locked test", "ran once", f"test rpd {te_full.report['return_per_drawdown']:.3f}"),
                ("account: final (inside)", "train+locked test", "ran", f"train rpd {tr_in.report['return_per_drawdown']:.3f}, test rpd {te_in.report['return_per_drawdown']:.3f}")]
    log(logrows)

    sl_names = [s["name"] for s in picked]
    out = {"system": system, "steps": steps, "correlation_standalone": corr.round(3).to_dict(),
           "size_check": {"off": off, "on": on, "kept": keep},
           "final": {"on_top": {"train": tr_full.report, "test": te_full.report}, "inside": {"train": tr_in.report, "test": te_in.report}},
           "core_alone": {"train": core_tr.report, "test": core_te.report},
           "whole_run": whole.report, "whole_run_core": whole_core.report,
           "p4_locked_test_failures": [f"{r.ticker} {r.family.replace('_', '-')}" for r in cand[cand.failed_at == "locked test"].itertuples()]}
    (RES / "account.json").write_text(json.dumps(out, indent=2, default=str))
    runs = {"train": tr_full, "test": te_full, "train_inside": tr_in, "test_inside": te_in, "core_train": core_tr,
            "core_test": core_te, "whole": whole, "whole_core": whole_core}
    frames = []
    for k, r in runs.items():
        f = r.held.add_prefix("held: ")
        f.insert(0, "borrowed", r.borrowed); f.insert(0, "equity", r.equity); f.insert(0, "run", k)
        frames.append(f)
    pd.concat(frames).rename_axis("date").to_csv(RES / "account_daily.csv")
    pd.concat([r.trades.assign(run=k) for k, r in runs.items() if len(r.trades)]).to_csv(RES / "account_trades.csv", index=False)
    # core and sleeve daily returns on training, for the correlation table
    cr = pd.DataFrame({"core": core_tr.equity.pct_change(), **{n: rets[n] for n in sl_names}}).dropna()
    out["correlation_picked"] = cr.corr().round(3).to_dict()
    (RES / "account.json").write_text(json.dumps(out, indent=2, default=str))
    return out, {"tr": tr_full, "te": te_full, "tr_in": tr_in, "te_in": te_in, "core_tr": core_tr, "core_te": core_te,
                 "whole": whole, "whole_core": whole_core, "bars": fb, "sl_names": sl_names}


if __name__ == "__main__":
    o, r = main()
    for s in o["steps"]:
        print(s["step"], s.get("added"), s.get("rpd"), s.get("tried"), s.get("skipped"), s.get("why"))
    print("size", o["size_check"]["kept"], o["size_check"]["on"]["return_per_drawdown"], o["size_check"]["off"]["return_per_drawdown"])
    for k in ("on_top", "inside"):
        for w in ("train", "test"):
            x = o["final"][k][w]; print(k, w, round(x["return_per_year"], 4), round(x["max_drawdown"], 4), round(x["return_per_drawdown"], 3), round(x["most_borrowed"], 3), round(x["trades_per_year"], 1))
