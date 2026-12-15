"""Engine candidates: how often the 200-day trend switch trades each one, and how much each
trades on the market. Training window only. Descriptive analysis, not a rule pick.

Run:  .venv/bin/python -m src.engine_activity
Writes results/engine_activity.csv, reports/engine_activity.md, dashboard/sections/02b_engine_activity.html
"""
from __future__ import annotations

import json
from datetime import timedelta

import numpy as np
import pandas as pd

from . import labels as L
from . import settings as S

ROOT = S.ROOT
LINE = 200


def load_volume(tickers, first, last) -> tuple[pd.DataFrame, pd.DataFrame]:
    f = ROOT / "data" / f"volume_{first}_{last}.csv"
    g = ROOT / "data" / f"closes_raw_{first}_{last}.csv"
    if f.exists() and g.exists():
        v = pd.read_csv(f, index_col=0, parse_dates=True); c = pd.read_csv(g, index_col=0, parse_dates=True)
        if set(tickers) <= set(v.columns):
            return v[tickers], c[tickers]
    import yfinance as yf
    raw = yf.download(list(tickers), start=str(first), end=str(last + timedelta(days=1)),
                      auto_adjust=False, progress=False)
    v, c = raw["Volume"][list(tickers)], raw["Close"][list(tickers)]   # unadjusted close x volume = dollars traded
    v.index = c.index = pd.to_datetime(v.index).tz_localize(None)
    v, c = v[v.index <= pd.Timestamp(last)], c[c.index <= pd.Timestamp(last)]
    v.to_csv(f); c.to_csv(g)
    return v, c


def main():
    cfg = S.load()
    t0, t1 = pd.Timestamp(cfg.train_start), pd.Timestamp(cfg.train_end)
    eng = list(cfg.engine_candidates)
    from .data import load_closes
    closes = load_closes(sorted(set(eng) | set(cfg.study_tickers)), cfg.data_start, cfg.train_end)
    vol, rawc = load_volume(eng, cfg.data_start, cfg.train_end)
    rows = []
    for t in eng:
        c = closes[t].dropna()
        up = L.uptrend(c, L.LabelSettings(line_bars=LINE))   # NaN until the line exists
        w = up[(up.index >= t0) & (up.index <= t1)].dropna().astype(bool)
        years_w = (w.index[-1] - w.index[0]).days / 365.25 if len(w) else np.nan
        sw = int((w != w.shift()).iloc[1:].sum())       # changes after the first position
        into_engine = int(((w) & (~w.shift(fill_value=w.iloc[0]))).sum())
        vw = vol[t][(vol.index >= t0) & (vol.index <= t1)].dropna()
        dv = (vol[t] * rawc[t])[(vol.index >= t0) & (vol.index <= t1)].dropna()
        days_year = len(vw) / ((vw.index[-1] - vw.index[0]).days / 365.25)
        rows.append({
            "ticker": t, "line_from": str(w.index[0].date()) if len(w) else None,
            "years_measured": round(years_w, 2),
            "switches": sw, "switches_per_year": sw / years_w,
            "round_trips_per_year": into_engine / years_w,
            "avg_days_per_hold": len(w) / (sw + 1),
            "share_in_engine": float(w.mean()),
            "avg_daily_shares": float(vw.mean()),
            "avg_daily_dollars": float(dv.mean()),
            "dollars_per_year": float(dv.mean() * days_year),
            "shares_per_year": float(vw.mean() * days_year),
        })
    df = pd.DataFrame(rows)
    spy = df.loc[df.ticker == cfg.market_ticker, "dollars_per_year"].iloc[0]
    df["dollar_volume_vs_spy"] = df["dollars_per_year"] / spy
    df["dollar_volume_rank"] = df["dollars_per_year"].rank(ascending=False).astype(int)
    df = df.sort_values("switches_per_year", ascending=False)
    (ROOT / "results").mkdir(exist_ok=True)
    df.to_csv(ROOT / "results" / "engine_activity.csv", index=False)
    write_report(df, cfg)
    write_section(df, cfg)
    return df


