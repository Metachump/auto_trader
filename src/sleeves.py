"""PROOF: find the sleeves. Uses labels (Prompt 1), the backtester (Prompt 2) and src/gates.py.

Run:  .venv/bin/python -m src.sleeves
Gates 1-5 read the training window only; the locked test runs once, only for survivors.
Writes results/sleeves.json, results/sleeve_candidates.csv, reports/sleeves.md,
dashboard/sections/04_sleeves.html, and adds every candidate to results/ideas_tested.csv.
"""
from __future__ import annotations

import csv
import json
from datetime import datetime

import numpy as np
import pandas as pd

from . import backtest as B
from . import gates as G
from . import settings as S
from .data import load_bars

ROOT = S.ROOT
RES = ROOT / "results"


def main():
    cfg = S.load()
    gs = G.GateSettings.from_settings(cfg)
    tick = list(cfg.sleeve_tickers)
    out = {"settings": {"train": [str(gs.train_start), str(gs.train_end)], "test": [str(gs.test_start), str(gs.test_end)],
                        "min_trades": gs.min_trades, "min_profit_factor": gs.min_profit_factor,
                        "test_max_dd_multiple": gs.test_max_dd_multiple, "cost_rate": cfg.cost_rate,
                        "dip_buy": G.signals.asdict(G.signals.DipBuySettings()),
                        "breakout": G.signals.asdict(G.signals.BreakoutSettings())}}

    # 1. look-ahead guard on the market ticker (training data)
    tb = load_bars(tick, cfg.data_start, gs.train_end)
    mk = {cfg.market_ticker: tb[cfg.market_ticker]}
    out["guard"] = {}
    for fam, f in G.FAMILIES.items():
        try:
            g = B.guard(f.fn, mk, {"ticker": cfg.market_ticker}, name=fam, force=True)
            out["guard"][fam] = f"got through ({g['days_checked']} days matched)"
        except B.LookAheadError as e:
            raise SystemExit(f"{fam}: {e}")

    # 2. label every sleeve ticker on training
    labels = {t: G.label_ticker(tb[t]["close"], gs) for t in tick}
    out["labels"] = labels

    # 3-4. every sleeve ticker with both families, gates 1-5 on training
    cands = [G.train_gates(tb, t, fam, labels[t], gs) for t in tick for fam in G.FAMILIES]
    survivors = [c for c in cands if c["failed_at"] is None]

    # gate 6: locked test, once, survivors only
    if survivors:
        fb = load_bars(tick, cfg.data_start, gs.test_end)
        for c in survivors:
            G.locked_gate(fb, c, gs)
    fun = G.funnel(cands)
    out["funnel"] = fun
    out["passed"] = [f"{c['ticker']} {c['family']}" for c in cands if c["failed_at"] is None]
    out["candidates"] = [{k: v for k, v in c.items() if not k.startswith("_")} for c in cands]
    RES.mkdir(exist_ok=True)
    (RES / "sleeves.json").write_text(json.dumps(out, indent=2, default=float))
    rows = []
    for c in cands:
        t, te = c["train"], c.get("test", {})
        rows.append({"ticker": c["ticker"], "family": c["family"], "label_needed": c["label_needed"],
                     "has_label": c["gates"]["fits"], "failed_at": c["failed_at"] or "passed all",
                     "train_total_return": t["total_return"], "train_return_per_year": t["return_per_year"],
                     "train_max_dd": t["max_drawdown"], "train_trades": t["trades"], "train_pf": t["profit_factor"],
                     "train_win_rate": t["win_rate"], "train_exposure": t["exposure"], "train_stops": t["stops"],
                     "neighbors_min": min(c["neighbors"].values()) if "neighbors" in c else np.nan,
                     "test_total_return": te.get("total_return", np.nan), "test_max_dd": te.get("max_drawdown", np.nan),
                     "test_dd_limit": c.get("test_dd_limit", np.nan), "test_trades": te.get("trades", np.nan)})
    df = pd.DataFrame(rows)
    df.to_csv(RES / "sleeve_candidates.csv", index=False)
    _log_ideas(cands)
    write_report(out, df)
    write_section(out, df, cands)
    return out, df, cands


