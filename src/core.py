"""Find the core: one simple rule that holds most of the money and trades a few times a year.

Run:  .venv/bin/python -m src.core
Steps 1-4 read the training window only. The locked test (step 5) runs once: a second run of
the same rule is refused. Writes results/core.json, results/core_daily.csv,
results/locked_test_log.json, results/ideas_tested.csv and (on a pass) config/system.yaml.
Then run  .venv/bin/python -m src.core_section  to draw dashboard section 03_core.
"""
from __future__ import annotations

import csv
import json
import sys
from datetime import datetime

import numpy as np
import pandas as pd
import yaml

from . import backtest as B
from . import labels as L
from . import settings as S
from . import signals
from .data import load_bars

ROOT = S.ROOT
RES = ROOT / "results"
LINE = 200


def held_series(values: pd.DataFrame) -> pd.Series:
    v = values.copy()
    h = v.idxmax(axis=1).where(v.max(axis=1) > 0, "none")
    return h


def summarize(res: B.Result, start, end) -> dict:
    rep = dict(res.report)
    rep.pop("guard", None)
    held = held_series(res.values)
    w = held[(held.index >= pd.Timestamp(start)) & (held.index <= pd.Timestamp(end))]
    w = w[w != "none"]
    sw = []
    prev = None
    for d, t in w.items():
        if prev is not None and t != prev:
            sw.append({"date": str(d.date()), "from": prev, "to": t})   # held from this day's open
        prev = t
    years = (res.equity.index[-1] - res.equity.index[0]).days / 365.25
    rep.update({
        "first_held_day": str(w.index[0].date()) if len(w) else None,
        "switches": len(sw), "switches_per_year": len(sw) / years if years else float("nan"),
        "time_share": {t: float(x) for t, x in w.value_counts(normalize=True).items()},
        "costs_paid": float(res.costs), "switch_list": sw,
    })
    return rep


def run_rule(bars, fn, params, start, end, cost=None, name=None):
    b = {t: bars[t] for t in (params["engine"], params["safe"])}
    return B.run(b, fn, params=params, start=start, end=end, cost_rate=cost, name=name)


def write_system_yaml(engine: str, safe: str) -> None:
    f = ROOT / "config" / "system.yaml"
    data = yaml.safe_load(f.read_text()) if f.exists() else None
    data = data or {}
    data["core"] = {"engine": engine, "safe": safe, "line_days": LINE}
    f.write_text(yaml.safe_dump(data, sort_keys=False))