def _money(x):
    for u, d in (("T", 1e12), ("B", 1e9), ("M", 1e6), ("K", 1e3)):
        if abs(x) >= d:
            return f"${x/d:,.1f}{u}"
    return f"${x:,.0f}"


def write_report(df, cfg):
    lines = ["# Engine candidates: trades per year and trading volume", "",
             f"Training window only ({cfg.train_start} to {cfg.train_end}). Descriptive analysis, not a rule pick.",
             "",
             "Switches per year: how often the 200-day trend switch would change between the engine and the safe asset "
             "(the first buy isn't a switch); it depends only on the engine crossing its line, not on which safe asset is used. "
             "Round trips per year: times it moves into the engine. Dollar volume: unadjusted close x shares traded on the market.",
             "",
             "| Ticker | Line from | Switches/yr | Round trips/yr | Avg days per hold | Time in engine | Avg daily shares | Avg daily $ | $ per year | $ vol vs SPY |",
             "|---|---|---|---|---|---|---|---|---|---|"]
    for _, r in df.iterrows():
        lines.append(f"| {r.ticker} | {r.line_from} | {r.switches_per_year:.1f} | {r.round_trips_per_year:.1f} | {r.avg_days_per_hold:.0f} | "
                     f"{r.share_in_engine*100:.0f}% | {r.avg_daily_shares/1e6:,.1f}M | {_money(r.avg_daily_dollars)} | "
                     f"{_money(r.dollars_per_year)} | {r.dollar_volume_vs_spy*100:.2f}% |")
    (ROOT / "reports" / "engine_activity.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_section(df, cfg):
    a = df.sort_values("switches_per_year", ascending=False)
    b = df.sort_values("dollars_per_year", ascending=False)
    d1 = {"labels": a.ticker.tolist(), "values": [round(x, 2) for x in a.switches_per_year],
          "tips": [f"<b>{r.ticker}</b><br>{r.switches_per_year:.1f} switches a year ({r.switches} in {r.years_measured:.1f} yrs)"
                   f"<br>{r.round_trips_per_year:.1f} round trips a year<br>{r.avg_days_per_hold:.0f} days per hold on average"
                   f"<br>in the engine {r.share_in_engine*100:.0f}% of the time" for r in a.itertuples()]}
    d2 = {"labels": b.ticker.tolist(), "values": [r.dollar_volume_vs_spy * 100 for r in b.itertuples()],
          "tips": [f"<b>{r.ticker}</b><br>{_money(r.dollars_per_year)} traded a year<br>{_money(r.avg_daily_dollars)} a day"
                   f"<br>{r.avg_daily_shares/1e6:,.1f}M shares a day<br>{r.dollar_volume_vs_spy*100:.2f}% of SPY's dollar volume" for r in b.itertuples()]}
    sec = f"""<section class="panel" id="eng_switches">
  <h2>Engine candidates: trades a year on the 200-day switch</h2>
  <p class="sub">Switches between engine and safe asset per year, training window. Fewer is closer to "a few times a year".</p>
  <div id="eng_sw_chart"></div>
</section>
<section class="panel" id="eng_volume">
  <h2>Engine candidates: trading volume vs SPY</h2>
  <p class="sub">Dollars traded on the market per year as a share of SPY's, training window, log scale.</p>
  <div id="eng_vol_chart"></div>
</section>
<script>addEventListener('load',()=>{{
 dash.barChart('eng_sw_chart',{json.dumps(d1)},{{fmt:v=>v.toFixed(1),color:'#0f766e'}});
 dash.barChart('eng_vol_chart',{json.dumps(d2)},{{fmt:v=>v>=1?v.toFixed(1)+'%':v.toFixed(2)+'%',color:'#1e3a5f',log:true}});
}});</script>
"""
    (ROOT / "dashboard" / "sections" / "02b_engine_activity.html").write_text(sec, encoding="utf-8")


if __name__ == "__main__":
    d = main()
    pd.set_option("display.width", 220)
    print(d[["ticker", "line_from", "switches", "switches_per_year", "round_trips_per_year", "avg_days_per_hold",
             "share_in_engine", "avg_daily_shares", "avg_daily_dollars", "dollar_volume_vs_spy"]].round(4).to_string(index=False))
