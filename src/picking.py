"""Test the picking: re-pick the sleeves every quarter with src/repick.py (data up to each
decision's close only) and backtest that routine from start to finish with src/account.py.

  .venv/bin/python -m src.picking
Writes results/repick/<D>.json for each decision, results/picking.json, results/picking_daily.csv,
reports/picking.md and dashboard/sections/06_picking.html. A check on the routine, not a gate:
nothing in config/system.yaml changes because of it.
"""
from __future__ import annotations

import csv
import json
from datetime import datetime

import numpy as np
import pandas as pd

from . import account as A
from . import repick as R
from . import settings as S
from .data import load_bars

ROOT = S.ROOT
RES = ROOT / "results"
N_DECISIONS = 11
pct = lambda x, d=1: f"{x*100:.{d}f}%"


def decision_dates(cal: pd.DatetimeIndex, data_end, n=N_DECISIONS) -> list[pd.Timestamp]:
    """Last trading day of each of the last n quarters that end inside the data."""
    q_ends = pd.date_range(cal[0], data_end, freq="QE")
    out = [cal[cal <= q][-1] for q in q_ends if q <= pd.Timestamp(data_end)]
    return out[-n:]


def stats(e: pd.Series) -> dict:
    years = (e.index[-1] - e.index[0]).days / 365.25
    rpy = (e.iloc[-1] / e.iloc[0]) ** (1 / years) - 1
    dd = float((e / e.cummax() - 1).min())
    return {"start": str(e.index[0].date()), "end": str(e.index[-1].date()), "start_equity": float(e.iloc[0]),
            "end_equity": float(e.iloc[-1]), "total_return": float(e.iloc[-1] / e.iloc[0] - 1),
            "return_per_year": float(rpy), "max_drawdown": dd, "return_per_drawdown": float(rpy / abs(dd)) if dd < 0 else float("nan")}


