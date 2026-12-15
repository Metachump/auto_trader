"""reports/screener.md and dashboard/sections/04c_screener.html from results/screener.json.
Training is re-simulated (cheap, same code); the locked test is only shown if it was run."""
from __future__ import annotations

import json

import pandas as pd

from . import gates as G
from . import settings as S
from .screener import STEPS, simulate
from .stocks import load_stocks

ROOT = S.ROOT
RES = ROOT / "results"
pct = lambda x, d=1: "n/a" if x is None else f"{x*100:.{d}f}%"


def main():
    o = json.loads((RES / "screener.json").read_text())
    cfg = S.load(); gs = G.GateSettings.from_settings(cfg)
    c, r, lst = o["candidate"], o["rule"], o["list"]
    t = c["train"]
    allb = load_stocks()
    train_b = {k: df[df.index <= pd.Timestamp(gs.train_end)] for k, df in allb.items()}
    base = simulate(train_b, None, gs.train_start, gs.train_end)
    test = None
    if "test" in c:
        test = simulate(allb, None, gs.test_start, gs.test_end)
    stage = "passed every gate" if o["passed"] else f"stopped at {c['failed_at']}"
    fd = c["fits_detail"]
    M = ["# Screener sleeve: S&P 500 dip under its 20-day average", "",
         "> **Survivorship warning.** The list is today's S&P 500, not the list as it stood on each past day. Stocks that "
         "dropped out of the index (often after falling hard) are missing, and stocks that joined because they rose are "
         "included from the start, so any test on this list looks better than real life would have.", "",
         f"Result: **{stage}**. Nothing here changes config/system.yaml.", "",
         "## The exact rule", "",
         f"- List: {lst['list_name']}, from {lst['source']}, pulled {lst['pulled_on']}: {lst['listed']} listed, "
         f"{lst['kept']} kept. A stock with any missing or bad bar from {cfg.data_start} to {cfg.test_end} is left out whole "
         f"({len(o['left_out'])} left out, listed at the bottom).",
         f"- Entry: a close at least {r['dip_pct']*100:.0f}% under its {r['avg_bars']}-day simple moving average, while the close "
         f"is above its {r['line_bars']}-day line and above the close {r['up_bars']} trading days earlier. Buy at the next open.",
         f"- Size: one sleeve slot (its own ${cfg.starting_money:,.0f}) split into {r['parts']} equal parts; each buy is 1/{r['parts']} "
         f"of the slot's value at the prior close, or the cash left if less. At most {r['parts']} stocks; a held stock isn't bought again. "
         "When more pass than there's room for, it takes the ones furthest under their average.",
         f"- Exit: broker stops from the entry day. A trailing stop {r['trail_pct']*100:.0f}% below the highest price since entry "
         "(the entry open, then each day's high, which moves the stop from the next day on). A break-even stop at the purchase "
         "price, switched on after the first close above it. The higher of the two is in force; a stop fills at the stop price, "
         "or at the open if the stock opens below it.",
         f"- Costs {cfg.cost_rate*100:.2f}% per buy and per sell. Positions still open at a window's last close are sold there.",
         f"- Neighbors (one number at a time): " + ", ".join(f"{k} {a} / {b}" for k, (a, b) in STEPS.items()) + ".",
         f"- Gates: src/gates.py. Enough trades: at least {gs.min_trades_screener}. Profit factor at least {gs.min_profit_factor}. "
         f"Locked test: profitable and max drawdown no deeper than {gs.test_max_dd_multiple:g}x training.",
         f"- Fits: the rule buys dips, so it needs SNAPS BACK. For a list, the label's event study (src/labels.py) is pooled over "
         "every stock on training: it fits if the pooled events reach the label's minimum and the event-weighted edge is above zero.", "",
         f"Look-ahead guard on the stock list: {o['guard']}.", "",
         "## Funnel", "", "| After gate | Left | Detail |", "|---|---|---|"]
    det = {"fits": f"{fd['events']:,} pooled events, edge {fd['edge']*100:+.2f}%; {fd['stocks_labeled']} of {fd['stocks']} stocks snap back on their own",
           "profitable": f"training total {pct(t['total_return'])}", "trades": f"{t['trades']} trades (needs {c['trades_needed']})",
           "pf": f"profit factor {t['profit_factor']:.2f}"}
    for f in o["funnel"]:
        reached = f["gate"] == "candidates" or f["gate"] in c["gates"]
        M.append(f"| {f['gate']} | {f['left']} | {det.get(f['gate'], '') if reached else 'not reached'} |")
    M += ["", "## Training numbers (shown even though it stopped)", "",
          f"| Total | Per year | Max drawdown | Trades | Win rate | Profit factor | Avg hold (days) | Avg stocks held |",
          "|---|---|---|---|---|---|---|---|",
          f"| {pct(t['total_return'])} | {pct(t['return_per_year'])} | {pct(t['max_drawdown'])} | {t['trades']} | {pct(t['win_rate'])} | "
          f"{t['profit_factor']:.2f} | {t['avg_hold_days']:.1f} | {t['avg_held']:.1f} |", "",
          "Exits: " + ", ".join(f"{k} {v}" for k, v in t["stops"].items()) + ".", "",
          "Gates 2 to 4 would have passed on these numbers, but gates run in order and a candidate stops at the first one it fails, "
          "so the neighbors and the locked test were not run." if c["failed_at"] == "fits" else "", "",
          "## Account check", "",
          ("Not run: the screener didn't pass the gates, so there's nothing to add to the account (and src/account.py from Prompt 5 "
           "isn't built yet)." if not o["passed"] else "See dashboard."), "",
          "## Left out of the list", ""]
    M += [f"- {k}: {v}" for k, v in o["left_out"].items()]
    (ROOT / "reports" / "screener.md").write_text("\n".join(M) + "\n", encoding="utf-8")

    # dashboard
    held = base["held"] if test is None else pd.concat([base["held"], test["held"].iloc[1:]])
    eq = base["equity"] if test is None else pd.concat([base["equity"], test["equity"].iloc[1:] / test["equity"].iloc[0] * base["equity"].iloc[-1]])
    d_h = {"x": [str(i.date()) for i in held.index], "series": [{"name": "stocks held", "values": [len(h) for h in held]}],
           "tips": [", ".join(h) or "none" for h in held]}
    d_e = {"x": [str(i.date()) for i in eq.index], "series": [{"name": "screener (own $100,000)", "values": [round(v, 2) for v in eq]}]}
    if test is not None:
        d_h["shadeFrom"] = d_e["shadeFrom"] = int(eq.index.searchsorted(pd.Timestamp(gs.test_start)))
    core = pd.read_csv(RES / "core_daily.csv", index_col=0, parse_dates=True)
    core = core[core.window == "train"]["equity"]
    d_a = {"x": [str(i.date()) for i in core.index], "series": [{"name": "account without it (core QQQ/GLD)", "values": [round(v, 2) for v in core]}]}
    eq_sub = ("Training only: it stopped at the fits gate, so the locked test was never run."
              if test is None else "Training, then the locked test (shaded).")
    acc_sub = ("Only the account without it: the screener didn't pass, so it isn't added (src/account.py from Prompt 5 isn't built yet)."
               if not o["passed"] else "Account with and without the screener, training.")
    fun = o["funnel"]
    d_f = {"labels": [f["gate"] for f in fun], "values": [f["left"] for f in fun],
           "tips": [f"<b>{f['gate']}</b><br>{det.get(f['gate'], '')}" for f in fun]}
    sec = f"""<section class="panel" id="scr_held">
  <h2>Screener: stocks it held over time</h2>
  <p class="sub">S&amp;P 500 dip under its 20-day average; today's list of {lst['kept']} stocks, so it looks better than real life. Hover for the names. Result: {stage}.</p>
  <div class="chart" id="scr_held_chart"></div>
</section>
<section class="panel" id="scr_eq">
  <h2>Screener: equity</h2>
  <p class="sub">{eq_sub} Own $100,000.</p>
  <div class="chart" id="scr_eq_chart"></div>
</section>
<section class="panel" id="scr_acct">
  <h2>Screener: the account with and without it</h2>
  <p class="sub">{acc_sub}</p>
  <div class="chart" id="scr_acct_chart"></div>
</section>
<script>addEventListener('load',()=>{{dash.lineChart('scr_held_chart',{json.dumps(d_h)});dash.lineChart('scr_eq_chart',{json.dumps(d_e)});dash.lineChart('scr_acct_chart',{json.dumps(d_a)});}});</script>
"""
    (ROOT / "dashboard" / "sections" / "04c_screener.html").write_text(sec, encoding="utf-8")


if __name__ == "__main__":
    main()
