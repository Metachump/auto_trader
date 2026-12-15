"""Prompt 4b: Claude's sleeve ideas, tested the same way as the standard sleeves.

Run:  .venv/bin/python -m src.ideas
Each idea is paired with every sleeve ticker that has its label on training and run through
src/gates.py. Nothing here goes into the account. Writes results/ideas.csv, results/ideas.json,
reports/ideas.md, dashboard/sections/04b_ideas.html, and logs every candidate in ideas_tested.csv.
"""
from __future__ import annotations

import csv
import html
import inspect
import json
from dataclasses import asdict
from datetime import datetime

import numpy as np
import pandas as pd

from . import backtest as B
from . import gates as G
from . import idea_rules as R
from . import settings as S
from .data import load_bars

ROOT = S.ROOT
RES = ROOT / "results"
STAGES = ["proposed", "fits", "profitable", "trades", "pf", "neighbors", "locked test"]


def rule_text(fn):
    return " ".join(inspect.getdoc(fn).split())


def main():
    cfg = S.load()
    gs = G.GateSettings.from_settings(cfg)
    tick = list(cfg.sleeve_tickers)
    tb = load_bars(tick, cfg.data_start, gs.train_end)
    labels = {t: G.label_ticker(tb[t]["close"], gs) for t in tick}
    mk = {cfg.market_ticker: tb[cfg.market_ticker]}

    ideas, cands = [], []
    for num, name, fn, st, label, steps in R.IDEAS:
        fam = G.register(G.Family(fn.__name__, fn, label, R.neighbors(steps), None, rule_text(fn)))
        g = B.guard(fn, mk, {"ticker": cfg.market_ticker}, name=fam.name, force=True)
        tks = [t for t in tick if labels[t][label]]
        idea = {"n": num, "name": name, "family": fam.name, "label": label, "rules": fam.rules,
                "settings": asdict(st()), "neighbors": [f"{k}={v}" for p in fam.neighbors for k, v in p.items()],
                "tickers": tks, "guard": f"got through ({g['days_checked']} days matched)"}
        for t in tks:
            c = G.train_gates(tb, t, fam.name, labels[t], gs)
            c["idea"] = num
            cands.append(c)
        ideas.append(idea)

    survivors = [c for c in cands if c["failed_at"] is None]
    if survivors:
        fb = load_bars(tick, cfg.data_start, gs.test_end)
        for c in survivors:
            G.locked_gate(fb, c, gs)

    def stage(c):
        if c["failed_at"] is None:
            return "passed"
        i = G.GATES.index(c["failed_at"])
        return "proposed" if i == 0 else G.GATES[i - 1]
    for c in cands:
        c["stage"] = stage(c)
    cf = G.funnel(cands)
    idea_counts = [{"stage": "proposed", "ideas": len(ideas), "candidates": len(cands)}]
    for g in G.GATES:
        left = {c["idea"] for c in cands if all(c["gates"].get(x) for x in G.GATES[:G.GATES.index(g) + 1])}
        n_c = next(f["left"] for f in cf if f["gate"] == g)
        idea_counts.append({"stage": g, "ideas": len(left), "candidates": n_c})
    rank = {s: i for i, s in enumerate(["proposed", *G.GATES, "passed"])}
    for i in ideas:
        cs = [c for c in cands if c["idea"] == i["n"]]
        best = max((c["stage"] for c in cs), key=rank.get, default="proposed")
        i["stage"] = "passed locked test" if best == "passed" else f"passed {best}" if best != "proposed" else "proposed"
        i["passed"] = [c["ticker"] for c in cs if c["stage"] == "passed"]
        i["passed_training"] = [c["ticker"] for c in cs if c["gates"].get("neighbors")]

    passed = [f"{c['ticker']} {c['family']}" for c in cands if c["stage"] == "passed"]
    out = {"ideas": ideas, "counts": idea_counts, "passed": passed,
           "settings": {"short_hold_days": gs.short_hold_days, "min_trades_short": gs.min_trades_short,
                        "min_trades_long": gs.min_trades_long, "min_profit_factor": gs.min_profit_factor,
                        "test_max_dd_multiple": gs.test_max_dd_multiple},
           "candidates": [{k: v for k, v in c.items() if not k.startswith("_")} for c in cands]}
    RES.mkdir(exist_ok=True)
    (RES / "ideas.json").write_text(json.dumps(out, indent=2, default=float))
    by_n = {i["n"]: i for i in ideas}
    rows = []
    for c in cands:
        i, t, te = by_n[c["idea"]], c["train"], c.get("test", {})
        rows.append({"idea": i["n"], "name": i["name"], "family": c["family"], "ticker": c["ticker"], "label": i["label"],
                     "rules": i["rules"], "settings": json.dumps(i["settings"]), "neighbors": "; ".join(i["neighbors"]),
                     "stage_reached": c["stage"], "failed_at": c["failed_at"] or "",
                     "train_total_return": t["total_return"], "train_return_per_year": t["return_per_year"],
                     "train_max_dd": t["max_drawdown"], "train_trades": t["trades"], "trades_needed": c["trades_needed"],
                     "train_avg_hold_days": t["avg_hold_days"], "train_pf": t["profit_factor"], "train_win_rate": t["win_rate"],
                     "train_exposure": t["exposure"],
                     "neighbors_min": min(c["neighbors"].values()) if "neighbors" in c else np.nan,
                     "test_total_return": te.get("total_return", np.nan), "test_max_dd": te.get("max_drawdown", np.nan),
                     "test_dd_limit": c.get("test_dd_limit", np.nan), "test_trades": te.get("trades", np.nan)})
    df = pd.DataFrame(rows)
    df.to_csv(RES / "ideas.csv", index=False)
    _log(cands, by_n)
    write_report(out, df)
    write_section(out, df, cands, by_n)
    return out, df, cands


