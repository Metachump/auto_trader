"""Prompt 11: paper against backtest. Runs src/account.py on live data from the bot's first run to the
last completed trading day, lines up every trade with Alpaca's fills, and puts every gap in one group.

    python -m src.replay              on the PC (reads Alpaca and logs/); the weekly review reruns it
    python -m src.replay --cached     no Alpaca: uses logs/replay_fills.csv and logs/replay_paper.csv
                                      that the last full run saved

The backtest starts the way the bot did: at the close of the first real run's day with $100,000, the core
at its target from the next open, every sleeve flat until its next entry signal, funded the way the bot
traded it (logs/last_run.json funding_used), and the AI calls the bot used (logs/runs.csv, "used: core
holds X"). Writes results/replay.csv (daily equity of both), results/replay_trades.csv, reports/replay.md
and dashboard section 11_replay.

Groups (one per gap):
  fills     the auction price against the data's open; also the auction filling only part of an order,
            and the bot sizing at the close where the backtest buys at the open
  timing    an order went in a day early or late
  data      the data changed after the run (the bot's decision that night differs from the replay's)
  rounding  whole shares and leftover cash (and the rest: the backtest's 0.05% cost and BIL on idle cash)
  limits    a risk limit in the bot changed an order the backtest didn't (3% rule, pause, borrowing stop)
  rules     the bot did something the rules don't say: a bug to fix
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd

from . import account as A
from . import backtest as B
from . import settings as S
from . import signals

ROOT = S.ROOT
LOGS = ROOT / "logs"
NY = ZoneInfo("America/New_York")
OUT_CSV = ROOT / "results" / "replay.csv"
OUT_TRADES = ROOT / "results" / "replay_trades.csv"
OUT_MD = ROOT / "reports" / "replay.md"
SECTION = ROOT / "dashboard" / "sections" / "11_replay.html"
CACHE_FILLS = LOGS / "replay_fills.csv"
CACHE_PAPER = LOGS / "replay_paper.csv"
GROUPS = ["fills", "timing", "data", "rounding", "limits", "rules"]
NEAR = 3            # trading days: the same trade this close is a timing gap
MIN_DAYS = 10


# ---------------- inputs ----------------
def _csv(p: Path) -> list[dict]:
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def paper_runs(runs: list[dict]) -> list[dict]:
    return [r for r in runs if r.get("mode") == "paper" and str(r.get("result", "")).startswith("ok")]


def last_completed_day(now: datetime) -> date:
    from .fed_check import is_trading_day
    d = now.date()
    if not (is_trading_day(d) and now.hour * 60 + now.minute >= 16 * 60 + 15):
        d -= timedelta(days=1)
        while not is_trading_day(d):
            d -= timedelta(days=1)
    return d


def live_bars(system: dict, end: date) -> dict[str, pd.DataFrame]:
    """Yahoo's adjusted bars through `end`; trading days Yahoo is missing are filled from Alpaca's daily bar."""
    from .data import load_live_bars
    from .fed_check import is_trading_day
    cfg = S.load()
    core = system["core"]
    tick = list(dict.fromkeys([core["engine"], core["safe"], system.get("cash", cfg.cash_ticker),
                               *[s["ticker"] for s in system.get("sleeves", []) if s.get("enabled", True)]]))
    bars = load_live_bars(tick, cfg.data_start, end)
    have = set(bars[tick[0]].index.date)
    d = end - timedelta(days=14)
    while d <= end:
        if is_trading_day(d) and d not in have:
            try:
                from .data import alpaca_today_bars
                add = alpaca_today_bars(tick, d)
                for t, df in add.items():
                    bars[t] = pd.concat([bars[t], df]).sort_index()
            except Exception:                                    # noqa: BLE001
                pass
        d += timedelta(days=1)
    return B._align(bars)


def paper_fills_from_alpaca(after: datetime) -> list[dict]:
    from .broker import AlpacaBroker
    out = []
    for o in AlpacaBroker().orders_since(after - timedelta(days=1)):
        if (o.get("filled_qty") or 0) > 0 and o.get("filled_at"):
            out.append({"date": str(pd.Timestamp(o["filled_at"]).tz_convert(NY).date()), "ticker": o["symbol"],
                        "side": o["side"], "shares": float(o["filled_qty"]), "price": float(o["filled_avg_price"]),
                        "ordered": float(o["qty"] or o["filled_qty"]), "status": o["status"],
                        "client_order_id": o["client_order_id"] or ""})
    return out


def paper_history_from_alpaca() -> dict[str, float]:
    """Alpaca's daily equity (portfolio history, 1 day bars) by New York date."""
    from alpaca.trading.requests import GetPortfolioHistoryRequest
    from .keys import trading_client
    h = trading_client().get_portfolio_history(GetPortfolioHistoryRequest(period="3M", timeframe="1D"))
    return {str(datetime.fromtimestamp(t, NY).date()): float(e) for t, e in zip(h.timestamp, h.equity) if e}


