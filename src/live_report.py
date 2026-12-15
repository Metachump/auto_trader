"""Dashboard section 08_live and the live block at the top of 00_overview, from the bot's last run.

    python -m src.live_report                       from logs/last_run.json and logs/runs.csv
    python -m src.live_report --from FILE --label T from a dry run's --json file (shown as not traded)
"""
from __future__ import annotations

import argparse
import csv
import html
import json
from pathlib import Path

from . import settings as S

ROOT = S.ROOT
SEC = ROOT / "dashboard" / "sections"
LOGS = ROOT / "logs"
WRAP = "white-space:normal"


def _e(x) -> str:
    return html.escape(str(x))


def _table(head: list[str], rows: list[list], left: int = 1, wrap_cols: tuple = ()) -> str:
    th = "".join(f"<th{' style=\"text-align:left\"' if i < left else ''}>{_e(h)}</th>" for i, h in enumerate(head))
    body = []
    for r in rows:
        tds = []
        for i, v in enumerate(r):
            st = []
            if i < left:
                st.append("text-align:left")
            if i in wrap_cols:
                st += [WRAP, "text-align:left"]
            tag = "th" if i == 0 else "td"
            tds.append(f"<{tag}{' style=\"' + ';'.join(st) + '\"' if st else ''}>{v}</{tag}>")
        body.append("<tr>" + "".join(tds) + "</tr>")
    if not rows:
        body.append(f"<tr><td colspan='{len(head)}' style='text-align:left'>none</td></tr>")
    thead = f"<thead><tr>{th}</tr></thead>" if any(head) else ""
    return f"<table class='assets'>{thead}<tbody>{''.join(body)}</tbody></table>"


def _panel(pid: str, title: str, sub: str, inner: str) -> str:
    return (f'<section class="panel" id="{pid}">\n  <h2>{_e(title)}</h2>\n  <p class="sub">{sub}</p>\n  {inner}\n</section>\n')


def _runs() -> list[dict]:
    f = LOGS / "runs.csv"
    if not f.exists():
        return []
    with open(f) as fh:
        return list(csv.DictReader(fh))


