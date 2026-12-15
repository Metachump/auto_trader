"""reports/account.md, results/final_rules.md, dashboard sections 05_account and 00_overview,
from results/account.json and results/account_daily.csv (no backtests are run here except the
market ticker bought and held, for the overview chart)."""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import account as A
from . import settings as S
from .data import load_bars

ROOT = S.ROOT
RES = ROOT / "results"
SEC = ROOT / "dashboard" / "sections"
COL = {"core QQQ": "#1e3a5f", "core GLD": "#a16207", "cash": "#94a3b8"}
SLC = ["#0f766e", "#14b8a6", "#5eead4"]
pct = lambda x, d=1: "n/a" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x*100:.{d}f}%"


def final_rules(system, cfg) -> str:
    core = system["core"]
    L = ["# Final rules", "", f"Written from config/system.yaml. Daily bars. Costs {system['cost_per_fill']*100:.2f}% of the traded value on every buy and sell. "
         "Every signal is worked out at a close and traded at the next open. Long only.", "",
         "## Core", "",
         f"Hold {core['engine']} while it closes above its {core['line_days']}-day simple moving average; otherwise hold {core['safe']}. "
         f"Switch at the next open after the close that changes it. The core is fully invested: "
         + ("100% of equity" if system["funding"] == "on_top" else "100% of equity minus what the sleeves hold")
         + ", set back to that at every switch and whenever it drifts more than 5 points away.", "",
         "## Sleeves", ""]
    for s in system["sleeves"]:
        if s["family"] == "DIP-BUY":
            L.append(f"- **{s['name']}** (DIP-BUY): buy {s['ticker']} at the next open after a close with RSI(2) below {s['rsi_below']} "
                     f"while it's above its 200-day line. Sell at the next open after a close above its {s['exit_above_avg_days']}-day simple "
                     f"moving average, or after the {s['max_days']}th close in the trade, whichever comes first. A stop held at the broker "
                     f"{s['stop']*100:.0f}% below the entry price, from the entry day.")
        else:
            L.append(f"- **{s['name']}** (BREAKOUT): buy {s['ticker']} at the next open after a close that's the highest close of the last "
                     f"{s['high_days']} days (counting that day) while it's above its 200-day line. Sell at the next open after a close that's the "
                     f"lowest close of the last {s['low_days']} days (counting that day) or a close below its line. A stop held at the broker "
                     f"{s['stop']*100:.0f}% below the entry price, from the entry day.")
    L += ["", "## Money", "",
          f"- Slot: each sleeve trade uses {system['slot']*100:.0f}% of the account's equity at its signal close.",
          f"- Funding: **{system['funding']}**. " + (
              "A sleeve trade is bought on top of the core with money borrowed from the broker, and the loan is paid back when the trade "
              f"ends, so with {len(system['sleeves'])} sleeves the account holds between 100% and {100 + 100*system['slot']*len(system['sleeves']):.0f}% "
              "of its equity (more if a sleeve has gained while equity has fallen), inside the 2x a margin account can hold overnight."
              if system["funding"] == "on_top" else "A sleeve trade takes its slot out of the core, and it goes back when the trade ends. No loan."),
          f"- For an account that can't borrow, the inside way does the same with no loan: a sleeve trade takes its slot out of the core, and it goes back when the trade ends.",
          f"- Margin rate: {system['margin_rate']*100:.1f}% a year on borrowed money, charged each night on the amount borrowed, divided by 360.",
          f"- Size rule: **{'on' if system['size_rule'] else 'off'}**. "
          + ("A sleeve trade whose entry signal comes on a wild day for its ticker uses half its slot." if system["size_rule"]
             else "When on, a sleeve trade whose entry signal comes on a wild day for its ticker (its 20-day volatility above its own one-year median) would use half its slot; it's off because it didn't improve training return per drawdown."),
          f"- Idle money sits in {system['cash']}. A sleeve and the core can hold the same ticker.",
          f"- AI layer: {'on' if system['ai_layer'] else 'off'}."]
    return "\n".join(L) + "\n"