def paper_equity(runs: list[dict], hist: dict[str, float], days: list[date]) -> dict[date, float]:
    """Equity at each close: the bot's evening run that night (its last one), else Alpaca's history."""
    by = {}
    for r in paper_runs(runs):
        if r.get("equity") not in ("", None):
            by[r["as_of"]] = float(r["equity"])
    return {d: by.get(str(d), hist.get(str(d))) for d in days}


def ai_override(runs: list[dict], idx: pd.DatetimeIndex) -> pd.Series:
    """The AI calls the bot used: at the close of each run whose ai_call says "used: core holds X"."""
    s = pd.Series([None] * len(idx), index=idx, dtype=object)
    for r in paper_runs(runs):
        a = r.get("ai_call", "")
        if "(used: core holds " in a:
            t = a.split("(used: core holds ", 1)[1].rstrip(")")
            ts = pd.Timestamp(r["as_of"])
            if ts in s.index:
                s[ts] = t
    return s


def three_pct_days(alerts_text: str) -> set[str]:
    out = set()
    for line in alerts_text.splitlines():
        if "no new sleeve entries tonight" in line:
            out.add(line[:10])
    return out


# ---------------- the comparison ----------------
def _agg(rows: list[dict]) -> dict[tuple, dict]:
    g: dict[tuple, dict] = {}
    for r in rows:
        k = (str(r["date"])[:10], r["ticker"], r["side"])
        a = g.setdefault(k, {"shares": 0.0, "value": 0.0, "ordered": 0.0, "partial": False, "ids": [], "books": set()})
        a["shares"] += float(r["shares"]); a["value"] += float(r["shares"]) * float(r["price"])
        a["ordered"] += float(r.get("ordered") or r["shares"])
        a["partial"] |= float(r.get("ordered") or r["shares"]) - float(r["shares"]) > 1e-9
        if r.get("client_order_id"):
            a["ids"].append(r["client_order_id"])
        if r.get("book"):
            a["books"].add(r["book"])
    for a in g.values():
        a["price"] = a["value"] / a["shares"] if a["shares"] else 0.0
    return g


