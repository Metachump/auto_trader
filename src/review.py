"""Reviews (Prompt 13): the fixed steps of the review skill. Each run does whichever parts are due,
in this order: weekly (every run), monthly (first run of a new month, if the bot was live last
month), quarterly (first run after a quarter ends, if the bot was live by then).

    python -m src.review                 run the due parts, send the first three lines of each report
    python -m src.review --today 2027-01-02 --no-send

Never changes a rule: it reads config/system.yaml, config/kill_rules.yaml and config/review_rules.yaml
and never writes them. The quarterly part runs src/repick.py and src/rotate.py's checks as a dry run
and writes out the exact command for each swap; it never makes one.
reviews/state.json (local to the machine that runs the reviews, like logs/) records what's done, so a
part isn't done twice, and keeps a part that's missing data pending for the next run.
"""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
import sys
import traceback
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

from . import settings as S
from .fed_check import is_trading_day

ROOT = S.ROOT
LOGS = ROOT / "logs"
REV = ROOT / "reviews"
STATE = REV / "state.json"
REPORTS = ROOT / "reports"
SECTION = ROOT / "dashboard" / "sections" / "13_reviews.html"
NY = ZoneInfo("America/New_York")
SHORT_MONTH_DAYS = 10
FOR_LATER = "## For later (rule ideas, untested)"
NO_IDEAS = ("None this time. Any idea here is only an idea: it goes through src/gates.py if you choose to test it, "
            "and nothing changes until it passes.")


# ======================= dates =======================
def trading_days(a: date, b: date) -> list[date]:
    out, d = [], a
    while d <= b:
        if is_trading_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


def next_trading_day(d: date) -> date:
    d += timedelta(days=1)
    while not is_trading_day(d):
        d += timedelta(days=1)
    return d


def saturday_on_or_after(d: date) -> date:
    return d + timedelta(days=(5 - d.weekday()) % 7)


def week_of(today: date) -> tuple[date, date]:
    """Monday to Friday of the week a run covers: the week just ended on a weekend, this week so far otherwise."""
    mon = today - timedelta(days=today.weekday())
    return mon, min(mon + timedelta(days=4), today)


def month_key(d: date) -> str:
    return f"{d.year}-{d.month:02d}"


def quarter_key(d: date) -> str:
    return f"{d.year}-Q{(d.month - 1) // 3 + 1}"


def month_bounds(key: str) -> tuple[date, date]:
    y, m = map(int, key.split("-"))
    a = date(y, m, 1)
    b = (date(y + (m == 12), m % 12 + 1, 1)) - timedelta(days=1)
    return a, b


def quarter_bounds(key: str) -> tuple[date, date]:
    y, q = int(key[:4]), int(key[-1])
    a = date(y, 3 * q - 2, 1)
    return a, month_bounds(f"{y}-{3 * q:02d}")[1]


def next_month(key: str) -> str:
    return month_key(month_bounds(key)[1] + timedelta(days=1))


def next_quarter(key: str) -> str:
    return quarter_key(quarter_bounds(key)[1] + timedelta(days=1))


# ======================= logs =======================
def _csv(p: Path) -> list[dict]:
    if not p.exists():
        return []
    with p.open(newline="", encoding="utf-8", errors="replace") as f:
        return list(csv.DictReader(f))


def _read(p: Path) -> str:
    if not p.exists():
        return ""
    b = p.read_bytes()
    if b[:2] in (b"\xff\xfe", b"\xfe\xff") or b[1:2] == b"\x00":          # PowerShell 5's >> writes UTF-16
        return b.decode("utf-16", errors="replace")
    return b.decode("utf-8", errors="replace")


def paper_runs() -> list[dict]:
    return [r for r in _csv(LOGS / "runs.csv") if r.get("mode") == "paper"]


def live_since() -> tuple[date | None, str]:
    """The bot's first paper evening run: from logs/runs.csv, else config/kill_rules.yaml's bot_started."""
    pr = paper_runs()
    if pr:
        return min(date.fromisoformat(r["as_of"]) for r in pr), "logs/runs.csv"
    k = ROOT / "config" / "kill_rules.yaml"
    if k.exists():
        return date.fromisoformat(str(yaml.safe_load(k.read_text())["bot_started"])), "config/kill_rules.yaml (no logs on this machine)"
    return None, "no paper run yet"


def first_session(ls: date) -> date:
    return next_trading_day(ls)


