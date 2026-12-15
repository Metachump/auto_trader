"""LOGIC: how each asset moves. Training window only; no strategies.

Run:  .venv/bin/python -m src.asset_study
Writes results/asset_profiles.csv, reports/asset_study.md, dashboard/sections/01_assets.html
"""
from __future__ import annotations

import html
import json

import numpy as np
import pandas as pd

from . import labels as L
from . import settings as S
from .data import load_closes

ROOT = S.ROOT
CALM_WILD_BARS = 20  # market's trailing 20-bar volatility splits calm days from wild days

TYPES = {  # display grouping only
    "Stock indices": ["SPY", "QQQ", "IWM", "DIA"],
    "Single stocks": ["IOVA", "LRCX", "ORCL", "PFE", "SMR", "UAL", "UNH"],
    "Sectors": ["XLK", "XLF", "XLE", "XLV", "XLI", "XLY", "XLP", "XLU", "XLB", "XLC", "XLRE"],
    "Bonds": ["TLT", "IEF", "SHY"],
    "Cash": ["BIL"],
    "Metals": ["GLD", "SLV"],
    "Commodities": ["USO", "DBC"],
    "Crypto": ["BTC-USD"],
}


def type_of(t: str) -> str:
    return next((k for k, v in TYPES.items() if t in v), "Other")


def max_drawdown(close: pd.Series) -> float:
    return float((close / close.cummax() - 1).min())


def bars_per_year(index: pd.Index) -> float:
    return len(index) / ((index[-1] - index[0]).days / 365.25)


def profile(t: str, closes: pd.DataFrame, cfg: S.Settings, s: L.LabelSettings) -> dict:
    start, end = pd.Timestamp(cfg.train_start), pd.Timestamp(cfg.train_end)
    own = closes[t].dropna()                                   # its own bars
    w = own[(own.index >= start) & (own.index <= end)]
    bpy = bars_per_year(w.index)
    r = w.pct_change().dropna()
    up_prev = L.uptrend(own, s).shift(1).reindex(r.index)      # state known before each bar
    up_r, dn_r = r[up_prev == True], r[up_prev == False]       # noqa: E712

    mkt = closes[cfg.market_ticker].dropna()                   # market ticker's days
    aligned = closes[t].reindex(mkt.index).ffill()
    cash = closes[cfg.cash_ticker].reindex(mkt.index).ffill()
    hu = L.holds_up(aligned, mkt, cash, start, end, s)
    kg = L.keeps_going(own, start, end, s)
    sb = L.snaps_back(own, start, end, s, side="above")
    sbl = L.snaps_back(own, start, end, s, side="below")

    mret = mkt.pct_change()
    mvol = mret.rolling(CALM_WILD_BARS).std().shift(1)          # known before each bar
    mw = mkt.index[(mkt.index >= start) & (mkt.index <= end)]
    med = mvol.reindex(mw).median()
    ar = aligned.pct_change().reindex(mw).abs()
    calm = ar[(mvol.reindex(mw) <= med).to_numpy()].mean()
    wild = ar[(mvol.reindex(mw) > med).to_numpy()].mean()

    return {
        "ticker": t, "type": type_of(t), "bars": len(w), "bars_per_year": round(bpy, 1),
        "return_per_year": L.annualized(r, bpy), "volatility": float(r.std() * np.sqrt(bpy)),
        "max_drawdown": max_drawdown(w), "uptrend_share": float((up_prev == True).mean()),  # noqa: E712
        "trend_gap": L.annualized(up_r, bpy) - L.annualized(dn_r, bpy),
        "keeps_edge": kg["edge"], "keeps_events": kg["events"],
        "snaps_edge": sb["edge"], "snaps_events": sb["events"],
        "snaps_below_edge": sbl["edge"], "snaps_below_events": sbl["events"],
        "corr_market": hu["corr"], "market_down_return": hu["down_return"],
        "cash_down_return": hu["cash_down_return"],
        "calm_move": float(calm), "wild_move": float(wild),
        "keeps_going": kg["label"], "snaps_back": sb["label"], "holds_up": hu["label"],
    }


def ride(p: dict) -> str:
    if p["volatility"] >= 0.20 or p["max_drawdown"] <= -0.25:
        return "rough ride"
    if p["volatility"] < 0.08 and p["max_drawdown"] > -0.10:
        return "smooth ride"
    return "middling ride"


def plain_line(p: dict, s: L.LabelSettings) -> str:
    bits = []
    if p["keeps_going"]:
        bits.append("keeps going after new highs")
    elif p["keeps_events"] < s.keeps_min_events:
        bits.append(f"too few new highs to judge ({p['keeps_events']})")
    else:
        bits.append("doesn't keep going after new highs")
    if p["snaps_back"]:
        bits.append("bounces after quick drops")
    elif p["snaps_events"] < s.snap_min_events:
        bits.append(f"too few quick drops to judge ({p['snaps_events']})")
    else:
        bits.append("doesn't bounce after quick drops")
    c = p["corr_market"]
    if c >= 0.99:
        bits.append("is the market")
    elif c >= 0.7:
        bits.append("moves closely with the market")
    elif c >= 0.3:
        bits.append("partly moves with the market")
    elif c > -0.3:
        bits.append("barely moves with the market")
    else:
        bits.append("tends to move against the market")
    bits.append("holds up when the market falls" if p["holds_up"] else "doesn't hold up when the market falls")
    bits.append(ride(p))
    return f"{p['ticker']}: " + ", ".join(bits) + "."