def compare(system: dict, bars: dict, runs: list[dict], orders: list[dict], pfills: list[dict], hist: dict,
            alerts_text: str = "", funding: str | None = None, end: date | None = None) -> dict:
    pr = paper_runs(runs)
    if not pr:
        raise SystemExit("logs/runs.csv has no paper run yet")
    first = min(pr, key=lambda r: r["run_at"])
    idx = next(iter(bars.values())).index
    start_close = pd.Timestamp(first["as_of"])
    end = end or idx[-1].date()
    days_ix = idx[(idx > start_close) & (idx <= pd.Timestamp(end))]
    if not len(days_ix):
        raise SystemExit(f"no completed trading day after the first run ({first['as_of']}) yet")
    ov = ai_override(runs, idx)
    bfills: list[dict] = []
    res = A.run(system, days_ix[0], days_ix[-1], funding=funding, bars=bars,
                core_override=ov if ov.notna().any() else None, fills=bfills)
    days = [start_close.date()] + [d.date() for d in days_ix]
    pe = paper_equity(runs, hist, days)
    be = {d.date(): float(v) for d, v in res.equity.items()}
    C_end = {t: float(df["close"].loc[days_ix[-1]]) for t, df in bars.items()}
    pos = {d: i for i, d in enumerate(days)}

    # the bot's decision each night against the replay's (data check)
    core = system["core"]
    pick = signals.core_holding(bars, core["engine"], core["safe"], int(core.get("line_days", 200)))
    pick = pick.where(ov.isna(), ov)
    data_nights = []
    for r in pr:
        ts = pd.Timestamp(r["as_of"])
        if ts in pick.index and r.get("core") and ts <= days_ix[-1] and r["core"] != pick.loc[ts]:
            data_nights.append({"as_of": r["as_of"], "bot": r["core"], "replay": pick.loc[ts]})
    data_sessions = set()
    for n in data_nights:
        nx = idx[idx > pd.Timestamp(n["as_of"])]
        if len(nx):
            data_sessions.add(str(nx[0].date()))

    P = _agg([f for f in pfills if days_ix[0].date() <= date.fromisoformat(f["date"]) <= days_ix[-1].date()])
    Bk = _agg([{**f, "date": str(f["date"].date())} for f in bfills])
    blocked = {(o["session"], o["symbol"], o["side"]) for o in orders if str(o.get("status", "")).startswith("not sent")}
    limited = {o["client_order_id"] for o in orders if o.get("limit")}
    three = three_pct_days(alerts_text)
    partial_before = {(k[1], k[2]): k[0] for k, a in P.items() if a["partial"]}

    def near(book: dict, k) -> bool:
        i = pos.get(date.fromisoformat(k[0]))
        if i is None:
            return False
        for kk in book:
            j = pos.get(date.fromisoformat(kk[0]))
            if kk != k and kk[1:] == k[1:] and j is not None and abs(j - i) <= NEAR:
                return True
        return False

    rows = []

    def add(k, group, why, gap, bsh=None, bpx=None, psh=None, ppx=None):
        rows.append({"date": k[0], "ticker": k[1], "side": k[2], "backtest_shares": None if bsh is None else round(bsh, 2),
                     "backtest_fill": None if bpx is None else round(bpx, 2), "paper_shares": psh,
                     "paper_fill": None if ppx is None else round(ppx, 2),
                     "diff_pct": None if (bpx is None or ppx is None) else round((ppx / bpx - 1) * 100, 3),
                     "gap_usd": round(gap, 2), "group": group, "why": why})

    for k in sorted(set(P) | set(Bk)):
        p, b = P.get(k), Bk.get(k)
        sgn = 1 if k[2] == "buy" else -1
        ce = C_end[k[1]]
        if p and b:
            add(k, "fills", f"the auction filled at {p['price']:.2f} against the data's open of {b['price']:.2f}",
                -sgn * p["shares"] * (p["price"] - b["price"]), b["shares"], b["price"], p["shares"], p["price"])
            if p["partial"]:
                miss = p["ordered"] - p["shares"]
                add(k, "fills", f"the opening auction filled only {p['shares']:.0f} of the {p['ordered']:.0f} shares ordered; "
                    f"the other {miss:.0f} expired", -sgn * miss * (ce - b["price"]))
            dq = p["ordered"] - b["shares"]                       # the order's size against the backtest's
            eff = sgn * dq * (ce - b["price"])
            if abs(dq) < 1:
                add(k, "rounding", "whole shares: the backtest buys fractions", eff)
            elif any(i in limited for i in p["ids"]):
                add(k, "limits", "a risk limit in the bot changed the order's size", eff)
            elif abs(dq) <= 0.03 * b["shares"]:
                add(k, "fills", f"the bot sized {p['ordered']:.0f} shares at the close; the backtest bought "
                    f"{b['shares']:.1f} at the open", eff)
            else:
                add(k, "rules", f"the bot ordered {p['ordered']:.0f} shares where the rules say about {b['shares']:.0f}: "
                    "a sizing bug to fix", eff)
        elif p:
            eff = sgn * p["shares"] * (ce - p["price"])
            if k[0] in data_sessions:
                g, why = "data", "the data changed after the run: the bot's decision that night differs from the replay's"
            elif (k[1], k[2]) in partial_before and partial_before[(k[1], k[2])] < k[0]:
                g, why = "timing", f"a catch-up for the {partial_before[(k[1], k[2])]} partial fill, a day or more late"
            elif near(Bk, k):
                g, why = "timing", "the backtest made this trade on a nearby day"
            else:
                g, why = "rules", "the bot made a trade the rules don't say: a bug to fix"
            add(k, g, why, eff, None, None, p["shares"], p["price"])
        else:
            eff = -sgn * b["shares"] * (ce - b["price"])
            prev = idx[idx < pd.Timestamp(k[0])]
            prev_day = str(prev[-1].date()) if len(prev) else ""
            sleeve = any(bk != "core" for bk in b["books"])
            if (k[0], k[1], k[2]) in blocked:
                g, why = "limits", "a risk limit in the bot (pause, sell all or the borrowing stop) blocked this order"
            elif sleeve and k[2] == "buy" and prev_day in three:
                g, why = "limits", "the bot's 3% rule blocked this sleeve entry"
            elif k[0] in data_sessions:
                g, why = "data", "the data changed after the run: the bot's decision that night differs from the replay's"
            elif near(P, k):
                g, why = "timing", "the paper account made this trade on a nearby day"
            else:
                g, why = "rules", "the backtest made this trade and the bot didn't: a bug to fix"
            add(k, g, why, eff, b["shares"], b["price"], None, None)
    for n in data_nights:
        if not any(r["group"] == "data" for r in rows):
            rows.append({"date": n["as_of"], "ticker": "", "side": "", "backtest_shares": None, "backtest_fill": None,
                         "paper_shares": None, "paper_fill": None, "diff_pct": None, "gap_usd": 0.0, "group": "data",
                         "why": f"the bot decided {n['bot']} that night; the replay's data says {n['replay']}"})

    last = days[-1]
    total = (pe[last] - be[last]) if pe.get(last) is not None else None
    if total is not None:
        rest = total - sum(r["gap_usd"] for r in rows)
        rows.append({"date": str(last), "ticker": "", "side": "", "backtest_shares": None, "backtest_fill": None,
                     "paper_shares": None, "paper_fill": None, "diff_pct": None, "gap_usd": round(rest, 2),
                     "group": "rounding", "why": "leftover cash and the rest: the backtest charges 0.05% a fill and "
                     "earns BIL on idle cash; the paper account does neither"})
    by_group = {g: round(sum(r["gap_usd"] for r in rows if r["group"] == g), 2) for g in GROUPS}
    trade_keys = set(P) | set(Bk)
    matched = len(set(P) & set(Bk))
    waiting = [o for o in orders if o.get("status") == "sent" and o.get("session", "") > str(last)]
    eq_rows = [{"date": str(d), "paper_equity": None if pe[d] is None else round(pe[d], 2), "backtest_equity": round(be[d], 2),
                "gap": None if pe[d] is None else round(pe[d] - be[d], 2),
                "gap_pct": None if pe[d] is None else round((pe[d] / be[d] - 1) * 100, 3)} for d in days]
    return {"first_run": first["run_at"], "start_close": str(start_close.date()), "end": str(last),
            "days": len(days_ix), "equity": eq_rows, "trades": rows, "by_group": by_group, "total_gap": total,
            "tracking_pct": None if total is None else round(total / be[last] * 100, 3),
            "matched": matched, "n_trades": len(trade_keys), "rules_gaps": sum(r["group"] == "rules" for r in rows),
            "funding": funding or system.get("funding"), "waiting": waiting, "data_nights": data_nights,
            "ai_used": int(ov.notna().sum())}