# ======================= state =======================
def load_state() -> dict:
    if STATE.exists():
        return json.loads(STATE.read_text())
    return {"weekly": {"done": {}}, "monthly": {"done": {}, "pending": {}}, "quarterly": {"done": {}, "pending": {}, "proposals": {}},
            "runs": []}


def save_state(st: dict) -> None:
    REV.mkdir(exist_ok=True)
    STATE.write_text(json.dumps(st, indent=2, default=str))


# ======================= weekly =======================
def _m(v, d=2) -> str:
    return "-" if v is None else f"{v:,.{d}f}"


def weekly(today: date, replay_fn=None, status_fn=None) -> dict:
    a, b = week_of(today)
    days = trading_days(a, b)
    title = f"# Weekly review, {a:%b} {a.day} to {b:%b} {b.day}, {b.year}"
    pr = paper_runs()
    L = []
    out = {"key": str(b), "path": _rel(REPORTS / "weekly" / f"{today}.md"), "lines": {}}
    if not pr:
        line2 = "Nothing to compare yet: there's no paper run in logs/runs.csv on this machine, so no return, trades or gaps."
        line3 = "No errors or missed runs to report. The weekly part runs again next Saturday."
        L += [title, line2, line3, "", "## What was read", "",
              f"- logs/: {', '.join(sorted(p.name for p in LOGS.glob('*') if p.is_file() and p.name != '.gitkeep')) or 'empty'}",
              "- calls/fed: " + fed_text(a, b, []),
              "- Alpaca fills: none read (no paper run to compare)", "- src/replay.py: not rerun (it needs a paper run)", ""]
        try:
            st = (status_fn or _status)()
            L += ["## Kill lines", "", *kill_lines_md(st), ""]
        except Exception as e:                                   # noqa: BLE001
            L += ["## Kill lines", "", f"Not read: {e}", ""]
        out["lines"] = {"Week": f"{a} to {b}", "Return": "nothing to compare yet", "Trades": "none",
                        "Gaps": "nothing to compare yet", "Errors and warnings": "none", "Missed runs": "none"}
        out["text"] = "\n".join(L + [FOR_LATER, "", NO_IDEAS, ""])
        out["status"] = "nothing to compare yet"
        return out
    # replay first: it also reads the Alpaca fills
    r, rnote = None, ""
    try:
        r = (replay_fn or _replay)()
    except Exception as e:                                       # noqa: BLE001
        rnote = f"src/replay.py failed: {str(e)[:200]}"
    eq = {}
    if r:
        eq = {date.fromisoformat(e["date"]): float(e["paper_equity"]) for e in r["equity"] if e.get("paper_equity") is not None}
    for x in pr:
        try:
            eq.setdefault(date.fromisoformat(x["as_of"]), float(x["equity"]))
        except (TypeError, ValueError):
            pass
    eq = dict(sorted(eq.items()))
    start_money = float(S.load().starting_money)
    before = [v for d, v in eq.items() if d < a]
    inweek = [v for d, v in eq.items() if a <= d <= b]
    base = before[-1] if before else start_money
    wret = (inweek[-1] / base - 1) if inweek else None
    curve = [start_money] + list(eq.values())
    peak = max(curve)
    dd = curve[-1] / peak - 1
    fills = [f for f in (r or {}).get("paper_fills", []) if a <= date.fromisoformat(f["date"]) <= b]
    if not r:
        fills = [{"date": o["session"], "ticker": o["symbol"], "side": o["side"], "shares": o["qty"], "price": None,
                  "client_order_id": o["client_order_id"]}
                 for o in _csv(LOGS / "orders.csv") if o.get("status") == "sent" and a <= date.fromisoformat(o["session"]) <= b]
    gaps_week, gaps_all = {}, (r or {}).get("by_group", {})
    for t in (r or {}).get("trades", []):
        if a <= date.fromisoformat(t["date"]) <= b:
            gaps_week[t["group"]] = gaps_week.get(t["group"], 0.0) + float(t["gap_usd"] or 0)
    errs = errors_in(a, b)
    run_days = {date.fromisoformat(x["as_of"]) for x in pr}
    now = datetime.now(NY)
    due = [d for d in days if d >= live_since()[0] and (d < today or now.time().hour >= 20 or today.weekday() >= 5)]
    missed = [str(d) for d in due if d not in run_days]
    ai = [(x["as_of"], x["ai_call"]) for x in pr if a <= date.fromisoformat(x["as_of"]) <= b
          and x.get("ai_call") and not x["ai_call"].startswith("no active call")]
    try:
        st = (status_fn or _status)()
        kl = kill_lines_md(st)
        far = "; ".join(f"{s['name']} {s['drawdown']:.1%} of {s['line']:.1%}" for s in st["sleeves"]) + \
            f"; core {st['core']['drawdown']:.1%} of {st['core']['line']:.1%}"
    except Exception as e:                                       # noqa: BLE001
        kl, far = [f"Not read: {e}"], "not read"
    gtxt = ", ".join(f"{g} {_m(v)}" for g, v in gaps_week.items() if abs(v) >= 0.005) or "none this week"
    line2 = (f"Return {wret:+.2%} this week, {dd:.2%} from the peak, {len(fills)} fill{'s' if len(fills) != 1 else ''}."
             if wret is not None else f"No paper equity this week, {dd:.2%} from the peak, {len(fills)} fills.")
    line3 = (f"Paper vs backtest gaps: {gtxt}. Errors or warnings: {len(errs)}. Missed runs: {len(missed)}. "
             f"Kill lines: {far}.")
    L += [title, line2, line3, ""]
    L += ["## Return and drawdown", "",
          f"- Paper equity at the week's last run: {_m(inweek[-1]) if inweek else '-'} (start of the week {_m(base)})",
          f"- Week's return: {f'{wret:+.2%}' if wret is not None else '-'}",
          f"- Drawdown from the peak since the bot started ({_m(peak)}): {dd:.2%}", ""]
    L += ["## Trades (Alpaca fills)", ""]
    L += [f"- {f['date']} {f['side']} {float(f['shares']):g} {f['ticker']} at {_m(f['price']) if f.get('price') else 'market on open'}"
          f" ({f.get('client_order_id', '')})" for f in fills] or ["- none"]
    L += ["", "## Paper vs backtest (src/replay.py)", ""]
    if r:
        L += [f"- This week by group: {gtxt}",
              "- Since the bot started: " + ", ".join(f"{g} {_m(v)}" for g, v in gaps_all.items()) +
              f"; total {_m(r['total_gap'])} ({_m(r['tracking_pct'], 2)}% of equity)",
              f"- Rules gaps (bugs to fix): {r['rules_gaps']}"]
        if r["days"] < 10:
            L.append(f"- Only {r['days']} trading day(s) so far: too few to read anything into the gaps.")
    else:
        L += [f"- not rerun: {rnote or 'no result'}"]
    L += ["", "## Errors and warnings", ""] + ([f"- {e}" for e in errs] or ["- none"])
    L += ["", "## Missed runs", ""] + ([f"- no evening run for {d}" for d in missed] or ["- none (every trading day had its evening run)"])
    L += ["", "## Fed calls", "", "- " + fed_text(a, b, ai), ""]
    L += ["## Kill lines", "", *kl, ""]
    out["lines"] = {"Week": f"{a} to {b}", "Return": f"{wret:+.2%}" if wret is not None else "-",
                    "Drawdown from the peak": f"{dd:.2%}", "Trades": f"{len(fills)} fills", "Gaps": gtxt,
                    "Errors and warnings": str(len(errs)), "Missed runs": ", ".join(missed) or "none", "Kill lines": far}
    out["text"] = "\n".join(L + [FOR_LATER, "", NO_IDEAS, ""])
    out["status"] = "done"
    out["replay_failed"] = bool(rnote)
    return out