def main():
    cfg = S.load()
    system = A.load_system()
    yaml_before = (ROOT / "config" / "system.yaml").read_text()
    full = R.bars_as_of(cfg.data_end, cfg)                     # sleeve tickers + cash, through the end date
    cal = load_bars([cfg.market_ticker], cfg.data_start, cfg.data_end)[cfg.market_ticker].index
    dates = decision_dates(cal, cfg.data_end)
    rosters = []
    for D in dates:
        r = R.pick(D, full, cfg, system)
        R.save(r)
        rosters.append(r)
    names = [[s["name"] for s in r["roster"]] for r in rosters]
    changes = sum(set(a) != set(b) for a, b in zip(names, names[1:]))
    adds = sum(len(set(b) - set(a)) for a, b in zip(names, names[1:]))
    drops = sum(len(set(a) - set(b)) for a, b in zip(names, names[1:]))
    ever = list(dict.fromkeys(n for ns in names for n in ns))
    lines = {s["name"]: s for r in rosters for s in r["roster"]}

    # account bars: core + cash + every sleeve ticker ever picked + the fixed sleeves
    union = {**system, "sleeves": [lines[n] for n in ever]}
    both = {**system, "sleeves": [lines[n] for n in ever] + [s for s in system["sleeves"] if s["name"] not in lines]}
    bars = A._bars_for(both, cfg.data_end)
    idx = next(iter(bars.values())).index
    start = idx[idx > dates[0]][0]
    active = {}
    for n in ever:
        a = pd.Series(False, index=idx)
        for k, D in enumerate(dates):
            on_from = idx[idx > D][0] if (idx > D).any() else None
            on_to = idx[idx > dates[k + 1]][0] if k + 1 < len(dates) else None
            if n in names[k] and on_from is not None:
                a[(idx >= on_from) & ((idx < on_to) if on_to is not None else True)] = True
        active[n] = a
    rt = A.run(union, start, cfg.data_end, bars=bars, active=active)
    core = A.run({**system, "sleeves": []}, start, cfg.data_end, bars=bars)
    fixed = A.run(system, start, cfg.data_end, bars=bars)
    runs = {"routine": rt, "core": core, "fixed": fixed}
    t0 = pd.Timestamp(cfg.test_start)
    whole = {k: v.report for k, v in runs.items()}
    locked = {k: stats(v.equity[v.equity.index >= idx[idx < t0][-1]]) for k, v in runs.items()}

    # per quarter: trades each sleeve took while on the roster
    per_q = []
    tr = rt.trades
    for k, D in enumerate(dates):
        lo = idx[idx > D][0]
        hi = idx[idx > dates[k + 1]][0] if k + 1 < len(dates) else idx[-1] + pd.Timedelta(days=1)
        row = {}
        for n in names[k]:
            m = tr[(tr.sleeve == n) & (tr.entry_date >= lo) & (tr.entry_date < hi)] if len(tr) else tr
            row[n] = {"trades": int(len(m)), "pnl": float(m.pnl.sum()) if len(m) else 0.0}
        per_q.append({"decision": str(D.date()), "takes_over": str(lo.date()), "roster": names[k], "trades": row})
    in_trade = (rt.held.drop(columns=["core", "cash"]).abs() > 1e-9).sum(axis=1)
    avg_roster = float(np.mean([len(n) for n in names]))
    latest = rosters[-1]
    fp = (f"FINGERPRINT P6: decisions={len(dates)}, average sleeves held={avg_roster:.2f}, roster changes={changes}, "
          f"routine return/yr={whole['routine']['return_per_year']*100:.2f}%, routine max DD={whole['routine']['max_drawdown']*100:.2f}%, "
          f"core return/yr={whole['core']['return_per_year']*100:.2f}%, latest roster={', '.join(names[-1]) or 'empty'}")
    out = {"decisions": [str(d.date()) for d in dates], "rosters": names, "roster_files": [f"results/repick/{d.date()}.json" for d in dates],
           "roster_changes": changes, "sleeves_added": adds, "sleeves_dropped": drops, "average_roster": avg_roster,
           "average_sleeves_in_a_trade": float(in_trade.mean()), "ever_picked": ever, "per_quarter": per_q,
           "backtest": {"start": str(start.date()), "end": str(cfg.data_end), "funding": system["funding"], "size_rule": system["size_rule"]},
           "whole": whole, "locked_test": locked, "made_money": bool(whole["routine"]["total_return"] > 0),
           "latest": {"as_of": latest["as_of"], "roster": latest["roster"], "config": system["sleeves"]},
           "routine_trades": int(len(tr)), "dropped_exits": int((tr.how == "dropped").sum()) if len(tr) else 0,
           "fingerprint": fp}
    (RES / "picking.json").write_text(json.dumps(out, indent=2, default=float))
    daily = pd.DataFrame({"routine": rt.equity, "core": core.equity, "fixed": fixed.equity, "routine_borrowed": rt.borrowed,
                          "sleeves_in_trade": in_trade})
    daily.index.name = "date"
    daily.to_csv(RES / "picking_daily.csv")
    if len(tr):
        tr.to_csv(RES / "picking_trades.csv", index=False)
    with (RES / "ideas_log.csv").open("a", newline="") as fh:
        w = csv.writer(fh)
        now = datetime.now().isoformat(timespec="seconds")
        w.writerow([now, "P6", "picking routine: quarterly re-pick (src/repick.py), 11 decisions", "2024-03-28..2026-10-23 (check, not a gate)",
                    "made money" if out["made_money"] else "lost money",
                    f"routine rpd {whole['routine']['return_per_drawdown']:.3f} vs core {whole['core']['return_per_drawdown']:.3f}; "
                    f"locked test rpd {locked['routine']['return_per_drawdown']:.3f} vs core {locked['core']['return_per_drawdown']:.3f}"])
    assert (ROOT / "config" / "system.yaml").read_text() == yaml_before
    write_report(out, rosters, cfg, system)
    write_section(out, rosters, daily, cfg)
    print(fp)
    return out