# ---------------- outputs ----------------
def _m(v, d=2):
    return "" if v is None else (f"{v:,.{d}f}" if isinstance(v, (int, float)) else str(v))


def fingerprint(r: dict) -> str:
    return (f"FINGERPRINT P11: days={r['days']}, trades matched={r['matched']} of {r['n_trades']}, "
            f"tracking gap={_m(r['tracking_pct'], 2)}% of equity, rules gaps={r['rules_gaps']}")


def write(r: dict, note: str = "") -> None:
    OUT_CSV.parent.mkdir(exist_ok=True)
    with OUT_CSV.open("w", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(r["equity"][0])); w.writeheader(); w.writerows(r["equity"])
    with OUT_TRADES.open("w", newline="") as fh:
        cols = ["date", "ticker", "side", "backtest_shares", "backtest_fill", "paper_shares", "paper_fill", "diff_pct",
                "gap_usd", "group", "why"]
        w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(r["trades"])
    few = r["days"] < MIN_DAYS
    L = ["# Paper against backtest", "", *([note, ""] if note else []),
         f"From the bot's first run ({r['first_run']}, the {r['start_close']} close, $100,000) to {r['end']}: "
         f"{r['days']} trading day{'s' if r['days'] != 1 else ''}. Funding as the bot traded it: {r['funding']}. "
         f"AI calls the bot used: {r['ai_used']}.", ""]
    if few:
        L += [f"**Fewer than {MIN_DAYS} trading days so far ({r['days']}).** This is what's there; the gaps say more once "
              "there are more days.", ""]
    L += [fingerprint(r), "", "## Daily equity", "", "| Date | Paper | Backtest | Gap | Gap % |", "|---|---:|---:|---:|---:|"]
    L += [f"| {e['date']} | {_m(e['paper_equity'])} | {_m(e['backtest_equity'])} | {_m(e['gap'])} | {_m(e['gap_pct'], 3)} |"
          for e in r["equity"]]
    L += ["", "## Every trade and gap", "",
          "| Date | Ticker | Side | Backtest shares | Backtest fill (open) | Paper shares | Paper fill | Diff % | Gap $ | Group | Why |",
          "|---|---|---|---:|---:|---:|---:|---:|---:|---|---|"]
    L += [f"| {t['date']} | {t['ticker']} | {t['side']} | {_m(t['backtest_shares'])} | {_m(t['backtest_fill'])} | "
          f"{_m(t['paper_shares'], 0)} | {_m(t['paper_fill'])} | {_m(t['diff_pct'], 3)} | {_m(t['gap_usd'])} | {t['group']} | {t['why']} |"
          for t in r["trades"]]
    L += ["", "## Total gap by group", "", "| Group | Gap $ |", "|---|---:|"]
    L += [f"| {g} | {_m(v)} |" for g, v in r["by_group"].items()]
    L += [f"| **total** | **{_m(r['total_gap'])}** |", ""]
    if r["waiting"]:
        L += ["Orders sent for a session after the last completed day (not in the replay yet): "
              + ", ".join(f"{o['client_order_id']} ({o['side']} {o['qty']})" for o in r["waiting"]) + ".", ""]
    L += ["Gap $ is the effect on paper equity against the backtest at the last close. A share difference is valued "
          "from the backtest's fill to the last close. The rounding row at the end holds what the trade rows don't explain.", ""]
    OUT_MD.write_text("\n".join(L), encoding="utf-8")
    section(r)