def _replay():
    from . import replay
    try:
        return replay.rerun(cached=False)
    except Exception:                                            # noqa: BLE001  (no keys or Alpaca down: use the cache)
        return replay.rerun(cached=True)


def _status():
    from . import kill
    return kill.status_now()


def kill_lines_md(st: dict) -> list[str]:
    out = [f"- {s['name']}: {s['drawdown']:.1%} live drawdown, kill line {s['line']:.1%} "
           f"({abs(s['drawdown'] / s['line'] if s['line'] else 0):.0%} of the line used), {s['live_trades']} live trades, status {s['status']}"
           for s in st["sleeves"]]
    c = st["core"]
    out.append(f"- Core: the account is {c['drawdown']:.1%} below its high since the bot started, core line {c['line']:.1%}"
               + ("; new sleeve entries are stopped" if c.get("stopped_entries") else ""))
    return out


def errors_in(a: date, b: date) -> list[str]:
    out = []
    for line in _read(LOGS / "alerts.log").splitlines():
        try:
            d = datetime.fromisoformat(line.split(" ", 1)[0]).date()
        except ValueError:
            continue
        if a <= d <= b + timedelta(days=1):
            out.append("alert: " + line.split(" ", 1)[1][:300])
    for r in paper_runs():
        if a <= date.fromisoformat(r["as_of"]) <= b and not r["result"].startswith("ok"):
            out.append(f"evening run {r['as_of']}: {r['result'][:300]}")
    for name in ("morning_task.log", "evening_task.log"):
        p = LOGS / name
        if p.exists() and a <= datetime.fromtimestamp(p.stat().st_mtime, NY).date() <= b + timedelta(days=1):
            for ln in _read(p).splitlines():
                if re.search(r"Traceback|Error:|failed:", ln):
                    out.append(f"{name}: {ln.strip()[:300]}")
    return list(dict.fromkeys(out))


