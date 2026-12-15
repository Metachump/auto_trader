"""reports/filter.md and dashboard/sections/05b_filter.html from results/market_filter.json and
results/market_filter_daily.csv (the saved training and locked-test runs; nothing is re-judged and
the locked test is not run again). The per-hold table re-reads the signal and the bars (no account run).

Run:  .venv/bin/python -m src.market_filter_report
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import account as A
from . import settings as S
from . import signals
from .data import load_bars
from .market import filter_inputs
from .market_filter_test import FILTER, NAME

ROOT = S.ROOT
RES = ROOT / "results"
SHORT = "VIX above 1-yr median + breadth > 50% -> core in GLD 5 days"
pct = lambda x, d=1: f"{x*100:.{d}f}%"
P = ("vix_days", "breadth_above", "line_bars", "hold_days")


def holds(system, cfg):
    """One row per filter start: signal close, the days the core held gold, what it would have held."""
    fb = A._bars_for({**system, "market_filter": FILTER}, cfg.test_end)
    idx = next(iter(fb.values())).index
    fin = filter_inputs(idx)
    sig = signals.market_filter(fin, **{k: FILTER[k] for k in P})
    core = system["core"]
    w = signals.trend_switch(fb, core["engine"], core["safe"], int(core.get("line_days", 200)))
    eng_on = w[core["engine"]].to_numpy() > 0
    O = {t: fb[t]["open"].to_numpy(float) for t in (core["engine"], FILTER["hold"])}
    gold = sig["gold"].to_numpy() > 0
    held = np.r_[False, gold[:-1]]                     # the core holds gold at the open after a gold close
    rows = []
    for s in np.flatnonzero(sig["start"].to_numpy() > 0):
        e = s
        while e + 1 < len(gold) and gold[e + 1] and not sig["start"].iloc[e + 1]:
            e += 1
        d0, d1 = s + 1, min(e + 1, len(idx) - 1)       # held from open d0 through the day d1
        nxt = min(d1 + 1, len(idx) - 1)                # back to normal at this open
        would = [core["engine"] if eng_on[d - 1] else core["safe"] for d in range(d0, d1 + 1)]
        n_eng = sum(x == core["engine"] for x in would)
        r_eng = O[core["engine"]][nxt] / O[core["engine"]][d0] - 1
        r_gld = O[FILTER["hold"]][nxt] / O[FILTER["hold"]][d0] - 1
        f0 = idx[d0]
        win = ("train" if pd.Timestamp(cfg.train_start) <= f0 <= pd.Timestamp(cfg.train_end) else
               "test" if pd.Timestamp(cfg.test_start) <= f0 <= pd.Timestamp(cfg.test_end) else None)
        if win is None:
            continue                                   # before training: the account isn't running yet
        rows.append({"window": win, "signal_close": idx[s].date(), "first_day": idx[d0].date(), "last_day": idx[d1].date(),
                     "days": d1 - d0 + 1, "vix": sig["vix"].iloc[s], "vix_median": sig["vix_median"].iloc[s],
                     "breadth": sig["breadth"].iloc[s], "core_would_hold_engine_days": n_eng,
                     "engine_ret": r_eng, "gold_ret": r_gld, "changed": n_eng > 0})
    return pd.DataFrame(rows), sig, held, idx


def main():
    cfg = S.load()
    o = json.loads((RES / "market_filter.json").read_text())
    system = A.load_system()
    tr, te = o["train"], o["test"]
    H, sig, held, idx = holds(system, cfg)
    t0, t1 = pd.Timestamp(cfg.train_start), pd.Timestamp(cfg.train_end)
    s0, s1 = pd.Timestamp(cfg.test_start), pd.Timestamp(cfg.test_end)
    held_s = pd.Series(held, index=idx)
    on_s = sig["on"] > 0
    days_tr, days_te = int(held_s[t0:t1].sum()), int(held_s[s0:s1].sum())
    cond_tr, cond_te = int(on_s[t0:t1].sum()), int(on_s[s0:s1].sum())
    n_tr, n_te = int(held_s[t0:t1].size), int(held_s[s0:s1].size)
    Htr, Hte = H[H.window == "train"], H[H.window == "test"]
    eng = system["core"]["engine"]; hold_t = FILTER["hold"]
    passed = bool(o["passed"])
    fp = (f"FINGERPRINT P5b: rule={SHORT}, days on in training={days_tr}, train return per DD="
          f"{tr['with']['return_per_drawdown']:.3f} vs {tr['without']['return_per_drawdown']:.3f}, "
          f"test return/yr={te['with']['return_per_year']*100:.2f}%, test max DD={te['with']['max_drawdown']*100:.2f}%, "
          f"passed={'yes' if passed else 'no'}")

    R = ["# Market filter: VIX and breadth", "",
         f"Result: **{'passed' if passed else 'failed'}**" + ("" if passed else " at the locked test (max drawdown deeper than the account without it)")
         + ". config/system.yaml is unchanged.", "", fp, "",
         "## The exact rule", "",
         f"- **VIX**: FRED's VIXCLS daily close (https://fred.stlouisfed.org/graph/fredgraph.csv?id=VIXCLS; the prompt's link read "
         "`id=VIXCLSVIX`, taken as VIXCLS). Saved to data/vix.csv on 2026-12-15 (1990-01-02 to 2026-12-14). Days FRED leaves blank "
         "carry the last value forward. VIX is **high** at a close when it is above the median of the VIX closes in the "
         f"{FILTER['vix_days']} calendar days before that close (that close not counted).",
         f"- **Breadth**: the share of S&P 500 stocks closing above their own {FILTER['line_bars']}-day simple moving average, out of the "
         "stocks that have a full line that day. The list is the 482 stocks in data/stocks.parquet (today's S&P 500, so survivorship bias).",
         f"- **On**: VIX is high and breadth is over {FILTER['breadth_above']*100:.0f}%.",
         f"- **Start**: a close where the condition is on and it was off at the close before, while no hold is running.",
         f"- **Hold**: from the next open the core holds {hold_t} instead of what the trend switch says, for {FILTER['hold_days']} trading days. "
         "Then it goes back to normal trading at the next open. A new start needs the condition to go off and on again after the hold.",
         "- Sleeves trade as usual. Decided at a close, traded at the next open. Cost 0.05% per buy and sell. Same account code "
         "(src/account.py, `market_filter` setting) and the account in config/system.yaml.",
         f"- Signal: `signals.market_filter`. Look-ahead guard: {o['guard']['status']}, {o['guard']['days_checked']} random days checked, "
         f"{o['guard']['days_differ']} differ (code hash {o['guard']['code_hash']}).",
         "- Pass test: training return per drawdown improves on the account without it, and the locked test (run once) makes money "
         "with a max drawdown no deeper than the account's without it on the same test.", "",
         "## Days it was on", "",
         f"| Window | Trading days | Condition on (closes) | Filter starts | Days the core held {hold_t} because of it | Starts that changed the core |",
         "|---|---|---|---|---|---|",
         f"| Training | {n_tr} | {cond_tr} | {len(Htr)} | {days_tr} | {int(Htr.changed.sum())} |",
         f"| Locked test | {n_te} | {cond_te} | {len(Hte)} | {days_te} | {int(Hte.changed.sum())} |", "",
         f"A start 'changed the core' when the trend switch would have held {eng} on at least one of the hold days (otherwise the core "
         f"was in {hold_t} anyway). Returns are open to open over the hold, from the first held open to the open where normal trading resumed.", ""]
    for win, h in (("Training", Htr), ("Locked test", Hte)):
        R += [f"### {win}", "", f"| Signal close | Held {hold_t} from | to | Days | VIX | VIX 1-yr median | Breadth | Days trend said {eng} | {eng} over hold | {hold_t} over hold |",
              "|---|---|---|---|---|---|---|---|---|---|"]
        for r in h.itertuples():
            R.append(f"| {r.signal_close} | {r.first_day} | {r.last_day} | {r.days} | {r.vix:.2f} | {r.vix_median:.2f} | {pct(r.breadth)} | "
                     f"{r.core_would_hold_engine_days} | {pct(r.engine_ret, 2)} | {pct(r.gold_ret, 2)} |")
        ch = h[h.changed]
        R += ["", f"Starts that changed the core: {len(ch)}. Over those holds {eng} averaged {pct(ch.engine_ret.mean(), 2)} and "
              f"{hold_t} {pct(ch.gold_ret.mean(), 2)}; {hold_t} beat {eng} in {int((ch.gold_ret > ch.engine_ret).sum())} of {len(ch)}." if len(ch) else "", ""]
    keys = [("start_equity", "Start equity", "$"), ("end_equity", "End equity", "$"), ("total_return", "Total return", "%"),
            ("return_per_year", "Return/yr", "%"), ("max_drawdown", "Max drawdown", "%"), ("return_per_drawdown", "Return per drawdown", "x"),
            ("sharpe", "Sharpe", "x"), ("sleeve_trades", "Sleeve trades", "n"), ("core_switches", "Core switches", "n"),
            ("trades_per_year", "Trades/yr", "x1"), ("most_borrowed", "Most borrowed", "%"), ("avg_borrowed", "Average borrowed", "%"),
            ("max_gross", "Most held (x equity)", "x"), ("interest_paid", "Interest paid", "$"), ("costs_paid", "Costs paid", "$")]
    f = lambda v, k: (f"${v:,.0f}" if k == "$" else pct(v, 2) if k == "%" else f"{v:.1f}" if k == "x1" else f"{int(v)}" if k == "n" else f"{v:.3f}")
    R += ["## Every number", "", "| | Training without | Training with | Locked test without | Locked test with |", "|---|---|---|---|---|"]
    for k, lab, kind in keys:
        R.append(f"| {lab} | " + " | ".join(f(b[w][k], kind) for b in (tr, te) for w in ("without", "with")) + " |")
    R += [f"| Window | {cfg.train_start} to {cfg.train_end} | | {cfg.test_start} to {cfg.test_end} | |", "",
          "Each window's money starts at the close before its first day and is valued at its last close. The last training hold "
          f"(signal 2024-12-26) runs into the first days of the locked test; the test run sees the same signal, so it starts in {hold_t} too.", "",
          "## The checks", "",
          f"1. Training return per drawdown: {tr['with']['return_per_drawdown']:.3f} with vs {tr['without']['return_per_drawdown']:.3f} without "
          f"-> **{'pass' if tr['pass'] else 'fail'}**.",
          f"2. Locked test, run once ({cfg.test_start} to {cfg.test_end}): total return {pct(te['with']['total_return'], 2)} -> "
          f"{'pass' if te['with']['total_return'] > 0 else 'fail'}; max drawdown {pct(te['with']['max_drawdown'], 2)} vs "
          f"{pct(te['without']['max_drawdown'], 2)} without it -> "
          f"{'pass' if te['with']['max_drawdown'] >= te['without']['max_drawdown'] else 'fail'} "
          f"({(te['with']['max_drawdown'] - te['without']['max_drawdown'])*100:+.2f} points). Overall **{'pass' if te['pass'] else 'fail'}**.", "",
          "Confirmed with Brennan on 2026-12-15: the drawdown check compares against the account without the filter on the same "
          "locked test. The locked test has been used for this filter; a changed version is a new idea and goes through the full test process.", "",
          "Logged in results/ideas_log.csv (P5b rows) and results/locked_test_log.json. Daily equity, VIX, median, breadth, on and gold "
          "flags: results/market_filter_daily.csv."]
    (ROOT / "reports" / "filter.md").write_text("\n".join(R) + "\n", encoding="utf-8")
    H.to_csv(RES / "market_filter_holds.csv", index=False)

    # ---------- dashboard 05b_filter ----------
    spy = load_bars([cfg.market_ticker], cfg.data_start, cfg.test_end)[cfg.market_ticker]["close"]
    win_idx = idx[(idx >= t0) & (idx <= s1)]
    spy = spy.reindex(win_idx).ffill()
    hd = held_s.reindex(win_idx).fillna(False).to_numpy()
    bands, i = [], 0
    while i < len(hd):
        if hd[i]:
            j = i
            while j + 1 < len(hd) and hd[j + 1]:
                j += 1
            bands.append([i, j]); i = j + 1
        else:
            i += 1
    ks = {str(r.first_day): r for r in H.itertuples()}
    tips = []
    cur = None
    for k, t in enumerate(win_idx):
        if str(t.date()) in ks:
            cur = ks[str(t.date())]
        tips.append(f"filter: core in {hold_t} (signal {cur.signal_close}, VIX {cur.vix:.1f} vs median {cur.vix_median:.1f}, breadth {cur.breadth*100:.0f}%)"
                    if hd[k] and cur is not None else "")
    d_spy = {"x": [str(t.date()) for t in win_idx], "bands": bands, "shadeFrom": int(win_idx.searchsorted(s0)), "tips": tips,
             "series": [{"name": f"{cfg.market_ticker} close", "values": spy.round(2).tolist(), "color": "#1e3a5f"}]}
    d = pd.read_csv(RES / "market_filter_daily.csv", index_col=0, parse_dates=True)

    def eq(win):
        x = d[d.window == win]
        mdd = lambda e: float((e / e.cummax() - 1).min())
        return {"x": [str(t.date()) for t in x.index],
                "bands": [], "tips": [f"filter: core in {hold_t}" if g > 0 else "" for g in x["gold"].shift(1).fillna(0)],
                "series": [{"name": f"with filter: ${x['with'].iloc[-1]:,.0f}, max DD {pct(mdd(x['with']))}", "values": x["with"].round(0).tolist(), "color": "#0f766e"},
                           {"name": f"without: ${x['without'].iloc[-1]:,.0f}, max DD {pct(mdd(x['without']))}", "values": x["without"].round(0).tolist(), "color": "#1e3a5f"}]}
    d_tr, d_te = eq("train"), eq("test")
    for dd_ in (d_tr, d_te):
        g = [t != "" for t in dd_["tips"]]; i = 0
        while i < len(g):
            if g[i]:
                j = i
                while j + 1 < len(g) and g[j + 1]:
                    j += 1
                dd_["bands"].append([i, j]); i = j + 1
            else:
                i += 1
    verdict = "failed: deeper drawdown than without it" if not passed else "passed"
    sec = f"""<section class="panel" id="filt_spy">
  <h2>Filter: {cfg.market_ticker} with the filter's days shaded</h2>
  <p class="sub">Teal bands: days the core held {hold_t} because VIX was above its 1-year median and breadth over 50%; bronze = locked test.</p>
  <div class="chart" id="filt_spy_chart"></div>
</section>
<section class="panel" id="filt_train">
  <h2>Filter: account with and without it, training</h2>
  <p class="sub">Return per drawdown {tr['with']['return_per_drawdown']:.2f} with vs {tr['without']['return_per_drawdown']:.2f} without; {days_tr} days in {hold_t}, shaded.</p>
  <div class="chart" id="filt_train_chart"></div>
</section>
<section class="panel" id="filt_test">
  <h2>Filter: account with and without it, locked test</h2>
  <p class="sub">Run once. Max DD {pct(te['with']['max_drawdown'], 2)} with vs {pct(te['without']['max_drawdown'], 2)} without; {verdict}.</p>
  <div class="chart" id="filt_test_chart"></div>
</section>
<script>addEventListener('load',()=>{{dash.lineChart('filt_spy_chart',{json.dumps(d_spy)});dash.lineChart('filt_train_chart',{json.dumps(d_tr)});dash.lineChart('filt_test_chart',{json.dumps(d_te)});}});</script>
"""
    (ROOT / "dashboard" / "sections" / "05b_filter.html").write_text(sec, encoding="utf-8")
    print(fp)


if __name__ == "__main__":
    main()
