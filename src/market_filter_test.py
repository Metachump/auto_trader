"""Prompt 6: a market filter on the account in config/system.yaml.

Filter: when VIX is above the median of its values in the 365 calendar days before, and breadth
(share of S&P 500 stocks closing above their own 200-day line) is over 50%, the core holds gold
for 5 days, then goes back to normal trading.

Passes if (1) training return per drawdown improves on the account without it, and (2) the locked
test, run once, makes money with a max drawdown no deeper than the account's without it.
The locked test only runs if (1) passes. config/system.yaml is not changed.

Run:  .venv/bin/python -m src.market_filter_test
"""
from __future__ import annotations

import csv
import json
from datetime import datetime

import pandas as pd

from . import account as A
from . import backtest as B
from . import settings as S
from . import signals
from .market import filter_inputs

ROOT = S.ROOT
RES = ROOT / "results"
FILTER = {"enabled": True, "rule": "vix_breadth", "vix_days": 365, "breadth_above": 0.50,
          "line_bars": 200, "hold_days": 5, "hold": "GLD"}
NAME = "market filter: VIX above 365-day median and breadth > 50% -> core in GLD 5 days"


def main():
    cfg = S.load()
    tr0, tr1, te0, te1 = cfg.train_start, cfg.train_end, cfg.test_start, cfg.test_end
    system = A.load_system()
    yaml_before = (ROOT / "config" / "system.yaml").read_text()
    fb = A._bars_for({**system, "market_filter": FILTER}, te1)
    idx = next(iter(fb.values())).index
    fin = filter_inputs(idx)
    g = B.guard(signals.market_filter, fin, {k: FILTER[k] for k in ("vix_days", "breadth_above", "line_bars", "hold_days")},
                name="market_filter", force=True)
    sig = signals.market_filter(fin, **{k: FILTER[k] for k in ("vix_days", "breadth_above", "line_bars", "hold_days")})

    without_tr = A.run(system, tr0, tr1, bars=fb, market_filter=False)
    with_tr = A.run(system, tr0, tr1, bars=fb, market_filter=FILTER, filter_inputs=fin)
    r0, r1 = without_tr.report, with_tr.report
    train_ok = r1["return_per_drawdown"] > r0["return_per_drawdown"]

    out = {"filter": FILTER, "guard": g, "train": {"without": r0, "with": r1, "pass": bool(train_ok)}}
    log_rows = [(NAME, "train", "pass" if train_ok else "fail (train)",
                 f"rpd with {r1['return_per_drawdown']:.3f} vs without {r0['return_per_drawdown']:.3f}")]
    w = sig.loc[pd.Timestamp(tr0):pd.Timestamp(tr1)]
    out["train"]["filter_starts"] = int(w["start"].sum())
    out["train"]["gold_days"] = int(w["gold"].sum())
    out["train"]["on_days"] = int(w["on"].sum())
    out["train"]["days"] = int(len(w))

    test_ok = None
    if train_ok:
        rule = NAME + " " + json.dumps(FILTER, sort_keys=True) + f" code={B._code_hash(signals.market_filter)} test={te0}..{te1}"
        lf = RES / "locked_test_log.json"
        ll = json.loads(lf.read_text()) if lf.exists() else []
        if any(e["rule"] == rule for e in ll):
            raise RuntimeError("locked test already run for this filter")
        without_te = A.run(system, te0, te1, bars=fb, market_filter=False)
        with_te = A.run(system, te0, te1, bars=fb, market_filter=FILTER, filter_inputs=fin)
        t0, t1 = without_te.report, with_te.report
        test_ok = t1["total_return"] > 0 and t1["max_drawdown"] >= t0["max_drawdown"]
        ll.append({"rule": rule, "ran_at": datetime.now().isoformat(timespec="seconds"), "total_return": t1["total_return"],
                   "max_drawdown": t1["max_drawdown"], "pass": bool(test_ok),
                   "note": f"max DD limit = account without filter {t0['max_drawdown']:.4f}"})
        lf.write_text(json.dumps(ll, indent=2))
        wt = sig.loc[pd.Timestamp(te0):pd.Timestamp(te1)]
        out["test"] = {"without": t0, "with": t1, "pass": bool(test_ok), "filter_starts": int(wt["start"].sum()),
                       "gold_days": int(wt["gold"].sum())}
        log_rows.append((NAME, "locked test", "pass" if test_ok else "fail (locked test)",
                         f"test return {t1['total_return']:.4f}, max DD {t1['max_drawdown']:.4f} vs without {t0['max_drawdown']:.4f}"))
        daily = pd.DataFrame({"window": "train", "without": without_tr.equity, "with": with_tr.equity})
        daily = pd.concat([daily, pd.DataFrame({"window": "test", "without": without_te.equity, "with": with_te.equity})])
    else:
        daily = pd.DataFrame({"window": "train", "without": without_tr.equity, "with": with_tr.equity})
    out["passed"] = bool(train_ok and test_ok)
    daily = daily.join(sig[["vix", "vix_median", "breadth", "on", "gold"]], how="left")
    daily.index.name = "date"
    daily.to_csv(RES / "market_filter_daily.csv")
    with (RES / "ideas_log.csv").open("a", newline="") as fh:
        wr = csv.writer(fh)
        now = datetime.now().isoformat(timespec="seconds")
        for r in log_rows:
            wr.writerow([now, "P5b", *r])
    (RES / "market_filter.json").write_text(json.dumps(out, indent=2, default=str))
    assert (ROOT / "config" / "system.yaml").read_text() == yaml_before
    print(json.dumps({k: out[k] for k in ("passed",)}, indent=1), log_rows)


if __name__ == "__main__":
    main()