def fed_text(a: date, b: date, used: list) -> str:
    calls = []
    for p in sorted((ROOT / "calls" / "fed").glob("*.json")):
        c = json.loads(p.read_text())
        d = date.fromisoformat(p.stem)
        if a - timedelta(days=30) <= d <= b:
            calls.append(f"call for the {p.stem} statement: {c.get('action')} {c.get('days', '')} days")
    missed = [m["statement_date"] for m in _csv(ROOT / "calls" / "fed" / "missed.csv")
              if a - timedelta(days=14) <= date.fromisoformat(m["statement_date"]) <= b]
    ai_on = bool(yaml.safe_load((ROOT / "config" / "system.yaml").read_text()).get("ai_layer"))
    parts = calls + [f"missed statement {m} (too old for a call)" for m in missed]
    txt = "; ".join(parts) if parts else "no Fed call in or near this week"
    txt += f". The bot used a call on: {', '.join(d for d, _ in used)}" if used else ". The bot used no call this week"
    return txt + f" (ai_layer is {'on' if ai_on else 'off'})."


# ======================= monthly =======================
def tested_stats(sleeve: dict) -> dict | None:
    from . import account as A
    from . import backtest as B
    from . import bench as BN
    for c in BN.candidates():
        if BN.same_rules(c["sleeve"], sleeve):
            a, b = c["corr_start"], c["corr_end"]
            bars = BN.all_bars(A.load_system(), [sleeve["ticker"]], S.load().test_end)
            t = sleeve["ticker"]
            res = B.run({t: bars[t]}, A.family_fn(sleeve["family"]), kind="sleeve", ticker=t,
                        params={"ticker": t, **A.sleeve_params(sleeve)}, start=a, end=b,
                        name=A.family_fn(sleeve["family"]).__name__, cash_ticker="")
            tr = res.trades
            months = (pd.Timestamp(b) - pd.Timestamp(a)).days / 30.44
            return {"window": f"{a} to {b}", "per_month": len(tr) / months, "win_rate": float((tr["ret"] > 0).mean()) if len(tr) else None,
                    "avg": float(tr["ret"].mean()) if len(tr) else None}
    return None


def monthly(key: str, ls: date, status_fn=None) -> dict:
    from . import kill
    a, b = month_bounds(key)
    fs = first_session(ls)
    live_days = [d for d in trading_days(max(a, fs), b)]
    title = f"# Monthly review, {a:%B %Y}"
    path = REPORTS / "monthly" / f"{key}.md"
    out = {"key": key, "path": _rel(path)}
    st = (status_fn or _status)()
    if len(live_days) < SHORT_MONTH_DAYS:
        L = [title, f"A short month: the bot was live for {len(live_days)} trading days (from {fs}), fewer than {SHORT_MONTH_DAYS}.",
             "Too few to compare with testing; each sleeve keeps its status from config/review_rules.yaml.", "",
             "## Status", "", *[f"- {s['name']}: {s['status']} ({s['why']})" for s in st["sleeves"]], "",
             "## Kill lines", "", *kill_lines_md(st), ""]
        out.update(text="\n".join(L + [FOR_LATER, "", NO_IDEAS, ""]), status="short", sleeves=st["sleeves"])
        return out
    sysd = yaml.safe_load((ROOT / "config" / "system.yaml").read_text())
    rows = []
    for s in st["sleeves"]:
        sl = next(x for x in sysd["sleeves"] if x["name"] == s["name"])
        tr = [t for t in kill.closed_trades(s["name"]) if a <= date.fromisoformat(t["exit_date"]) <= b]
        entries = [t for t in kill.closed_trades(s["name"]) if a <= date.fromisoformat(t["entry_date"]) <= b]
        rets = [float(t["ret"]) for t in tr]
        ts = tested_stats(sl) or {}
        rows.append({**s, "month_entries": len(entries), "month_closed": len(rets),
                     "win_rate": (sum(x > 0 for x in rets) / len(rets)) if rets else None,
                     "avg": (sum(rets) / len(rets)) if rets else None, "tested": ts})
    def pct(v): return "-" if v is None else f"{v:.1%}"
    L = [title,
         f"{len(live_days)} live trading days. " + "; ".join(f"{r['name']}: {r['month_entries']} trades, {r['status']}" for r in rows) + ".",
         "Statuses by config/review_rules.yaml; no sleeve comes out for one losing month on its own.", "",
         "## Live against testing", "",
         "| Sleeve | Trades this month (tested per month) | Win rate live (tested) | Average trade live (tested) | Drawdown vs kill line | Status |",
         "|---|---|---|---|---|---|"]
    for r in rows:
        t = r["tested"]
        L.append(f"| {r['name']} | {r['month_entries']} ({t.get('per_month', 0):.2f}) | {pct(r['win_rate'])} ({pct(t.get('win_rate'))}) | "
                 f"{pct(r['avg'])} ({pct(t.get('avg'))}) | {r['drawdown']:.1%} vs {r['line']:.1%} | {r['status']}: {r['why']} |")
    L += ["", "Tested numbers are each sleeve's own backtest on its tested window (training + locked test, or the re-pick's pick window + recent year).", ""]
    out.update(text="\n".join(L + [FOR_LATER, "", NO_IDEAS, ""]), status="done", sleeves=rows)
    return out


