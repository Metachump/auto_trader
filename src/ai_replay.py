"""Prompt 7: score the sealed Fed calls.

A call for a statement released on day d starts at the next trading day's open and lasts its
number of trading days; a newer call replaces an older one (a newer hold ends whatever is running,
though no two calls in the replay overlap); cash means the cash ticker. The core runs alone, with the
dated calls and with the hidden calls, over the whole replay, training and the locked test.
Refuses to run unless results/ai_replay/sealed.json exists and every hash matches.

Answer, set before scoring: turn the layer on only if the core with the hidden calls beats the core
alone on return per drawdown over the whole replay. config/system.yaml is not changed.

    .venv/bin/python -m src.ai_replay
"""
from __future__ import annotations

import csv
import json
from datetime import datetime

import numpy as np
import pandas as pd

from . import account as A
from . import settings as S
from . import fed_calls as F

ROOT = S.ROOT
RES = ROOT / "results"


def override(calls, idx, engine, safe, cash_t) -> pd.Series:
    """Ticker the core holds at the next open, set at each close (None = trend switch decides)."""
    tick = {engine: engine, safe: safe, "cash": cash_t}
    ov = np.full(len(idx), None, dtype=object)
    for c in sorted(calls, key=lambda c: c["date"]):
        d = int(idx.searchsorted(pd.Timestamp(c["date"])))      # release day (a trading day)
        assert idx[d] == pd.Timestamp(c["date"]), c["date"]
        ov[d:] = None                                            # newer call replaces older
        if c["action"] != "hold":
            ov[d:d + int(c["days"])] = tick[c["action"]]        # closes d..d+N-1 -> opens d+1..d+N
    return pd.Series(ov, index=idx)


def main():
    seal = F.verify_seal()
    cfg = S.load()
    system = {**A.load_system(), "sleeves": []}          # the core on its own
    core = system["core"]
    windows = {"whole replay": (cfg.train_start, cfg.test_end), "training": (cfg.train_start, cfg.train_end),
               "locked test": (cfg.test_start, cfg.test_end)}
    bars = A._bars_for(system, cfg.test_end)
    idx = next(iter(bars.values())).index
    calls = {k: F.load_calls(k) for k in ("dated", "hidden")}
    ovs = {k: override(v, idx, core["engine"], core["safe"], system["cash"]) for k, v in calls.items()}
    runs = {"core alone": None, "dated calls": ovs["dated"], "hidden calls": ovs["hidden"]}
    table, curves = {}, {}
    for name, ov in runs.items():
        table[name] = {}
        for w, (a, b) in windows.items():
            r = A.run(system, a, b, bars=bars, market_filter=False, core_override=ov)
            rep = r.report
            table[name][w] = {k: rep[k] for k in ("return_per_year", "max_drawdown", "return_per_drawdown",
                                                  "total_return", "core_switches")}
            if w == "whole replay":
                curves[name] = r.equity
    d, h = calls["dated"], calls["hidden"]
    agree = sum(x["action"] == y["action"] and x["days"] == y["days"] for x, y in zip(d, h))
    agree_action = sum(x["action"] == y["action"] for x, y in zip(d, h))
    rp = {k: table[k]["whole replay"]["return_per_drawdown"] for k in runs}
    on = rp["hidden calls"] > rp["core alone"]
    out = {"model": F.MODEL, "statements": len(d), "calls_dated": len(d), "calls_hidden": len(h),
           "failed_dated": sum(c["status"] != "ok" for c in d), "failed_hidden": sum(c["status"] != "ok" for c in h),
           "agreed_pct": 100 * agree / len(d), "agreed_action_pct": 100 * agree_action / len(d),
           "table": table, "answer": "turn on" if on else "leave off",
           "dated_minus_hidden_rpd": rp["dated calls"] - rp["hidden calls"],
           "days_overridden": {k: int(sum(isinstance(v, str) for v in ovs[k].loc[pd.Timestamp(cfg.train_start):pd.Timestamp(cfg.test_end)]))
                               for k in ovs},
           "sealed_files": len(seal["files"]), "yaml_changed": False}
    (RES / "ai_replay" / "score.json").write_text(json.dumps(out, indent=2))
    pd.DataFrame(curves).to_csv(RES / "ai_replay" / "equity.csv")
    with (RES / "ideas_log.csv").open("a", newline="") as fh:
        w = csv.writer(fh)
        now = datetime.now().isoformat(timespec="seconds")
        core_rpd = table["core alone"]["whole replay"]["return_per_drawdown"]
        for k in ("dated calls", "hidden calls"):
            t = table[k]["whole replay"]
            res = (("pass" if on else "fail") + " (turn on rule)") if k == "hidden calls" else "memory check only"
            w.writerow([now, "P7", f"Fed-call layer, {k} ({F.MODEL.split(' (')[0]})", "whole replay 2022-01-03..2026-10-23",
                        res, f"rpd {t['return_per_drawdown']:.3f} vs core alone {core_rpd:.3f}; "
                        f"{t['return_per_year']:.4f}/yr, max DD {t['max_drawdown']:.4f}"])
    return out


if __name__ == "__main__":
    o = main()
    print(json.dumps({k: v for k, v in o.items() if k != "table"}, indent=2))
    for n, t in o["table"].items():
        for w, r in t.items():
            print(f"{n:13s} {w:13s} {r['return_per_year']*100:6.2f}%/yr  DD {r['max_drawdown']*100:6.2f}%  RPD {r['return_per_drawdown']:.3f}  switches {r['core_switches']}")