def _e(x):
    return html.escape(str(x))


def section(r: dict) -> None:
    x = [e["date"] for e in r["equity"]]
    data = {"x": x, "series": [
        {"name": "paper", "values": [e["paper_equity"] for e in r["equity"]], "color": "#0f766e"},
        {"name": "backtest", "values": [e["backtest_equity"] for e in r["equity"]], "color": "#1e3a5f"}]}
    few = f" Only {r['days']} trading day{'s' if r['days'] != 1 else ''} so far." if r["days"] < MIN_DAYS else ""
    tr = "".join(
        f"<tr><td>{_e(t['date'])}</td><td>{_e(t['ticker'])}</td><td>{_e(t['side'])}</td><td>{_m(t['backtest_shares'])}</td>"
        f"<td>{_m(t['backtest_fill'])}</td><td>{_m(t['paper_shares'], 0)}</td><td>{_m(t['paper_fill'])}</td>"
        f"<td>{_m(t['diff_pct'], 3)}</td><td>{_m(t['gap_usd'])}</td><td>{_e(t['group'])}</td>"
        f"<td style='text-align:left;white-space:normal'>{_e(t['why'])}</td></tr>" for t in r["trades"])
    gr = "".join(f"<tr><th style='text-align:left'>{g}</th><td>{_m(v)}</td></tr>" for g, v in r["by_group"].items())
    gr += f"<tr><th style='text-align:left'>total</th><td><b>{_m(r['total_gap'])}</b></td></tr>"
    out = f"""<section class="panel" id="replay_eq">
  <h2>Paper against backtest: daily equity</h2>
  <p class="sub"><span style='color:#0f766e;font-weight:700'>paper</span> and <span style='color:#1e3a5f;font-weight:700'>backtest</span> from the {_e(r['start_close'])} close to {_e(r['end'])}, $100,000 each. Tracking gap {_m(r['tracking_pct'], 2)}% of equity.{_e(few)}</p>
  <div class="chart" id="replay_eq_chart"></div>
</section>
<section class="panel" id="replay_trades">
  <h2>Paper against backtest: every trade and its gap</h2>
  <p class="sub">{r['matched']} of {r['n_trades']} trades on both sides. Gap $ is the effect on paper equity at the last close.</p>
  <div style="max-height:520px;overflow:auto"><table class='assets' style='width:100%'><thead><tr><th>Date</th><th>Ticker</th><th>Side</th>
  <th>Backtest shares</th><th>Backtest fill</th><th>Paper shares</th><th>Paper fill</th><th>Diff %</th><th>Gap $</th><th>Group</th>
  <th style='text-align:left'>Why</th></tr></thead><tbody>{tr}</tbody></table></div>
</section>
<section class="panel" id="replay_groups">
  <h2>Paper against backtest: total gap by group</h2>
  <p class="sub">Every gap in one group. Rules gaps are bugs to fix: {r['rules_gaps']}.</p>
  <table class='assets'><thead><tr><th style='text-align:left'>Group</th><th>Gap $</th></tr></thead><tbody>{gr}</tbody></table>
</section>
<script>addEventListener('load',()=>{{dash.lineChart('replay_eq_chart',{json.dumps(data)});}});</script>
"""
    SECTION.write_text(out, encoding="utf-8")
    try:
        sys.path.insert(0, str(ROOT / "dashboard"))
        import build
        build.build()
    except Exception as e:                                       # noqa: BLE001
        print("dashboard not rebuilt:", e)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.replay")
    ap.add_argument("--cached", action="store_true", help="use the fills and history the last full run saved")
    a = ap.parse_args(argv)
    r = rerun(a.cached)
    if r is None:
        print("logs/runs.csv has no paper run yet"); return 1
    print(f"{r['days']} trading day(s), {r['start_close']} close to {r['end']}"
          + (f" (fewer than {MIN_DAYS})" if r["days"] < MIN_DAYS else ""))
    for e in r["equity"]:
        print(f"  {e['date']}  paper {_m(e['paper_equity'])}  backtest {_m(e['backtest_equity'])}  gap {_m(e['gap'])}")
    for t in r["trades"]:
        print(f"  {t['date']} {t['ticker']:4s} {t['side']:4s} {t['group']:8s} {_m(t['gap_usd']):>10s}  {t['why']}")
    print("by group:", ", ".join(f"{g} {_m(v)}" for g, v in r["by_group"].items()))
    print(fingerprint(r))
    return 0