# ======================= quarterly =======================
def quarterly(key: str, today: date, run_repick=None) -> dict:
    from . import account as A
    from . import bench as BN
    from . import rotate as R
    a, b = quarter_bounds(key)
    last = max(trading_days(a, b))
    path = REPORTS / "quarterly" / f"{key}.md"
    out = {"key": key, "path": _rel(path), "as_of": str(last)}
    rp = ROOT / "results" / "repick" / f"{last}.json"
    log = (run_repick or _run_repick)(last)
    if not rp.exists():
        raise RuntimeError(f"src.repick --as-of {last} wrote no results/repick/{last}.json: {log[-300:]}")
    res = json.loads(rp.read_text())
    if res["last_bar"] < str(last):
        raise RuntimeError(f"the data only reaches {res['last_bar']}, not {last}: pending until it does")
    system = A.load_system()
    live = [s for s in system["sleeves"] if s.get("enabled", True)]
    roster = res["roster"]
    keep = [s for s in live if any(BN.same_rules(s, x) for x in roster)]
    retire = [s for s in live if s not in keep]
    add = [x for x in roster if not any(BN.same_rules(s, x) for s in live)]
    BN.build(system)                                              # the new roster is on the bench now
    bench = BN.load()
    if retire:
        try:
            order = R.lowest_live(system)[0]
            retire.sort(key=lambda s: s["name"] != order)
        except Exception:                                        # noqa: BLE001
            pass
    pairs, notes = [], []
    for i, x in enumerate(add):
        if i >= len(retire):
            notes.append(f"{x['name']} is on the roster but every sleeve slot is taken: adding a sleeve without retiring one "
                         f"is a rule change, so it's only listed under For later")
            continue
        row = bench[bench.sleeve == x["name"]]
        if row.empty:
            notes.append(f"{x['name']} isn't on the bench after the rebuild"); continue
        cks = R.checks(system, retire[i]["name"], row.iloc[0])
        cmd = f'.\\.venv\\Scripts\\python -m src.rotate --retire "{retire[i]["name"]}" --add "{x["name"]}" --yes'
        pairs.append({"retire": retire[i]["name"], "add": x["name"], "checks": cks, "pass": all(c["pass"] for c in cks),
                      "command": cmd if all(c["pass"] for c in cks) else ""})
    for s in retire[len(add):]:
        notes.append(f"{s['name']} isn't on the roster but there's no roster sleeve to swap in; it stays until you decide")
    n_ok = sum(p["pass"] for p in pairs)
    L = [f"# Quarterly review, {key}",
         f"Re-pick as of {last}: roster {', '.join(x['name'] for x in roster) or 'empty'}; live {', '.join(s['name'] for s in live)}.",
         (f"{n_ok} swap{'s' if n_ok != 1 else ''} pass every check and wait for your yes; nothing was changed."
          if pairs else "No swap proposed: " + ("the roster matches the live sleeves." if not notes else "see the notes.")), ""]
    for p in pairs:
        L += [f"## Retire {p['retire']}, add {p['add']}", ""]
        L += [f"- [{'pass' if c['pass'] else 'FAIL'}] {c['check']}: {c['detail']}" for c in p["checks"]]
        L += ["", "To make it, after your yes:" if p["pass"] else "Not proposed: a check failed.", ""]
        if p["pass"]:
            L += ["```powershell", p["command"], "```", ""]
    if len([p for p in pairs if p["pass"]]) > 1:
        L += ["Each command reruns its checks against config/system.yaml as it is then, so a second swap is checked "
              "with the first one in place before anything changes.", ""]
    if notes:
        L += ["## Notes", ""] + [f"- {n}" for n in notes] + [""]
    later = [n for n in notes if "rule change" in n]
    L += [FOR_LATER, ""] + ([f"- {n}" for n in later] or [NO_IDEAS]) + [""]
    out.update(text="\n".join(L), status="proposal" if n_ok else "no change", pairs=pairs, notes=notes, roster=[x["name"] for x in roster])
    return out