def main():
    cfg = S.load()
    o = json.loads((RES / "account.json").read_text())
    system = A.load_system()
    daily = pd.read_csv(RES / "account_daily.csv", index_col=0, parse_dates=True)
    core_json = json.loads((RES / "core.json").read_text())
    sleeves_json = json.loads((RES / "sleeves.json").read_text())
    rules = final_rules(system, cfg)
    (RES / "final_rules.md").write_text(rules, encoding="utf-8")
    fin, ca = o["final"], o["core_alone"]
    names = [s["name"] for s in system["sleeves"]]

    # ---------- report ----------
    R = ["# Core and sleeves together", "",
         f"Core {system['core']['engine']}/{system['core']['safe']} plus {', '.join(names)}, funded {system['funding']}, slot "
         f"{system['slot']*100:.0f}%, margin rate {system['margin_rate']*100:.1f}%, size rule {'on' if system['size_rule'] else 'off'}. "
         "The account backtest is src/account.py, which reads config/system.yaml.", "",
         "## Picking the sleeves on training", "",
         "Start with the core alone; add the sleeve that improves return per drawdown (return per year divided by max drawdown) the most; "
         "repeat until three sleeves or nothing improves it. One sleeve per ticker; skip any whose daily returns (on its own money, training) "
         "have a correlation above 0.6 with one already picked. Candidates: the 7 sleeves that passed every gate in Prompt 4.", "",
         "| Step | Added | Return per drawdown | Tried (return per drawdown) | Skipped |", "|---|---|---|---|---|"]
    for s in o["steps"]:
        tried = "; ".join(f"{k} {v:.3f}" for k, v in s.get("tried", {}).items())
        sk = "; ".join(f"{k}: {v}" for k, v in s.get("skipped", {}).items())
        R.append(f"| {s['step']} | {s.get('added') or 'none: ' + s.get('why', '')} | {s['rpd']:.3f} |" if s.get("added") else
                 f"| {s['step']} | none ({s.get('why')}) | | {tried} | {sk} |")
        if s.get("added"):
            R[-1] = f"| {s['step']} | {s['added']} | {s['rpd']:.3f} | {tried} | {sk} |"
    sc = o["size_check"]
    R += ["", "## Size check", "",
          f"With the size rule on (half slot when the entry signal comes on a wild day for its ticker), training return per drawdown is "
          f"{sc['on']['return_per_drawdown']:.3f} against {sc['off']['return_per_drawdown']:.3f} with it off, so it's "
          f"{'kept' if sc['kept'] else 'not kept'}. A wild day for a ticker: its 20-day volatility of daily returns is above its own median "
          "20-day volatility over the 252 days up to that close.", "",
          "## The final account", "",
          "| Way | Window | Return per year | Max drawdown | Return per drawdown | Trades per year | Most borrowed | Interest paid |",
          "|---|---|---|---|---|---|---|---|"]
    for way, lab in (("on_top", "on top (borrowing)"), ("inside", "inside (no loan)")):
        for w in ("train", "test"):
            x = fin[way][w]
            R.append(f"| {lab} | {w} | {pct(x['return_per_year'])} | {pct(x['max_drawdown'])} | {x['return_per_drawdown']:.2f} | "
                     f"{x['trades_per_year']:.1f} | {pct(x['most_borrowed'])} | ${x['interest_paid']:,.0f} |")
    for w in ("train", "test"):
        x = ca[w]
        R.append(f"| core alone | {w} | {pct(x['return_per_year'])} | {pct(x['max_drawdown'])} | {x['return_per_drawdown']:.2f} | {x['trades_per_year']:.1f} | 0% | $0 |")
    R += ["", "Trades per year counts sleeve round trips plus core switches (drift top-ups aren't counted).", "",
          "## The locked test is a check, not a fresh test", "",
          "The final account's locked test was run once. But the test window has been seen before: the core runs looked at it, and in "
          "Prompt 4 these sleeves failed the locked test and were already dropped: " + ", ".join(o["p4_locked_test_failures"]) +
          ". Every sleeve on the list here had passed its locked test, so the account's test result is a check that the pieces fit "
          "together, not an independent test. The inside way was also run on both windows, for accounts that can't borrow.", "",
          "## Correlation of daily returns on training", "",
          "| | " + " | ".join(o["correlation_picked"]) + " |", "|---|" + "---|" * len(o["correlation_picked"])]
    cp = o["correlation_picked"]
    for a in cp:
        R.append(f"| {a} | " + " | ".join(f"{cp[a][b]:.2f}" for b in cp) + " |")
    R += ["", "## Final rules", "", rules.split("\n", 2)[2]]
    (ROOT / "reports" / "account.md").write_text("\n".join(R) + "\n", encoding="utf-8")

    # ---------- 05_account ----------
    whole = daily[daily.run == "whole"]; wc = daily[daily.run == "whole_core"]
    sh = int(whole.index.searchsorted(pd.Timestamp(cfg.test_start)))
    xs = [str(d.date()) for d in whole.index]
    dd = lambda e: ((e / e.cummax() - 1) * 100).round(2).tolist()
    d_eq = {"x": xs, "shadeFrom": sh, "series": [{"name": "core alone", "values": wc["equity"].round(0).tolist(), "color": "#1e3a5f"},
                                                 {"name": "full account", "values": whole["equity"].round(0).tolist(), "color": "#0f766e"}]}
    d_dd = {"x": xs, "shadeFrom": sh, "shadeLabel": " ", "series": [{"name": "core alone DD %", "values": dd(wc["equity"]), "color": "#1e3a5f"},
                                                 {"name": "full account DD %", "values": dd(whole["equity"]), "color": "#0f766e"}]}
    d_b = {"x": xs, "shadeFrom": sh, "series": [{"name": "borrowed, % of equity", "values": (whole["borrowed"] * 100).round(2).tolist(), "color": "#a16207"}]}
    # held: core split by asset
    core_daily = pd.read_csv(RES / "core_daily.csv", index_col=0, parse_dates=True)
    hcols = [c for c in whole.columns if c.startswith("held: ")]
    # which core asset was held: from the trend switch on the same bars
    from . import signals
    from . import backtest as B
    bars = B._align(load_bars([system["core"]["engine"], system["core"]["safe"]], cfg.data_start, cfg.test_end))
    w = signals.trend_switch(bars, system["core"]["engine"], system["core"]["safe"], system["core"]["line_days"])
    eng = (w[system["core"]["engine"]].shift(1) > 0).reindex(whole.index).fillna(False)
    eng.iloc[0] = False
    corev = whole["held: core"]
    series = [{"name": f"core {system['core']['engine']}", "values": (corev.where(eng, 0)).round(4).tolist(), "color": COL["core QQQ"]},
              {"name": f"core {system['core']['safe']}", "values": (corev.where(~eng, 0)).round(4).tolist(), "color": COL["core GLD"]}]
    for i, n in enumerate(names):
        series.append({"name": n, "values": whole[f"held: {n}"].round(4).tolist(), "color": SLC[i % 3]})
    series.append({"name": "cash (" + system["cash"] + ")", "values": whole["held: cash"].round(4).tolist(), "color": COL["cash"]})
    d_h = {"x": xs, "shadeFrom": sh, "ref": 1.0, "series": series}
    steps = o["steps"]
    lab = [("core alone" if s["step"] == 0 else f"+ {s['added']}") for s in steps if s["step"] == 0 or s.get("added")]
    val = [s["rpd"] for s in steps if s["step"] == 0 or s.get("added")]
    tips = []
    for s in steps:
        if s["step"] == 0:
            tips.append(f"<b>core alone</b><br>return per drawdown {s['rpd']:.3f}")
        elif s.get("added"):
            tips.append(f"<b>step {s['step']}: + {s['added']}</b><br>" + "<br>".join(f"{k}: {v:.3f}" for k, v in s["tried"].items())
                        + ("<br>skipped: " + "; ".join(f"{k} ({v})" for k, v in s["skipped"].items()) if s["skipped"] else ""))
    last = steps[-1]
    if not last.get("added"):
        lab.append(f"step {last['step']}: nothing better"); val.append(max(last["tried"].values()) if last["tried"] else 0)
        tips.append(f"<b>step {last['step']}: {last['why']}</b><br>" + "<br>".join(f"{k}: {v:.3f}" for k, v in last["tried"].items())
                    + ("<br>skipped: " + "; ".join(f"{k} ({v})" for k, v in last["skipped"].items()) if last["skipped"] else ""))
    lab.append("size rule on"); val.append(sc["on"]["return_per_drawdown"])
    tips.append(f"<b>size rule on</b><br>{sc['on']['return_per_drawdown']:.3f} vs {sc['off']['return_per_drawdown']:.3f} off: {'kept' if sc['kept'] else 'not kept'}")
    colors = ["#1e3a5f"] + ["#0f766e"] * (len([s for s in steps if s["step"] > 0 and s.get("added")])) + (["#94a3b8"] if not last.get("added") else []) + (["#0f766e" if sc["kept"] else "#94a3b8"])
    d_p = {"labels": lab, "values": [round(v, 3) for v in val], "tips": tips, "colors": colors}
    cpn = list(cp)
    ctab = "<table class='assets'><thead><tr><th></th>" + "".join(f"<th>{a}</th>" for a in cpn) + "</tr></thead><tbody>" + "".join(
        f"<tr><th>{a}</th>" + "".join(f"<td>{cp[a][b]:.2f}</td>" for b in cpn) + "</tr>" for a in cpn) + "</tbody></table>"
    def frow(lab_, f):
        return (f"<tr><th>{lab_}</th>" + "".join(f"<td>{pct(f[w]['return_per_year'])}</td><td>{pct(f[w]['max_drawdown'])}</td>"
                f"<td>{f[w]['return_per_drawdown']:.2f}</td><td>{f[w]['trades_per_year']:.1f}</td>" for w in ("train", "test")) + "</tr>")
    ftab = ("<table class='assets'><thead><tr><th></th><th colspan='4'>Training</th><th colspan='4'>Locked test</th></tr><tr><th style='text-align:left'>Way</th>"
            + "<th>Return/yr</th><th>Max DD</th><th>Return/DD</th><th>Trades/yr</th>" * 2 + "</tr></thead><tbody>"
            + frow("Final account (on top, borrowing)", fin["on_top"]) + frow("Inside way (no loan)", fin["inside"]) + frow("Core alone", ca) + "</tbody></table>")
    legend = lambda ss: "<div class='legend' style='display:flex;gap:16px;flex-wrap:wrap;font-size:13px;margin:4px 0'>" + "".join(
        f"<span><span style='display:inline-block;width:12px;height:12px;background:{s['color']};border-radius:2px;margin-right:5px;vertical-align:-1px'></span>{s['name']}</span>" for s in ss) + "</div>"
    mb = fin["on_top"]
    sec5 = f"""<section class="panel" id="acct_pick">
  <h2>Account: picking the sleeves on training</h2>
  <p class="sub">Return per drawdown after each step; hover for every sleeve tried. One per ticker, none above 0.6 correlation with one picked.</p>
  <div id="acct_pick_chart"></div>
</section>
<section class="panel" id="acct_eq">
  <h2>Account: core alone and the full account</h2>
  <p class="sub">One run from {cfg.train_start} to {cfg.test_end} on $100,000; drawdowns underneath; locked test shaded.</p>
  {legend(d_eq['series'])}
  <div class="chart" id="acct_eq_chart" style="height:300px"></div>
  <div class="chart" id="acct_dd_chart" style="height:150px"></div>
</section>
<section class="panel" id="acct_borrow">
  <h2>Account: how much it borrowed each day</h2>
  <p class="sub">Loan from the broker as a share of equity; most {pct(max(mb['train']['most_borrowed'], mb['test']['most_borrowed']))}, paid {system['margin_rate']*100:.1f}% a year.</p>
  <div class="chart" id="acct_borrow_chart"></div>
</section>
<section class="panel" id="acct_corr">
  <h2>Account: correlation of the core and each picked sleeve</h2>
  <p class="sub">Daily returns on training, each on its own money.</p>
  {ctab}
</section>
<section class="panel" id="acct_final">
  <h2>Account: the final account on both windows</h2>
  <p class="sub">Trades per year count sleeve trades plus core switches. The inside way holds the same trades with no loan.</p>
  {ftab}
</section>
<section class="panel" id="acct_held">
  <h2>Account: what it held over time</h2>
  <p class="sub">Share of equity in each holding; above the dashed 100% line, the account is borrowing.</p>
  {legend(series)}
  <div class="chart" id="acct_held_chart"></div>
</section>
<script>addEventListener('load',()=>{{dash.barChart('acct_pick_chart',{json.dumps(d_p)},{{fmt:v=>v.toFixed(3)}});
dash.lineChart('acct_eq_chart',{json.dumps(d_eq)});dash.lineChart('acct_dd_chart',{json.dumps(d_dd)});
dash.lineChart('acct_borrow_chart',{json.dumps(d_b)});dash.areaChart('acct_held_chart',{json.dumps(d_h)});}});</script>
"""
    (SEC / "05_account.html").write_text(sec5, encoding="utf-8")

    # ---------- 00_overview ----------
    def row(name, tr, te):
        return (f"<tr><th>{name}</th>" + "".join(f"<td>{pct(x['return_per_year'])}</td><td>{pct(x['max_drawdown'])}</td><td>{x['return_per_year']/abs(x['max_drawdown']):.2f}</td>"
                                                 for x in (tr, te)) + "</tr>")
    cj_tr, cj_te = core_json["train"] if "train" in core_json else None, None
    rows = [row(f"Core {system['core']['engine']}/{system['core']['safe']}", ca["train"], ca["test"])]
    for c in sleeves_json["candidates"]:
        if c["failed_at"] is None:
            rows.append(row(f"Sleeve: {c['ticker']} {c['family'].replace('_', '-')}" + (" (in account)" if f"{c['ticker']} {c['family'].replace('_', '-')}" in names else ""), c["train"], c["test"]))
    rows.append(row("Full account (on top)", fin["on_top"]["train"], fin["on_top"]["test"]))
    rows.append(row("Full account (inside way)", fin["inside"]["train"], fin["inside"]["test"]))
    mfj = RES / "market_filter.json"
    if mfj.exists():
        mf = json.loads(mfj.read_text())
        if "test" in mf:
            rows.append(row("Market filter: account with it (" + ("passed" if mf["passed"] else "failed, not in account") + ")",
                            mf["train"]["with"], mf["test"]["with"]))
    otab = ("<table class='assets'><thead><tr><th></th><th colspan='3'>Training</th><th colspan='3'>Locked test</th></tr><tr><th style='text-align:left'>Backtest</th>"
            + "<th>Return/yr</th><th>Max DD</th><th>Return/DD</th>" * 2 + "</tr></thead><tbody>" + "".join(rows) + "</tbody></table>")
    spy = load_bars([cfg.market_ticker], cfg.data_start, cfg.test_end)[cfg.market_ticker]
    spy = spy.reindex(whole.index).ffill()
    c = cfg.cost_rate
    sp = cfg.starting_money / (1 + c) / spy["open"].iloc[1] * spy["close"]
    sp.iloc[0] = cfg.starting_money
    mdd = lambda e: float((e / e.cummax() - 1).min())
    we = whole["equity"]
    s_acc = f"full account: ${we.iloc[-1]:,.0f}, max DD {pct(mdd(we))}"
    s_spy = f"{cfg.market_ticker} bought and held: ${sp.iloc[-1]:,.0f}, max DD {pct(mdd(sp))}"
    d_o = {"x": xs, "shadeFrom": sh, "series": [{"name": s_acc, "values": we.round(0).tolist(), "color": "#0f766e"},
                                                {"name": s_spy, "values": sp.round(0).tolist(), "color": "#a16207"}]}
    import html as H
    rules_html = ""
    for ln in rules.splitlines()[2:]:
        if ln.startswith("## "):
            rules_html += f"<h3 style='margin:10px 0 4px;color:#1e3a5f;font-size:15px'>{H.escape(ln[3:])}</h3>"
        elif ln.startswith("- "):
            t = H.escape(ln[2:]).replace("**", "")
            rules_html += f"<li>{t}</li>"
        elif ln.strip():
            rules_html += f"<p style='margin:4px 0'>{H.escape(ln).replace('**', '')}</p>"
    rules_html = rules_html.replace("</p><li>", "</p><ul><li>").replace("</li><h3", "</li></ul><h3") + ("</ul>" if rules_html.endswith("</li>") else "")
    rules_html = rules_html.replace("</h3><li>", "</h3><ul style='margin:2px 0 6px 18px;padding:0'><li>")
    sec0 = f"""<section class="panel" id="overview_table">
  <h2>Overview: every backtest so far</h2>
  <p class="sub">The core, each sleeve that passed every gate, and the full account; return per drawdown = return per year / max drawdown.</p>
  {otab}
</section>
<section class="panel" id="overview_chart">
  <h2>Overview: the full account against {cfg.market_ticker}</h2>
  <p class="sub">One run from {cfg.train_start} to {cfg.test_end}, starting with ${cfg.starting_money:,.0f}; locked test shaded.</p>
  {legend(d_o['series'])}
  <div class="chart" id="overview_chart_c"></div>
</section>
<section class="panel" id="overview_rules">
  <h2>Overview: the final rules</h2>
  <p class="sub">From config/system.yaml, in plain English.</p>
  <div style="font-size:13.5px;line-height:1.45;max-width:1100px">{rules_html}</div>
</section>
<script>addEventListener('load',()=>dash.lineChart('overview_chart_c',{json.dumps(d_o)}));</script>
"""
    f0 = SEC / "00_overview.html"
    old = f0.read_text(encoding="utf-8") if f0.exists() else ""
    if "<!-- live:start -->" in old:                      # keep the bot's live block (Prompt 8)
        a, b = old.index("<!-- live:start -->"), old.index("<!-- live:end -->") + len("<!-- live:end -->")
        sec0 = old[a:b] + "\n" + sec0
    f0.write_text(sec0, encoding="utf-8")
    return {"spy_end": float(sp.iloc[-1]), "spy_dd": mdd(sp), "acc_end": float(we.iloc[-1]), "acc_dd": mdd(we)}


if __name__ == "__main__":
    print(main())