def tags(p: dict) -> list[str]:
    return [n for k, n in (("keeps_going", "keeps going"), ("snaps_back", "snaps back"), ("holds_up", "holds up")) if p[k]]


# ---------- outputs ----------
def write_report(df: pd.DataFrame, cfg: S.Settings, s: L.LabelSettings) -> None:
    out = [
        "# Asset study: how each asset moves",
        "",
        f"Training window only: {cfg.train_start} to {cfg.train_end}. No bar after {cfg.train_end} was read. "
        "No trading strategies.",
        "",
        "Definitions: \"its line\" is the 200-bar average close; uptrend/downtrend is set by the previous close being above/below it. "
        f"Keeps going: 50-bar-high closes above the line, 20-bar return minus the average 20-bar return, needs at least {s.keeps_min_events} events. "
        f"Snaps back: RSI(2) below 10 above the line, 5-bar return minus the average 5-bar return, needs at least {s.snap_min_events} events. "
        f"Holds up: annualized return on {cfg.market_ticker} downtrend days beats {cfg.cash_ticker}'s and correlation with {cfg.market_ticker} below 0.5. "
        "Calm/wild days: the market ticker's trailing 20-bar volatility at or below / above its median in the window. "
        "BTC-USD is measured on its own bars (weekends included) and lined up on SPY's days for correlation, downtrend-day returns and calm/wild moves. "
        "Engine and safe candidates that aren't study tickers (the single stocks) are profiled too. SMR's history starts 2022-03-01, "
        "so it has fewer bars and no line until late 2022.",
        "",
    ]
    groups = [("Keeps going", "keeps_going"), ("Snaps back", "snaps_back"), ("Holds up", "holds_up")]
    for title, col in groups:
        sub = df[df[col]]
        out += [f"## {title} ({len(sub)})", ""]
        out += [f"- {l}" for l in sub["plain_line"]] or ["- none"]
        out.append("")
    none = df[~(df.keeps_going | df.snaps_back | df.holds_up)]
    out += [f"## No label ({len(none)})", ""] + ([f"- {l}" for l in none["plain_line"]] or ["- none"]) + [""]
    out += ["## Key numbers", "",
            "| Ticker | Type | Return/yr | Vol | Max DD | Uptrend | Trend gap | Keeps edge (n) | Snaps edge (n) | Snaps below line (n) | Corr | Market-down return | Calm / wild move |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
    pct = lambda x, d=1: "n/a" if pd.isna(x) else f"{x*100:.{d}f}%"
    for _, p in df.iterrows():
        out.append(f"| {p.ticker} | {p.type} | {pct(p.return_per_year)} | {pct(p.volatility)} | {pct(p.max_drawdown)} | "
                   f"{pct(p.uptrend_share,0)} | {pct(p.trend_gap)} | {pct(p.keeps_edge,2)} ({p.keeps_events}) | "
                   f"{pct(p.snaps_edge,2)} ({p.snaps_events}) | {pct(p.snaps_below_edge,2)} ({p.snaps_below_events}) | "
                   f"{p.corr_market:.2f} | {pct(p.market_down_return)} | {pct(p.calm_move,2)} / {pct(p.wild_move,2)} |")
    (ROOT / "reports" / "asset_study.md").write_text("\n".join(out) + "\n", encoding="utf-8")


def write_section(df: pd.DataFrame, corr: pd.DataFrame, cfg: S.Settings) -> None:
    pct = lambda x, d=1: "n/a" if pd.isna(x) else f"{x*100:.{d}f}%"
    rows = []
    for g in TYPES:
        sub = df[df.type == g]
        if sub.empty:
            continue
        rows.append(f'<tr class="grp"><td colspan="11">{g}</td></tr>')
        for _, p in sub.iterrows():
            tg = "".join(f'<span class="tag t{i}">{x}</span>' for i, x in
                         [(["keeps going", "snaps back", "holds up"].index(x), x) for x in tags(p)]) or '<span class="none">none</span>'
            rows.append(
                f'<tr title="{html.escape(p.plain_line)}"><th>{p.ticker}</th><td class="tags">{tg}</td>'
                f"<td>{pct(p.return_per_year)}</td><td>{pct(p.volatility)}</td><td>{pct(p.max_drawdown)}</td>"
                f"<td>{pct(p.trend_gap)}</td><td>{pct(p.keeps_edge,2)} <small>({p.keeps_events})</small></td>"
                f"<td>{pct(p.snaps_edge,2)} <small>({p.snaps_events})</small></td>"
                f"<td>{p.corr_market:.2f}</td><td>{pct(p.market_down_return)}</td>"
                f"<td>{pct(p.calm_move,2)} / {pct(p.wild_move,2)}</td></tr>")
    order = [t for g in TYPES.values() for t in g if t in corr.index]
    c = corr.loc[order, order]
    heat = json.dumps({"t": order, "v": [[round(float(x), 3) for x in r] for r in c.to_numpy()]})
    sec = f"""<style>
table.assets{{border-collapse:collapse;width:100%;font-size:12px}}
table.assets th,table.assets td{{padding:4px 5px;text-align:right;white-space:nowrap}}
table.assets thead th{{color:var(--navy);font-weight:600;border-bottom:1px solid var(--teal);vertical-align:bottom;white-space:normal}}
table.assets tbody th{{text-align:left}} table.assets td.tags{{text-align:left}}
table.assets tr.grp td{{text-align:left;font-weight:650;color:var(--navy);padding-top:10px;border-bottom:1px solid rgba(15,118,110,.25)}}
table.assets tbody tr:not(.grp):hover{{background:rgba(15,118,110,.06)}}
.tag{{display:inline-block;padding:1px 6px;border-radius:9px;font-size:11px;margin:1px 3px 1px 0;color:#fff}}
table.assets td.tags{{white-space:normal;min-width:150px}}
.tag.t0{{background:var(--teal)}} .tag.t1{{background:var(--navy)}} .tag.t2{{background:var(--bronze)}}
.none{{color:#64748b;font-size:11.5px}}
</style>
<section class="panel" id="assets">
  <h2>How each asset moves</h2>
  <p class="sub">Training window {cfg.train_start} to {cfg.train_end}. Hover a row for its plain-English line; (n) is the event count.</p>
  <table class="assets"><thead><tr><th style="text-align:left">Ticker</th><th style="text-align:left">Labels</th>
  <th>Return/yr</th><th>Volatility</th><th>Max drawdown</th><th>Trend gap</th><th>Keeps going edge</th>
  <th>Snaps back edge</th><th>Corr with {cfg.market_ticker}</th><th>When {cfg.market_ticker} falls</th><th>Calm / wild move</th></tr></thead>
  <tbody>{''.join(rows)}</tbody></table>
</section>
<section class="panel" id="assets-corr">
  <h2>Daily correlation</h2>
  <p class="sub">Daily returns on {cfg.market_ticker}'s days in the training window. Teal moves together, bronze moves opposite.</p>
  <div id="heat"></div>
</section>
<script>
(function(){{const d={heat},n=d.t.length,cell=34,lab=70,top=84,W=lab+n*cell+10,H=top+n*cell;
function col(v){{const a=Math.min(1,Math.abs(v));return v>=0?`rgba(15,118,110,${{a}})`:`rgba(161,98,7,${{a}})`;}}
let s=`<svg viewBox="0 0 ${{W}} ${{H}}" width="100%" style="display:block;max-width:${{W*1.25}}px">`;
d.t.forEach((t,i)=>{{s+=`<text x="${{lab-6}}" y="${{top+i*cell+cell/2+4}}" text-anchor="end" font-size="11">${{t}}</text>`;
 s+=`<text transform="translate(${{lab+i*cell+cell/2+4}},${{top-6}}) rotate(-60)" font-size="11">${{t}}</text>`;}});
for(let i=0;i<n;i++)for(let j=0;j<n;j++){{const v=d.v[i][j];
 s+=`<rect x="${{lab+j*cell}}" y="${{top+i*cell}}" width="${{cell-1}}" height="${{cell-1}}" fill="${{col(v)}}" data-tip="<b>${{d.t[i]}} vs ${{d.t[j]}}</b><br>correlation ${{v.toFixed(2)}}"/>`;}}
s+='</svg>';document.getElementById('heat').innerHTML=s;}})();
</script>
"""
    (ROOT / "dashboard" / "sections" / "01_assets.html").write_text(sec, encoding="utf-8")


def study_universe(cfg: S.Settings) -> list[str]:
    """Study tickers plus any engine or safe candidate not already in them."""
    out = list(cfg.study_tickers)
    for t in (*cfg.engine_candidates, *cfg.safe_candidates):
        if t not in out:
            out.append(t)
    return out


def main() -> pd.DataFrame:
    cfg, s = S.load(), L.DEFAULT
    tickers = study_universe(cfg)
    closes = load_closes(tickers, cfg.data_start, cfg.train_end)   # nothing after training
    df = pd.DataFrame([profile(t, closes, cfg, s) for t in tickers])
    df["labels"] = [", ".join(tags(p)) for p in df.to_dict("records")]
    df["plain_line"] = [plain_line(p, s) for p in df.to_dict("records")]
    mkt = closes[cfg.market_ticker].dropna().index
    w = mkt[(mkt >= pd.Timestamp(cfg.train_start)) & (mkt <= pd.Timestamp(cfg.train_end))]
    rets = closes.reindex(mkt).ffill().pct_change().reindex(w)
    corr = rets.corr()
    (ROOT / "results").mkdir(exist_ok=True)
    df.to_csv(ROOT / "results" / "asset_profiles.csv", index=False)
    write_report(df, cfg, s)
    write_section(df, corr, cfg)
    return df


if __name__ == "__main__":
    d = main()
    for l in d["plain_line"]:
        print(l)