def write_report(o, rosters, cfg, system):
    W, Lk = o["whole"], o["locked_test"]
    lab = {"routine": "Routine (quarterly re-pick)", "core": "Core alone", "fixed": "Fixed sleeves (config/system.yaml)"}
    M = ["# Testing the picking: a quarterly re-pick of the sleeves", "", o["fingerprint"], "",
         "This tests the way the sleeves get picked, not just the sleeves that got picked. Every quarter, src/repick.py picks the "
         "sleeves using only data up to that quarter's last close, and the account (src/account.py, "
         f"funding {system['funding']}, size rule {'on' if system['size_rule'] else 'off'}) trades that roster until the next one. "
         "This is a check on the routine, not a gate: nothing in config/system.yaml changes because of it.", "",
         "## The routine (src/repick.py)", "",
         "- **Windows**: the recent year is the 12 months ending at the decision's close; the pick window is the 24 months before that.",
         f"- **Labels** on the pick window (src/labels.py) with minimums of {R.LABELS.keeps_min_events} events for KEEPS GOING and "
         f"{R.LABELS.snap_min_events} for SNAPS BACK.",
         "- **Candidates**: every sleeve ticker with each family that fits its label (KEEPS GOING -> breakout, SNAPS BACK -> dip-buy), standard settings.",
         f"- **Pick window**: profitable after costs, at least {R.MIN_TRADES['dip_buy']} trades for a dip-buy and {R.MIN_TRADES['breakout']} "
         "for a breakout, every neighbor profitable (src/gates.py neighbors). **Recent year**: profitable after costs.",
         f"- **Ranking**: return per drawdown on the recent year; up to {R.MAX_SLEEVES}, one per ticker, skipping any with a daily-return "
         f"correlation above {R.MAX_CORR} with one already picked (pick window and recent year together).",
         f"- **Empty slots** follow the funding way ({system['funding']}): no sleeve, nothing borrowed for it.",
         "- **Changeover**: each new roster takes over at the next open. A dropped sleeve sells at that open; a new one waits for "
         "its next entry signal; one that stays keeps its trade.",
         "- **Never reads the future**: tests/test_repick.py picks as of a quarter end in the middle of the data from the full data, "
         "from data cut at that date, and from data with everything after that date replaced by noise; all three rosters match.", "",
         "## Decisions", "", "| Decision (last close) | Takes over | Roster | Trades while on the roster |", "|---|---|---|---|"]
    for q in o["per_quarter"]:
        M.append(f"| {q['decision']} | {q['takes_over']} | {', '.join(q['roster']) or 'empty'} | "
                 + (", ".join(f"{n}: {v['trades']}" for n, v in q["trades"].items()) or "-") + " |")
    M += ["", f"Roster changes: **{o['roster_changes']}** of {len(o['decisions']) - 1} quarter-to-quarter steps "
          f"({o['sleeves_added']} sleeves added, {o['sleeves_dropped']} dropped). Average roster: {o['average_roster']:.2f} sleeves; "
          f"average sleeves in a trade on a given day: {o['average_sleeves_in_a_trade']:.2f}. The routine made {o['routine_trades']} sleeve trades, "
          f"{o['dropped_exits']} of them ended because the sleeve was dropped.", ""]
    for r in rosters:
        steps = "; ".join(f"{s['candidate'].replace('_', '-')}: {s['result']}" for s in r["ranking"]) or "no candidate passed"
        M.append(f"- {r['as_of']}: {steps}.")
    M += ["", "Every candidate, label and number for each decision: results/repick/<date>.json.", "",
          "## Results", "",
          f"Backtest {o['backtest']['start']} (first trading day after the first decision) to {o['backtest']['end']}, $100,000, "
          "same account code for all three. Locked test = the same runs from the close before "
          f"{cfg.test_start} to {cfg.test_end}.", "",
          "| Account | Return/yr | Max DD | Return/DD | Total return | Locked test return/yr | Locked test max DD | Locked test return/DD |",
          "|---|---|---|---|---|---|---|---|"]
    for k in ("routine", "core", "fixed"):
        a, b = W[k], Lk[k]
        M.append(f"| {lab[k]} | {pct(a['return_per_year'])} | {pct(a['max_drawdown'])} | {a['return_per_drawdown']:.2f} | {pct(a['total_return'])} | "
                 f"{pct(b['return_per_year'])} | {pct(b['max_drawdown'])} | {b['return_per_drawdown']:.2f} |")
    rr, cr = W["routine"]["return_per_drawdown"], W["core"]["return_per_drawdown"]
    M += ["", f"- **Did the routine make money?** {'Yes' if o['made_money'] else 'No'}: {pct(W['routine']['total_return'])} "
          f"(${W['routine']['end_equity']:,.0f}).",
          f"- **Return per drawdown vs the core alone**: {rr:.2f} vs {cr:.2f} over the whole stretch "
          f"({'better' if rr > cr else 'worse'}); {Lk['routine']['return_per_drawdown']:.2f} vs {Lk['core']['return_per_drawdown']:.2f} on the locked test "
          f"({'better' if Lk['routine']['return_per_drawdown'] > Lk['core']['return_per_drawdown'] else 'worse'}).",
          "- **The fixed sleeves are not a fair comparison before the locked test.** The sleeves in config/system.yaml were picked "
          f"on the training window ({cfg.train_start} to {cfg.train_end}), which overlaps this backtest from {o['backtest']['start']} to "
          f"{cfg.train_end}, so they had already seen those prices. Only the locked test ({cfg.test_start} on) is a fair comparison between "
          "the routine and the fixed sleeves.", "",
          f"## Latest roster vs config/system.yaml", "",
          f"As of {o['latest']['as_of']} (the last decision). Nothing was changed.", "",
          "| Routine as of " + o["latest"]["as_of"] + " | config/system.yaml |", "|---|---|"]
    a = [s["name"] for s in o["latest"]["roster"]]; b = [s["name"] for s in o["latest"]["config"]]
    for i in range(max(len(a), len(b), 1)):
        M.append(f"| {a[i] if i < len(a) else '(empty)'} | {b[i] if i < len(b) else '(empty)'} |")
    M += ["", "Daily equity: results/picking_daily.csv. Routine trades: results/picking_trades.csv. Logged in results/ideas_log.csv (P6).",
          "", "Prices are adjusted for splits and dividends as of the download, so cutting them at a past date keeps later "
          "dividend back-adjustments (a small scaling of earlier prices); returns between dividends are unchanged."]
    (ROOT / "reports" / "picking.md").write_text("\n".join(M) + "\n", encoding="utf-8")