def _log(cands, by_n):
    f = RES / "ideas_tested.csv"
    now = datetime.now().isoformat(timespec="seconds")
    with f.open("a", newline="") as fh:
        w = csv.writer(fh)
        for c in cands:
            t = c["train"]
            w.writerow([now, "P4b", f"claude idea {c['idea']} {by_n[c['idea']]['name']}: {c['ticker']}",
                        "train+locked test" if "test" in c else "train",
                        "pass" if c["failed_at"] is None else f"fail ({c['failed_at']})",
                        f"train {t['total_return']:.4f} total, {t['trades']} trades, pf {t['profit_factor']:.2f}"])


def pct(x, d=1):
    return "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x*100:.{d}f}%"


def write_report(out, df):
    L = ["# Claude's sleeve ideas", "",
         "Ten rules that fit the Prompt 1 labels, none a plain RSI(2) dip-buy or plain 50-day breakout. "
         "Each is paired with every sleeve ticker that has its label on training and run through src/gates.py. "
         "Daily bars. Buy at the next open after the signal close, sell at the next open after the exit close, "
         "broker stop counted from the entry day. Enough trades: 15 if the average hold on training is 10 days or less, 6 otherwise. "
         "Nothing here goes into the account.", "",
         "## Count at each stage", "", "| Stage | Ideas | Candidates (idea x ticker) |", "|---|---|---|"]
    L += [f"| {c['stage']} | {c['ideas']} | {c['candidates']} |" for c in out["counts"]]
    L += ["", "## Passed every gate", ""] + ([f"- {p}" for p in out["passed"]] or ["- none"])
    for i in out["ideas"]:
        L += ["", f"## {i['n']}. {i['name']} ({i['label'].replace('_', ' ')})", "",
              f"Rules: {i['rules']}", "", f"Settings: `{json.dumps(i['settings'])}`", "",
              f"Neighbors: {', '.join(i['neighbors'])}", "", f"Look-ahead guard on SPY: {i['guard']}. Furthest stage: {i['stage']}.", "",
              "| Ticker | Stage reached | Train total | Max DD | Trades (needed) | Avg hold | PF | Worst neighbor | Test total | Test max DD (limit) |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for r in df[df.idea == i["n"]].itertuples():
            L.append(f"| {r.ticker} | {r.stage_reached} | {pct(r.train_total_return)} | {pct(r.train_max_dd)} | {r.train_trades} ({r.trades_needed}) | "
                     f"{r.train_avg_hold_days:.1f} | {r.train_pf:.2f} | {pct(r.neighbors_min)} | {pct(r.test_total_return)} | "
                     f"{pct(r.test_max_dd)} ({pct(r.test_dd_limit)}) |")
    (ROOT / "reports" / "ideas.md").write_text("\n".join(L) + "\n", encoding="utf-8")


def _spark(tr, te):
    e = pd.concat([tr, te.iloc[1:] / te.iloc[0] * tr.iloc[-1]])
    e = e[~e.index.duplicated()].iloc[::2]
    v = e.to_numpy(); n = len(v); lo, hi = v.min(), v.max()
    W, H = 300, 70
    xs = np.arange(n) / (n - 1) * W; ys = H - (v - lo) / (hi - lo or 1) * (H - 6) - 3
    split = int(e.index.searchsorted(te.index[0])) / (n - 1) * W
    pts = " ".join(f"{x:.1f},{y:.1f}" for x, y in zip(xs, ys))
    return (f"<svg viewBox='0 0 {W} {H}' width='100%' height='{H}' preserveAspectRatio='none'>"
            f"<rect x='{split:.1f}' y='0' width='{W-split:.1f}' height='{H}' fill='#a16207' opacity='0.07'/>"
            f"<polyline points='{pts}' fill='none' stroke='#0f766e' stroke-width='1.6'/></svg>")


def write_section(out, df, cands, by_n):
    cnt = out["counts"]
    d = {"labels": [c["stage"] for c in cnt], "values": [c["ideas"] for c in cnt],
         "tips": [f"<b>{c['stage']}</b><br>{c['ideas']} ideas, {c['candidates']} candidates" for c in cnt]}
    cards = []
    for c in cands:
        if c["stage"] != "passed":
            continue
        i, t, te = by_n[c["idea"]], c["train"], c["test"]
        tip = html.escape(f"<b>{c['ticker']} · {i['name']}</b><br>train {pct(t['total_return'])}, max DD {pct(t['max_drawdown'])}"
                          f"<br>test {pct(te['total_return'])}, max DD {pct(te['max_drawdown'])}", quote=True)
        cards.append(f"""<div class="idea-card" data-tip="{tip}">
  <div class="ic-head"><b>{c['ticker']}</b> · {html.escape(i['name'])} <span class="tag t0">{i['label'].replace('_', ' ')}</span></div>
  <div class="ic-rule">{html.escape(i['rules'])}</div>
  {_spark(c['_train_equity'], c['_test_equity'])}
  <div class="ic-nums"><span>Train <b>{pct(t['total_return'])}</b> · DD {pct(t['max_drawdown'])} · {t['trades']} trades · PF {t['profit_factor']:.2f}</span>
  <span>Test <b>{pct(te['total_return'])}</b> · DD {pct(te['max_drawdown'])} · {te['trades']} trades</span></div>
</div>""")
    body = "".join(cards) or "<p class='sub'>No idea passed every gate.</p>"
    sec = f"""<section class="panel" id="ideas_count">
  <h2>Claude's ideas: how many reached each stage</h2>
  <p class="sub">{cnt[0]['ideas']} ideas, {cnt[0]['candidates']} idea-ticker candidates, through the same gates as the standard sleeves. Hover for candidate counts.</p>
  <div id="ideas_count_chart"></div>
</section>
<section class="panel" id="ideas_cards">
  <h2>Claude's ideas: the ones that passed</h2>
  <p class="sub">Each on its own $100,000; bronze shading marks the locked test. None go into the account.</p>
  <style>#ideas_cards .grid{{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}}
  .idea-card{{border:1px solid #0f766e55;border-radius:8px;padding:10px 12px;background:#ffffffcc}}
  .ic-head{{font-size:15px;margin-bottom:4px}} .ic-rule{{font-size:12px;color:#334;line-height:1.35;margin-bottom:6px}}
  .ic-nums{{display:flex;flex-direction:column;font-size:12.5px;color:#1e3a5f;margin-top:4px}}</style>
  <div class="grid">{body}</div>
</section>
<script>addEventListener('load',()=>dash.barChart('ideas_count_chart',{json.dumps(d)},{{fmt:v=>String(v),color:'#1e3a5f'}}));</script>
"""
    (ROOT / "dashboard" / "sections" / "04b_ideas.html").write_text(sec, encoding="utf-8")


if __name__ == "__main__":
    o, d, c = main()
    print(json.dumps(o["counts"]))
    print(o["passed"])