def _run_repick(last: date) -> str:
    p = subprocess.run([sys.executable, "-m", "src.repick", "--as-of", str(last)], cwd=ROOT, capture_output=True, text=True, timeout=3600)
    return (p.stdout or "") + (p.stderr or "")


# ======================= the run =======================
def approvals(st: dict) -> None:
    from . import kill
    done = [r["what"] for r in kill.kill_rows()]
    for k, p in st["quarterly"]["proposals"].items():
        if p.get("status") == "waiting for your yes":
            ok = [x for x in p["pairs"] if x["pass"] and any(w.startswith(f"swapped {x['retire']} out, {x['add']} in") for w in done)]
            if ok and len(ok) == sum(x["pass"] for x in p["pairs"]):
                p["status"] = "approved"


def due_dates(st: dict, today: date) -> dict:
    ls, _ = live_since()
    nxt_sat = saturday_on_or_after(today + timedelta(days=1))
    out = {"weekly": {"next": str(nxt_sat), "report": f"reports/weekly/{nxt_sat}.md"}}
    if ls is None:
        out["monthly"] = out["quarterly"] = {"next": "after the bot's first live month", "report": "-"}
        return out
    fs = first_session(ls)
    m = month_key(fs)
    while m in st["monthly"]["done"]:
        m = next_month(m)
    if m in st["monthly"]["pending"] or month_bounds(m)[1] < today:
        out["monthly"] = {"next": f"pending since {st['monthly']['pending'].get(m, {}).get('since', today)}", "report": f"reports/monthly/{m}.md"}
    else:
        d = saturday_on_or_after(month_bounds(m)[1] + timedelta(days=1))
        out["monthly"] = {"next": str(d), "report": f"reports/monthly/{m}.md"}
    q = quarter_key(fs)
    while q in st["quarterly"]["done"]:
        q = next_quarter(q)
    if q in st["quarterly"]["pending"] or quarter_bounds(q)[1] < today:
        out["quarterly"] = {"next": f"pending since {st['quarterly']['pending'].get(q, {}).get('since', today)}", "report": f"reports/quarterly/{q}.md"}
    else:
        d = saturday_on_or_after(quarter_bounds(q)[1] + timedelta(days=1))
        out["quarterly"] = {"next": str(d), "report": f"reports/quarterly/{q}.md"}
    return out


def monthly_note(due: dict, ls: date | None) -> list[str]:
    out = [f"- Weekly: next {due['weekly']['next']}."]
    if ls is None:
        return out + ["- Monthly and quarterly: first due after the bot's first live month."]
    fs = first_session(ls)
    for part in ("monthly", "quarterly"):
        rep = due[part]["report"]
        extra = ""
        if part == "monthly":
            key = Path(rep).stem
            if key == month_key(fs):
                n = len(trading_days(fs, month_bounds(key)[1]))
                if n < SHORT_MONTH_DAYS:
                    extra = f" It will be a short report: {n} live trading days from {fs}, fewer than {SHORT_MONTH_DAYS}."
        else:
            key = Path(rep).stem
            last = max(trading_days(*quarter_bounds(key)))
            extra = f" It runs `python -m src.repick --as-of {last}` and proposes any swap for your yes."
        out.append(f"- {part.capitalize()}: due {due[part]['next']} ({rep}).{extra}")
    return out


def _rel(p: Path) -> str:
    try:
        return str(p.relative_to(ROOT))
    except ValueError:
        return str(p)


def _write(rel: str, text: str) -> None:
    p = ROOT / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