def write_section(o, rosters, daily, cfg):
    ever = o["ever_picked"]
    head = "".join(f"<th>{q['decision'][:7]}</th>" for q in o["per_quarter"])
    rows = ""
    for n in ever:
        cells = ""
        for q in o["per_quarter"]:
            if n in q["roster"]:
                t = q["trades"][n]["trades"]
                cells += (f"<td title='{n} on the roster from {q['takes_over']}: {t} trade(s), P&amp;L ${q['trades'][n]['pnl']:,.0f}' "
                          f"style='background:#0f766e;color:#fff;text-align:center'>{t}</td>")
            else:
                cells += "<td style='background:rgba(30,58,95,.05)'></td>"
        rows += f"<tr><th>{n}</th>{cells}</tr>"
    grid = (f"<table class='assets'><thead><tr><th style='text-align:left'>Sleeve</th>{head}</tr></thead><tbody>{rows}"
            f"<tr><th>roster size</th>" + "".join(f"<td style='text-align:center'>{len(q['roster'])}</td>" for q in o["per_quarter"])
            + "</tr></tbody></table>")
    x = [str(t.date()) for t in daily.index]
    sh = int(daily.index.searchsorted(pd.Timestamp(cfg.test_start)))
    W = o["whole"]
    d_eq = {"x": x, "shadeFrom": sh, "series": [
        {"name": f"routine: ${W['routine']['end_equity']:,.0f}", "values": daily["routine"].round(0).tolist(), "color": "#0f766e"},
        {"name": f"core alone: ${W['core']['end_equity']:,.0f}", "values": daily["core"].round(0).tolist(), "color": "#1e3a5f"},
        {"name": f"fixed sleeves: ${W['fixed']['end_equity']:,.0f}", "values": daily["fixed"].round(0).tolist(), "color": "#a16207"}]}
    lab = {"routine": "Routine (quarterly re-pick)", "core": "Core alone", "fixed": "Fixed sleeves (config/system.yaml)"}
    trs = ""
    for k in ("routine", "core", "fixed"):
        a, b = o["whole"][k], o["locked_test"][k]
        trs += (f"<tr><th>{lab[k]}</th><td>{pct(a['return_per_year'])}</td><td>{pct(a['max_drawdown'])}</td><td>{a['return_per_drawdown']:.2f}</td>"
                f"<td>{pct(b['return_per_year'])}</td><td>{pct(b['max_drawdown'])}</td><td>{b['return_per_drawdown']:.2f}</td></tr>")
    tab = ("<table class='assets'><thead><tr><th></th><th colspan='3'>Whole stretch " + o["backtest"]["start"] + " to " + o["backtest"]["end"]
           + "</th><th colspan='3'>Locked test</th></tr><tr><th style='text-align:left'>Account</th>"
           + "<th>Return/yr</th><th>Max DD</th><th>Return/DD</th>" * 2 + "</tr></thead><tbody>" + trs + "</tbody></table>")
    a = [s["name"] for s in o["latest"]["roster"]]; b = [s["name"] for s in o["latest"]["config"]]
    lr = "".join(f"<tr><td style='text-align:left'>{a[i] if i < len(a) else '(empty)'}</td><td style='text-align:left'>{b[i] if i < len(b) else '(empty)'}</td></tr>"
                 for i in range(max(len(a), len(b), 1)))
    sec = f"""<section class="panel" id="pick_grid">
  <h2>Picking: who was on the roster each quarter</h2>
  <p class="sub">One column per decision (last close of the quarter), filled where the sleeve was held; the number is trades taken. {o['roster_changes']} roster changes.</p>
  {grid}
</section>
<section class="panel" id="pick_eq">
  <h2>Picking: the routine, the core alone and the fixed sleeves</h2>
  <p class="sub">$100,000 from {o['backtest']['start']}; locked test shaded. The fixed sleeves saw training prices, so only the shaded part is fair for them.</p>
  <div class="chart" id="pick_eq_chart"></div>
</section>
<section class="panel" id="pick_tab">
  <h2>Picking: results</h2>
  <p class="sub">A check on the routine, not a gate; nothing changes because of it. Return/DD = return per year / max drawdown.</p>
  {tab}
</section>
<section class="panel" id="pick_latest">
  <h2>Picking: latest roster next to config/system.yaml</h2>
  <p class="sub">Routine as of {o['latest']['as_of']}; config unchanged.</p>
  <table class='assets'><thead><tr><th style='text-align:left'>Routine as of {o['latest']['as_of']}</th><th style='text-align:left'>config/system.yaml</th></tr></thead><tbody>{lr}</tbody></table>
</section>
<script>addEventListener('load',()=>{{dash.lineChart('pick_eq_chart',{json.dumps(d_eq)});}});</script>
"""
    (ROOT / "dashboard" / "sections" / "06_picking.html").write_text(sec, encoding="utf-8")


if __name__ == "__main__":
    main()