def _log_ideas(cands):
    f = RES / "ideas_tested.csv"
    new = not f.exists()
    with f.open("a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["timestamp", "prompt", "idea", "window", "result", "detail"])
        now = datetime.now().isoformat(timespec="seconds")
        for c in cands:
            t = c["train"]
            w.writerow([now, "P4", f"sleeve: {c['family']} {c['ticker']}",
                        "train+locked test" if "test" in c else "train",
                        "pass" if c["failed_at"] is None else f"fail ({c['failed_at']})",
                        f"train {t['total_return']:.4f} total, {t['trades']} trades, pf {t['profit_factor']:.2f}"])


pct = lambda x, d=1: "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x*100:.{d}f}%"


def write_report(out, df):
    L = ["# Sleeves: smaller strategies that fit how each ticker moves", "",
         f"Training {out['settings']['train'][0]} to {out['settings']['train'][1]}; locked test {out['settings']['test'][0]} to "
         f"{out['settings']['test'][1]}, run once and only for candidates that passed every training gate.", "",
         "Look-ahead guard on the market ticker: " + "; ".join(f"{k} {v}" for k, v in out["guard"].items()) + ".", "",
         "## Funnel", "", "| After gate | Left |", "|---|---|"]
    L += [f"| {f['gate']} | {f['left']} |" for f in out["funnel"]]
    L += ["", "## Passed every gate", ""]
    L += [f"- {p}" for p in out["passed"]] or ["- none"]
    L += ["", "## Every candidate", "",
          "| Ticker | Family | Has label | Stopped at | Train total | Train max DD | Trades | Profit factor | Worst neighbor | Test total | Test max DD (limit) |",
          "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in df.itertuples():
        L.append(f"| {r.ticker} | {r.family} | {'yes' if r.has_label else 'no'} | {r.failed_at} | {pct(r.train_total_return)} | "
                 f"{pct(r.train_max_dd)} | {r.train_trades} | {r.train_pf:.2f} | {pct(r.neighbors_min)} | {pct(r.test_total_return)} | "
                 f"{pct(r.test_max_dd)} ({pct(r.test_dd_limit)}) |")
    (ROOT / "reports" / "sleeves.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def write_section(out, df, cands):
    fun = out["funnel"]
    d_f = {"labels": [f["gate"] for f in fun], "values": [f["left"] for f in fun],
           "tips": [f"<b>after {f['gate']}</b><br>{f['left']} left" for f in fun]}
    order = {g: i for i, g in enumerate(["passed all", *reversed(G.GATES)])}
    sdf = df.assign(o=df.failed_at.map(order)).sort_values(["o", "train_total_return"], ascending=[True, False])
    rows = []
    for r in sdf.itertuples():
        tag = ("<span class='tag t0'>passed</span>" if r.failed_at == "passed all"
               else f"<span class='none'>{r.failed_at}</span>")
        rows.append(f"<tr><th>{r.ticker}</th><td style='text-align:left'>{r.family.replace('_', '-')}</td><td style='text-align:left'>{tag}</td>"
                    f"<td>{pct(r.train_total_return)}</td><td>{pct(r.train_max_dd)}</td><td>{r.train_trades}</td>"
                    f"<td>{'' if np.isnan(r.train_pf) else f'{r.train_pf:.2f}'}</td><td>{pct(r.neighbors_min)}</td>"
                    f"<td>{pct(r.test_total_return)}</td><td>{pct(r.test_max_dd)}</td></tr>")
    eq_series, x = [], None
    for c in cands:
        if "_test_equity" in c and c["failed_at"] is None:
            tr, te = c["_train_equity"], c["_test_equity"]
            e = pd.concat([tr, te.iloc[1:] / te.iloc[0] * tr.iloc[-1]])
            e = e[~e.index.duplicated()]
            if x is None:
                x = e.index
            eq_series.append({"name": f"{c['ticker']} {c['family'].replace('_','-')}",
                              "values": [round(v, 2) for v in e.reindex(x).ffill()]})
    eq_html = ""
    if eq_series:
        step = 3
        d_eq = {"x": [str(d.date()) for d in x[::step]], "series": [{**s, "values": s["values"][::step]} for s in eq_series]}
        eq_html = f"""<section class="panel" id="sl_eq">
  <h2>Sleeves that passed every gate</h2>
  <p class="sub">Each on its own $100,000, training then locked test (from {out['settings']['test'][0]}).</p>
  <div class="chart" id="sl_eq_chart"></div>
</section>"""
        eq_js = f"dash.lineChart('sl_eq_chart',{json.dumps(d_eq)});"
    else:
        eq_js = ""
    sec = f"""<section class="panel" id="sl_funnel">
  <h2>Sleeves: candidates left after each gate</h2>
  <p class="sub">{fun[0]['left']} candidates: every sleeve ticker with dip-buy and breakout. Gates in order, training first, locked test last.</p>
  <div id="sl_funnel_chart"></div>
</section>
<section class="panel" id="sl_table">
  <h2>Sleeves: every candidate</h2>
  <p class="sub">Where each one stopped, with its training numbers; test numbers only for those that reached the locked test.</p>
  <table class="assets"><thead><tr><th style="text-align:left">Ticker</th><th style="text-align:left">Family</th><th style="text-align:left">Result</th>
  <th>Train total</th><th>Train max DD</th><th>Trades</th><th>Profit factor</th><th>Worst neighbor</th><th>Test total</th><th>Test max DD</th></tr></thead>
  <tbody>{''.join(rows)}</tbody></table>
</section>
{eq_html}
<script>addEventListener('load',()=>{{dash.barChart('sl_funnel_chart',{json.dumps(d_f)},{{fmt:v=>String(v),color:'#0f766e'}});{eq_js}}});</script>
"""
    (ROOT / "dashboard" / "sections" / "04_sleeves.html").write_text(sec, encoding="utf-8")


if __name__ == "__main__":
    o, d, c = main()
    print(json.dumps(o["guard"]), json.dumps(o["funnel"]), o["passed"])