def run(today: date | None = None, send: bool = True, replay_fn=None, status_fn=None, run_repick=None) -> dict:
    today = today or datetime.now(NY).date()
    st = load_state()
    ls, ls_src = live_since()
    did = {"today": str(today), "live_since": str(ls) if ls else None, "live_since_from": ls_src, "parts": []}
    messages = []
    # weekly: every run (once per week)
    w = weekly(today, replay_fn, status_fn)
    if w["key"] in st["weekly"]["done"] and st["weekly"]["done"][w["key"]].get("status") == "done":
        did["parts"].append({"part": "weekly", "status": f"already done for the week ending {w['key']}",
                             "path": st["weekly"]["done"][w["key"]]["path"]})
    else:
        st["weekly"]["done"][w["key"]] = {"path": w["path"], "status": w["status"], "at": str(today), "lines": w["lines"]}
        st["weekly"]["latest"] = w["key"]
        did["parts"].append({"part": "weekly", "status": w["status"], "path": w["path"]})
        messages.append(w["text"])
    # monthly: every past month the bot was live in that isn't done
    if ls is not None:
        m = month_key(first_session(ls))
        while month_bounds(m)[1] < today:
            if m not in st["monthly"]["done"]:
                try:
                    r = monthly(m, ls, status_fn)
                    _write(r["path"], r["text"])
                    st["monthly"]["done"][m] = {"path": r["path"], "status": r["status"], "at": str(today),
                                                "sleeves": [{k: s[k] for k in ("name", "status", "why")} for s in r["sleeves"]]}
                    st["monthly"]["pending"].pop(m, None)
                    did["parts"].append({"part": "monthly", "status": r["status"], "path": r["path"]})
                    messages.append(r["text"])
                except Exception as e:                           # noqa: BLE001
                    st["monthly"]["pending"].setdefault(m, {"since": str(today)})["why"] = str(e)[:300]
                    did["parts"].append({"part": "monthly", "status": f"pending ({m}): {e}"})
            m = next_month(m)
        q = quarter_key(first_session(ls))
        while quarter_bounds(q)[1] < today:
            if q not in st["quarterly"]["done"]:
                try:
                    r = quarterly(q, today, run_repick)
                    _write(r["path"], r["text"])
                    st["quarterly"]["done"][q] = {"path": r["path"], "status": r["status"], "at": str(today)}
                    st["quarterly"]["pending"].pop(q, None)
                    st["quarterly"]["proposals"][q] = {"as_of": r["as_of"], "path": r["path"], "pairs": r["pairs"], "notes": r["notes"],
                                                       "status": "waiting for your yes" if r["status"] == "proposal" else "nothing to approve"}
                    did["parts"].append({"part": "quarterly", "status": r["status"], "path": r["path"]})
                    messages.append(r["text"])
                except Exception as e:                           # noqa: BLE001
                    st["quarterly"]["pending"].setdefault(q, {"since": str(today)})["why"] = str(e)[:300]
                    did["parts"].append({"part": "quarterly", "status": f"pending ({q}): {e}"})
            q = next_quarter(q)
    approvals(st)
    due = due_dates(st, today)
    for part in ("monthly", "quarterly"):
        if not any(p["part"] == part for p in did["parts"]):
            first = "first due" if not st[part]["done"] else "next due"
            did["parts"].append({"part": part, "status": f"not due yet: {first} {due[part]['next']}", "path": due[part]["report"]})
    did["due"] = due
    if w["text"] in messages:
        ms = monthly_note(due, ls)
        w["text"] = w["text"].replace(FOR_LATER, "## Next parts\n\n" + "\n".join(ms) + "\n\n" + FOR_LATER, 1)
        messages[messages.index(next(t for t in messages if t.startswith("# Weekly")))] = w["text"]
        _write(w["path"], w["text"])
    st["runs"].append({"at": datetime.now(NY).isoformat(timespec="seconds"), "today": str(today),
                       "parts": [f"{p['part']}: {p['status']}" for p in did["parts"]]})
    st["due"] = due
    save_state(st)
    sent = []
    if send:
        from .notify import send as tg
        for t in messages:
            sent.append(tg("auto_trader review\n" + "\n".join(t.splitlines()[:3]).replace("# ", "")))
    did["sent"] = sent
    section(st)
    return did


# ======================= dashboard section 13_reviews =======================
def _e(x) -> str:
    import html
    return html.escape(str(x))