def write(res_file: Path | None = None, label: str | None = None) -> None:
    f = res_file or (LOGS / "last_run.json")
    if not f.exists():
        return
    r = json.loads(f.read_text())
    tag = label or f"{r.get('mode', '')} run {r.get('run_at', '')[:16].replace('T', ' ')}"
    acct = r.get("account") or {}
    teal, bronze, navy = "#0f766e", "#a16207", "#1e3a5f"

    # regime
    reg = r.get("regime") or {}
    rows = [[_e(t), f"{v['close']:,.2f}", f"{v['line']:,.2f}",
             f"<b style='color:{teal if v['above'] else bronze}'>{'above' if v['above'] else 'below'}</b>",
             f"<span style='color:{bronze if v['wild'] else navy}'>{'wild' if v['wild'] else 'calm'}</span>"] for t, v in reg.items()]
    p1 = _panel("live_regime", f"Live: today's regime, {r.get('as_of', '')}",
                f"Each ticker against its 200-day line at today's close, and calm or wild (20-day volatility vs its 1-year median). {_e(tag)}.",
                _table(["Ticker", "Close", "200-day line", "Line", "Volatility"], rows))

    # core, AI call, sleeves
    dec = r.get("decisions") or {}
    sl = r.get("sleeves") or {}
    rows = [["core", _e(dec.get("core", "")), _e(", ".join(f"{q:g} {t}" for t, q in (r.get("core_now") or {}).items()) or "nothing"),
             _e(r.get("ai_call", "")), ""]]
    for name, b in sl.items():
        act = (dec.get("sleeves") or {}).get(name, "")
        held = f"{b['shares']} {b['ticker']} since {b['entry_date']} at {b['entry_price']}" if b.get("in_trade") else "flat"
        stop = f"stop {b['stop_price']} ({'open' if b.get('stop_order_id') else 'to place'})" if b.get("in_trade") else ""
        rows.append([_e(name), _e(act), _e(held), "", _e(stop)])
    p2 = _panel("live_books", "Live: the core's holding, the AI call and each sleeve",
                "Tomorrow's call for each book. AI call: which Fed call covers the next session, or no active call; ai_layer off means seen, nothing changes.",
                _table(["Book", "Tomorrow", "Holds now", "AI call", "Stop"], rows, left=1, wrap_cols=(3,)))

    # target weights and positions
    tw = r.get("target_weights") or {}
    pos = {p["symbol"]: p for p in r.get("positions") or []}
    eq = float(acct.get("equity") or 0) or 1.0
    rows = []
    for t in sorted(set(tw) | set(pos)):
        p = pos.get(t)
        rows.append([_e(t), f"{100 * tw.get(t, 0):.1f}%", f"{p['qty']:g}" if p else "0",
                     f"${p['market_value']:,.0f}" if p else "$0", f"{100 * p['market_value'] / eq:.1f}%" if p else "0.0%",
                     f"${p['unrealized_pl']:,.0f}" if p else ""])
    p3 = _panel("live_pos", "Live: target weights and positions at Alpaca",
                f"Targets for the next open vs what the paper account holds now. Equity ${eq:,.0f}, cash ${float(acct.get('cash') or 0):,.0f}, "
                f"buying power ${float(acct.get('buying_power') or 0):,.0f}, margin multiplier {acct.get('multiplier', '')}, funding {_e(r.get('funding_used', ''))}.",
                _table(["Ticker", "Target", "Shares", "Value", "Weight", "Unrealized"], rows))

    # orders queued
    rows = [[_e(o["client_order_id"]), _e(o["side"]), _e(o["qty"]), _e(o["symbol"]), "market-on-open (opg)", _e(o["books"]),
             _e(o.get("limit") or ""), _e(o["status"])]
            for o in (r.get("orders") or []) + (r.get("blocked") or [])]
    p4 = _panel("live_orders", f"Live: orders queued for the next open, {r.get('next_session', '')}",
                "Whole shares, rounded down; leftover cash stays cash. The client order id is the session, ticker, side and book.",
                _table(["Client order id", "Side", "Shares", "Ticker", "Type", "Book", "Changed by limit", "Status"], rows))

    # risk limits
    lv = r.get("limit_levels") or {}
    ls = r.get("limits") or {}
    what = {"pause": "PAUSE file: no new sleeve trades, nothing new borrowed; core and exits run. First line \"sell all\": sell everything.",
            "bad-day stop": f"Equity more than {100 * lv.get('bad_day', 0.05):.0f}% below the previous close makes PAUSE; only removing it resumes.",
            "borrowing stop": f"More than {100 * lv.get('borrow_stop', 0):.1f}% below the high: new sleeve slots come from the core; back within {100 * lv.get('borrow_back', 0):.1f}%."}
    rows = []
    for k in ("pause", "bad-day stop", "borrowing stop"):
        v = ls.get(k, "not run yet")
        on = not (v == "off" or v.startswith("off") or v.startswith("armed") or v == "not run yet")
        rows.append([_e(k), f"<b style='color:{bronze if on else teal}'>{'ON' if on else 'off'}</b>", _e(v), _e(what[k])])
    p6 = _panel("live_limits", "Live: risk limits",
                "On top of the rules: they can stop new trades or borrowing, never change config/system.yaml. Orders they change are tagged in logs/orders.csv.",
                _table(["Limit", "State", "Tonight", "What it does"], rows, left=1, wrap_cols=(2, 3)))

    # last 30 runs
    runs = _runs()[-30:][::-1]
    rows = [[_e(x["run_at"][:16].replace("T", " ")), _e(x["as_of"]), _e(x["mode"]),
             f"<span style='color:{teal if x['result'].startswith('ok') else bronze}'>{_e(x['result'])}</span>",
             _e(x.get("core", "")), _e(x.get("ai_call", "")), _e(x.get("orders_sent", "")), _e(x.get("alerts", ""))] for x in runs]
    p5 = _panel("live_runs", "Live: the last 30 runs",
                "Newest first, from logs/runs.csv. Dry runs aren't logged; until Prompt 9, alerts are lines in logs/alerts.log.",
                _table(["Run at", "Trading day", "Mode", "Result", "Core", "AI call", "Orders sent", "Alerts"], rows, left=1, wrap_cols=(3, 5)))
    (SEC / "08_live.html").write_text(p1 + p6 + p2 + p3 + p4 + p5, encoding="utf-8")

    # live block on the overview
    held = ", ".join(f"{p['qty']:g} {p['symbol']} (${p['market_value']:,.0f})" for p in r.get("positions") or []) or "nothing (all cash)"
    last = runs[0]["result"] if runs else r.get("result", "")
    block = ("<!-- live:start -->\n" +
             _panel("overview_live", "Overview: the paper account today",
                    "From the bot's last run; details in the Live panels.",
                    _table(["", ""], [["Account holds", _e(held)], ["Equity", f"${eq:,.0f}"],
                                      ["Core tomorrow", _e(dec.get("core", ""))], ["AI call", _e(r.get("ai_call", ""))],
                                      ["Orders queued", _e(len(r.get("orders") or []))],
                                      ["Risk limits", _e("; ".join(f"{k}: {v.split(':')[0]}" for k, v in (r.get("limits") or {}).items()) or "not run yet")], ["Last run", _e(f"{tag}: {last}")]],
                           left=2, wrap_cols=(1,))) + "<!-- live:end -->")
    f0 = SEC / "00_overview.html"
    old = f0.read_text(encoding="utf-8")
    if "<!-- live:start -->" in old:
        a, b = old.index("<!-- live:start -->"), old.index("<!-- live:end -->") + len("<!-- live:end -->")
        old = old[:a] + block + old[b:]
    else:
        old = block + "\n" + old
    f0.write_text(old, encoding="utf-8")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", type=Path)
    ap.add_argument("--label")
    a = ap.parse_args()
    write(a.src, a.label)
