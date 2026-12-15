"""reports/market_filter.md and dashboard/sections/06_market_filter.html from results/market_filter.json.
The chart is one run from training start to test end (display only: pass/fail comes from the
separate training and locked-test runs in src/market_filter_test.py)."""
from __future__ import annotations

import json

import pandas as pd

from . import account as A
from . import settings as S
from .market import filter_inputs
from .market_filter_test import FILTER, NAME

ROOT = S.ROOT
RES = ROOT / "results"
pct = lambda x, d=1: f"{x*100:.{d}f}%"


def main():
    cfg = S.load()
    o = json.loads((RES / "market_filter.json").read_text())
    system = A.load_system()
    fb = A._bars_for({**system, "market_filter": FILTER}, cfg.test_end)
    idx = next(iter(fb.values())).index
    fin = filter_inputs(idx)
    w0 = A.run(system, cfg.train_start, cfg.test_end, bars=fb, market_filter=False).equity
    w1 = A.run(system, cfg.train_start, cfg.test_end, bars=fb, market_filter=FILTER, filter_inputs=fin).equity
    d = pd.read_csv(RES / "market_filter_daily.csv", index_col=0, parse_dates=True)
    gold = d[~d.index.duplicated(keep="last")]["gold"].reindex(w0.index).fillna(0)
    tr, te = o["train"], o.get("test")
    R = [f"# Market filter: VIX and breadth", "",
         f"Result: **{'passed' if o['passed'] else 'failed'}**"
         + ("" if o["passed"] else (" at the locked test" if te else " on training")) + ". config/system.yaml is unchanged.", "",
         "## The exact rule", "",
         f"- VIX: FRED's VIXCLS close (https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS). High when that close is above the "
         f"median of the VIX closes in the {FILTER['vix_days']} calendar days before it (not counting that day). Blank FRED days carry the last value forward.",
         f"- Breadth: the share of S&P 500 stocks (the 482 in data/stocks.parquet) closing above their own {FILTER['line_bars']}-day line, "
         f"out of the stocks that have a line that day.",
         f"- The filter starts on a close where VIX is high and breadth is over {FILTER['breadth_above']*100:.0f}% after a close where that "
         f"wasn't true. From the next open the core holds {FILTER['hold']} for {FILTER['hold_days']} days, then goes back to normal trading "
         "(the trend switch). A new start needs the condition to turn on again after the hold. The sleeves are left alone.",
         f"- Decided at a close, traded at the next open, {cfg.cost_rate*100:.2f}% per buy and sell, same account code (src/account.py).",
         f"- Look-ahead guard: {o['guard']['status']}, {o['guard']['days_checked']} days checked, {o['guard']['days_differ']} differ.",
         "- Survivorship: breadth uses today's S&P 500 list, not the list on each past day.", "",
         "## Results", "", "| Window | Account | Return/yr | Max DD | Return/DD | Total return | Trades/yr |", "|---|---|---|---|---|---|---|"]
    for win, blk in (("Training", tr), ("Locked test", te)):
        if not blk:
            continue
        for lab, k in (("without filter", "without"), ("with filter", "with")):
            r = blk[k]
            R.append(f"| {win} | {lab} | {pct(r['return_per_year'])} | {pct(r['max_drawdown'])} | {r['return_per_drawdown']:.2f} | "
                     f"{pct(r['total_return'])} | {r['trades_per_year']:.1f} |")
    R += ["", "## The checks", "",
          f"1. Training return per drawdown improves: {tr['with']['return_per_drawdown']:.3f} vs {tr['without']['return_per_drawdown']:.3f} "
          f"-> **{'pass' if tr['pass'] else 'fail'}**. The filter started {tr['filter_starts']} times ({tr['gold_days']} days in gold); "
          f"the condition was on for {tr['on_days']} of {tr['days']} training closes."]
    if te:
        ok_ret = te["with"]["total_return"] > 0
        ok_dd = te["with"]["max_drawdown"] >= te["without"]["max_drawdown"]
        R.append(f"2. Locked test, run once: made money {pct(te['with']['total_return'])} -> {'pass' if ok_ret else 'fail'}; max drawdown "
                 f"{pct(te['with']['max_drawdown'], 2)} vs {pct(te['without']['max_drawdown'], 2)} without it -> {'pass' if ok_dd else 'fail'}. "
                 f"Overall **{'pass' if te['pass'] else 'fail'}**. It started {te['filter_starts']} times ({te['gold_days']} days in gold).")
        R += ["", "The filter earned more on the locked test but its drawdown went deeper than the account's without it, so it fails "
              "the rule as written. The locked test has now been used for this filter; changing the filter and testing it again would "
              "need the full test process and counts as a new idea." if not te["pass"] else ""]
    R += ["", "Logged in results/ideas_log.csv (prompt P6). Locked test in results/locked_test_log.json."]
    (ROOT / "reports" / "market_filter.md").write_text("\n".join(R) + "\n", encoding="utf-8")

    xs = [str(t.date()) for t in w0.index]
    sh = int(w0.index.searchsorted(pd.Timestamp(cfg.test_start)))
    mdd = lambda e: float((e / e.cummax() - 1).min())
    tips = ["filter: core in gold" if g > 0 else "" for g in gold]
    d_eq = {"x": xs, "shadeFrom": sh, "tips": tips, "series": [
        {"name": f"with filter: ${w1.iloc[-1]:,.0f}, max DD {pct(mdd(w1))}", "values": w1.round(0).tolist(), "color": "#0f766e"},
        {"name": f"without: ${w0.iloc[-1]:,.0f}, max DD {pct(mdd(w0))}", "values": w0.round(0).tolist(), "color": "#1e3a5f"}]}
    d_dd = {"x": xs, "shadeFrom": sh, "shadeLabel": " ", "series": [
        {"name": "with filter DD %", "values": ((w1 / w1.cummax() - 1) * 100).round(2).tolist(), "color": "#0f766e"},
        {"name": "without DD %", "values": ((w0 / w0.cummax() - 1) * 100).round(2).tolist(), "color": "#1e3a5f"}]}
    rows = ""
    for win, blk in (("Training", tr), ("Locked test", te)):
        if not blk:
            continue
        for lab, k in (("without filter", "without"), ("with filter", "with")):
            r = blk[k]
            rows += (f"<tr><th>{win}, {lab}</th><td>{pct(r['return_per_year'])}</td><td>{pct(r['max_drawdown'])}</td>"
                     f"<td>{r['return_per_drawdown']:.2f}</td><td>{pct(r['total_return'])}</td><td>{r['trades_per_year']:.1f}</td></tr>")
    verdict = "passed" if o["passed"] else ("failed the locked test: deeper drawdown than without it" if te else "failed on training")
    tab = ("<table class='assets'><thead><tr><th style='text-align:left'>Window, account</th><th>Return/yr</th><th>Max DD</th>"
           "<th>Return/DD</th><th>Total return</th><th>Trades/yr</th></tr></thead><tbody>" + rows + "</tbody></table>")
    sec = f"""<section class="panel" id="mf_eq">
  <h2>Market filter: the account with and without it</h2>
  <p class="sub">VIX above its 1-year median and breadth over 50% sends the core to gold for 5 days; one run, test shaded; hover shows gold days.</p>
  <div class="chart" id="mf_eq_chart"></div>
</section>
<section class="panel" id="mf_dd">
  <h2>Market filter: drawdowns</h2>
  <p class="sub">How far each account sat below its high, in %. Same run as above.</p>
  <div class="chart" id="mf_dd_chart"></div>
</section>
<section class="panel" id="mf_tab">
  <h2>Market filter: result</h2>
  <p class="sub">Separate training and locked-test runs; {verdict}. config/system.yaml unchanged.</p>
  {tab}
</section>
<script>addEventListener('load',()=>{{dash.lineChart('mf_eq_chart',{json.dumps(d_eq)});dash.lineChart('mf_dd_chart',{json.dumps(d_dd)});}});</script>
"""
    (ROOT / "dashboard" / "sections" / "06_market_filter.html").write_text(sec, encoding="utf-8")


if __name__ == "__main__":
    main()