def rerun(cached: bool = False) -> dict | None:
    """The whole replay (writes results/replay*.csv, reports/replay.md, section 11). None before the first paper run."""
    system = A.load_system()
    runs, orders = _csv(LOGS / "runs.csv"), _csv(LOGS / "orders.csv")
    pr = paper_runs(runs)
    if not pr:
        return None
    end = last_completed_day(datetime.now(NY))
    if cached:
        pfills = _csv(CACHE_FILLS)
        hist = {r["date"]: float(r["equity"]) for r in _csv(CACHE_PAPER)}
    else:
        pfills = paper_fills_from_alpaca(datetime.fromisoformat(min(r["run_at"] for r in pr)))
        try:
            hist = paper_history_from_alpaca()
        except Exception as e:                                   # noqa: BLE001
            print("Alpaca's equity history not read:", e); hist = {}
        LOGS.mkdir(exist_ok=True)
        with CACHE_FILLS.open("w", newline="") as fh:
            cols = ["date", "ticker", "side", "shares", "price", "ordered", "status", "client_order_id"]
            w = csv.DictWriter(fh, fieldnames=cols); w.writeheader(); w.writerows(pfills)
        with CACHE_PAPER.open("w", newline="") as fh:
            w = csv.writer(fh); w.writerow(["date", "equity"]); w.writerows(sorted(hist.items()))
    lr = LOGS / "last_run.json"
    funding = json.loads(lr.read_text()).get("funding_used") if lr.exists() else None
    alerts = (LOGS / "alerts.log").read_text(encoding="utf-8", errors="replace") if (LOGS / "alerts.log").exists() else ""
    bars = live_bars(system, end)
    r = compare(system, bars, runs, orders, pfills, hist, alerts, funding, end)
    write(r)
    r["paper_fills"] = pfills
    return r


if __name__ == "__main__":
    sys.exit(main())