def log_idea(idea: str, window: str, result: str, detail: str) -> None:
    f = RES / "ideas_tested.csv"
    new = not f.exists()
    with f.open("a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["timestamp", "prompt", "idea", "window", "result", "detail"])
        w.writerow([datetime.now().isoformat(timespec="seconds"), "P3", idea, window, result, detail])


def main(train_only: bool = False, engine_override: str | None = None):
    cfg = S.load()
    tr0, tr1, te0, te1 = cfg.train_start, cfg.train_end, cfg.test_start, cfg.test_end
    out: dict = {"settings": {"train": [str(tr0), str(tr1)], "test": [str(te0), str(te1)],
                              "cost_rate": cfg.cost_rate, "starting_money": cfg.starting_money}}

    # ---- Step 1: the engine (from the Prompt 1 asset study) ----
    prof = pd.read_csv(RES / "asset_profiles.csv").set_index("ticker")
    gaps = prof.loc[list(cfg.engine_candidates), "trend_gap"].astype(float)
    rule_pick = str(gaps.idxmax())
    engine = engine_override or rule_pick
    out["step1_engine"] = {"trend_gap": gaps.round(6).to_dict(), "engine": engine, "rule_pick": rule_pick,
                           "chosen_by": "your pick" if engine_override else "biggest trend gap"}

    # ---- Step 2: the safe asset (training window only) ----
    tickers = list(dict.fromkeys([*cfg.engine_candidates, *cfg.safe_candidates, cfg.cash_ticker]))
    tb = load_bars(tickers, cfg.data_start, tr1)
    ec = tb[engine]["close"]
    down = L.market_downtrend_days(ec, tr0, tr1)              # engine's downtrend days
    inw = ec.index[(ec.index >= pd.Timestamp(tr0)) & (ec.index <= pd.Timestamp(tr1))]
    bpy = len(inw) / ((inw[-1] - inw[0]).days / 365.25)
    er = ec.pct_change()
    rows = {}
    for s in cfg.safe_candidates:
        r = tb[s]["close"].reindex(ec.index).ffill().pct_change()
        rows[s] = {"down_return": L.annualized(r.reindex(down), bpy),
                   "corr_engine": float(r.reindex(inw).corr(er.reindex(inw)))}
    cash_ret = rows[cfg.cash_ticker]["down_return"]
    eligible = {s: v for s, v in rows.items() if v["corr_engine"] < 0.5}
    best = max(eligible, key=lambda s: eligible[s]["down_return"]) if eligible else None
    safe = best if best and eligible[best]["down_return"] > cash_ret else cfg.cash_ticker
    out["step2_safe"] = {"engine_down_days": int(len(down)), "candidates": rows,
                         "cash_ticker_return": cash_ret, "safe": safe}

    # ---- Step 3: the switch on the training window ----
    base = {"engine": engine, "safe": safe, "line_bars": LINE}
    r3 = run_rule(tb, signals.trend_switch, base, tr0, tr1, name="trend_switch")
    out["step3_train"] = summarize(r3, tr0, tr1)

    # ---- Step 4: neighbors (training window only) ----
    neigh = [("100-day line", signals.trend_switch, {**base, "line_bars": 100}, "trend_switch"),
             ("150-day line", signals.trend_switch, {**base, "line_bars": 150}, "trend_switch"),
             ("250-day line", signals.trend_switch, {**base, "line_bars": 250}, "trend_switch"),
             ("200-day EMA", signals.trend_switch_ema, base, "trend_switch_ema"),
             ("50/200 cross", signals.cross_switch, {"engine": engine, "safe": safe, "fast": 50, "slow": 200}, "cross_switch")]
    nres = {"200-day line (core)": {k: out["step3_train"][k] for k in ("total_return", "return_per_year", "max_drawdown", "switches")}}
    for lab, fn, p, nm in neigh:
        s4 = summarize(run_rule(tb, fn, p, tr0, tr1, name=nm), tr0, tr1)
        nres[lab] = {k: s4[k] for k in ("total_return", "return_per_year", "max_drawdown", "switches")}
    neighbors_pass = all(v["total_return"] > 0 for k, v in nres.items() if k != "200-day line (core)")
    out["step4_neighbors"] = {"results": nres, "pass_rule": "every neighbor makes money after costs",
                              "pass": neighbors_pass}

    daily = pd.DataFrame({"equity": r3.equity, "held": held_series(r3.values), "window": "train"})
    rule_id = f"trend_switch engine={engine} safe={safe} line_days={LINE} code={B._code_hash(signals.trend_switch)}"
    if not neighbors_pass:
        out["failed_step"] = 4
        c2 = cfg.cost_rate * 2
        out["step6_cost_check"] = {"cost_rate": c2, "test": "not run: the locked test is kept unused",
            "train": {k: v for k, v in summarize(run_rule(tb, signals.trend_switch, base, tr0, tr1, cost=c2, name="trend_switch"), tr0, tr1).items() if k != "switch_list"}}
        out["step5_locked_test"] = {"status": "not run: step 4 failed, the locked test is kept unused"}
        log_idea(f"core: trend switch {engine}/{safe} 200-day", "train", "fail (neighbors)",
                 "; ".join(f"{k} {v['total_return']:.4f}" for k, v in nres.items()))
        _save(out, daily)
        return out

    if train_only:
        return out

    # ---- Step 5: locked test, once ----
    log_f = RES / "locked_test_log.json"
    log = json.loads(log_f.read_text()) if log_f.exists() else []
    if any(e["rule"] == rule_id for e in log):
        sys.exit(f"locked test already run for: {rule_id}. It runs once; refusing to run it again.")
    fb = load_bars(tickers, cfg.data_start, te1)               # first read of data after training
    r5 = run_rule(fb, signals.trend_switch, base, te0, te1, name="trend_switch")
    s5 = summarize(r5, te0, te1)
    locked_pass = s5["total_return"] > 0
    out["step5_locked_test"] = {**s5, "pass_rule": "makes money after costs", "pass": locked_pass}
    log.append({"rule": rule_id, "ran_at": datetime.now().isoformat(timespec="seconds"),
                "total_return": s5["total_return"], "pass": locked_pass})
    log_f.write_text(json.dumps(log, indent=2))
    daily = pd.concat([daily, pd.DataFrame({"equity": r5.equity.iloc[1:] / r5.equity.iloc[0] * r3.equity.iloc[-1],
                                            "held": held_series(r5.values).iloc[1:], "window": "test"})])

    # ---- Step 6: cost check, double cost, both windows ----
    c2 = cfg.cost_rate * 2
    out["step6_cost_check"] = {
        "cost_rate": c2,
        "train": {k: v for k, v in summarize(run_rule(tb, signals.trend_switch, base, tr0, tr1, cost=c2, name="trend_switch"), tr0, tr1).items() if k != "switch_list"},
        "test": {k: v for k, v in summarize(run_rule(fb, signals.trend_switch, base, te0, te1, cost=c2, name="trend_switch"), te0, te1).items() if k != "switch_list"},
    }

    passed = neighbors_pass and locked_pass
    out["passed"] = passed
    if passed:
        write_system_yaml(engine, safe)
        out["saved_to_system_yaml"] = {"engine": engine, "safe": safe, "line_days": LINE}
    else:
        out["failed_step"] = 5
    log_idea(f"core: trend switch {engine}/{safe} 200-day", "train+locked test",
             "pass" if passed else "fail (locked test)",
             f"train {out['step3_train']['return_per_year']:.4f}/yr, test {s5['return_per_year']:.4f}/yr")
    _save(out, daily)
    return out


def _save(out, daily):
    RES.mkdir(exist_ok=True)
    (RES / "core.json").write_text(json.dumps(out, indent=2, default=float))
    daily.index.name = "date"
    daily.to_csv(RES / "core_daily.csv")


def fingerprint(out) -> str:
    e, s = out["step1_engine"]["engine"], out["step2_safe"]["safe"]
    t = out["step3_train"]
    lt = out.get("step5_locked_test", {})
    pct = lambda x: f"{x*100:.2f}" if isinstance(x, (int, float)) else "n/a"
    return (f"FINGERPRINT P3: engine={e}, safe={s}, train return/yr={pct(t['return_per_year'])}%, "
            f"train max DD={pct(t['max_drawdown'])}%, test return/yr={pct(lt.get('return_per_year'))}%, "
            f"test max DD={pct(lt.get('max_drawdown'))}%, train switches={t['switches']}, "
            f"neighbors={'pass' if out['step4_neighbors']['pass'] else 'fail'}, "
            f"locked test={'pass' if lt.get('pass') else ('fail' if 'pass' in lt else 'not run')}")


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", default=None, help="override the trend-gap engine pick")
    o = main(engine_override=ap.parse_args().engine)
    print(json.dumps({k: v for k, v in o.items() if k not in ("step3_train",)}, indent=1, default=float)[:6000])
    print(fingerprint(o))