def section(st: dict | None = None, rebuild: bool = True) -> None:
    st = st or load_state()
    wk = st["weekly"]["done"].get(st["weekly"].get("latest", ""), {})
    wrows = "".join(f"<tr><th style='text-align:left;width:30%'>{_e(k)}</th><td style='text-align:left;white-space:normal'>{_e(v)}</td></tr>"
                    for k, v in wk.get("lines", {}).items()) or "<tr><td>No weekly review yet.</td></tr>"
    try:
        ks = _status()["sleeves"]
        srows = "".join(f"<tr><td style='text-align:left'>{_e(s['name'])}</td><td><b>{_e(s['status'])}</b></td>"
                        f"<td style='text-align:left;white-space:normal'>{_e(s['why'])}</td></tr>" for s in ks)
    except Exception as e:                                       # noqa: BLE001
        srows = f"<tr><td colspan='3'>not read: {_e(e)}</td></tr>"
    props = st["quarterly"]["proposals"]
    if props:
        k = sorted(props)[-1]; p = props[k]
        prow = "".join(f"<tr><td>{_e(k)}</td><td style='text-align:left'>{_e(x['retire'])}</td><td style='text-align:left'>{_e(x['add'])}</td>"
                       f"<td>{'all pass' if x['pass'] else 'a check failed'}</td><td>{_e(p['status'])}</td>"
                       f"<td style='text-align:left;white-space:normal;font-family:var(--mono,monospace);font-size:12px'>{_e(x['command'])}</td></tr>"
                       for x in p["pairs"]) or f"<tr><td>{_e(k)}</td><td colspan='5' style='text-align:left'>{_e(p['status'])}: no swap</td></tr>"
    else:
        prow = f"<tr><td colspan='6' style='text-align:left'>No quarterly review yet. First due {_e(st.get('due', {}).get('quarterly', {}).get('next', '-'))}.</td></tr>"
    due = st.get("due", {})
    def last(part):
        d = st[part]["done"]
        return max(d) if d else "never"
    drows = "".join(f"<tr><th style='text-align:left'>{p}</th><td>{_e(last(p))}</td><td>{_e(due.get(p, {}).get('next', '-'))}</td>"
                    f"<td style='text-align:left'>{_e(due.get(p, {}).get('report', '-'))}</td></tr>" for p in ("weekly", "monthly", "quarterly"))
    out = f"""<section class="panel" id="rev_week">
  <h2>This week's review</h2>
  <p class="sub">From reports/weekly, written by the Saturday review. Week ending {_e(st['weekly'].get('latest', '-'))}.</p>
  <table class='assets' style='width:100%'><tbody>{wrows}</tbody></table>
</section>
<section class="panel" id="rev_status">
  <h2>Each live sleeve's status</h2>
  <p class="sub">keep, watch, review or out, by config/review_rules.yaml.</p>
  <table class='assets' style='width:100%'><thead><tr><th style='text-align:left'>Sleeve</th><th>Status</th><th style='text-align:left'>Why</th></tr></thead><tbody>{srows}</tbody></table>
</section>
<section class="panel" id="rev_quarter">
  <h2>Latest quarterly proposal</h2>
  <p class="sub">Swaps from the re-pick, checked by src/rotate.py as a dry run. Nothing changes until you say yes.</p>
  <table class='assets' style='width:100%'><thead><tr><th>Quarter</th><th style='text-align:left'>Retire</th><th style='text-align:left'>Add</th><th>Checks</th><th>Approved</th><th style='text-align:left'>Command</th></tr></thead><tbody>{prow}</tbody></table>
</section>
<section class="panel" id="rev_due">
  <h2>When each part is next due</h2>
  <p class="sub">The review runs every Saturday at 9:00 am and does whichever parts are due.</p>
  <table class='assets' style='width:100%'><thead><tr><th style='text-align:left'>Part</th><th>Last done</th><th>Next due</th><th style='text-align:left'>Report</th></tr></thead><tbody>{drows}</tbody></table>
</section>
"""
    SECTION.write_text(out, encoding="utf-8")
    if rebuild:
        try:
            sys.path.insert(0, str(ROOT / "dashboard"))
            import build
            build.build()
        except Exception as e:                                   # noqa: BLE001
            print("dashboard not rebuilt:", e)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.review")
    ap.add_argument("--today", type=date.fromisoformat)
    ap.add_argument("--no-send", action="store_true")
    a = ap.parse_args(argv)
    try:
        r = run(a.today, send=not a.no_send)
    except Exception as e:                                       # noqa: BLE001
        traceback.print_exc()
        try:
            from .notify import send
            send(f"auto_trader review failed: {e}")
        except Exception:                                        # noqa: BLE001
            pass
        return 1
    print(json.dumps(r, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
