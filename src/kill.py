"""Kill lines and sleeve status (Prompt 12).

config/kill_rules.yaml holds the lines, each with the tested drawdown behind it:
  a sleeve is switched off when its live drawdown (on its own money) is deeper than 2x its worst
  tested max drawdown (the worse of training and the locked test; for a re-pick sleeve, of its pick
  window and recent year);
  the core: when the account's drawdown since the bot started is deeper than 1.5x the core's worst
  tested drawdown, alert and stop new sleeve entries; the core keeps running. Only you change the core.

The evening run calls check() after reconcile (and the day's data) and before signals. A sleeve
past its line gets enabled: false in config/system.yaml, the run closes it at the next open, the
change goes into logs/changes.csv and you get an alert. The core line latches: new sleeve entries
stay stopped until you run `python -m src.kill core-resume`.

    python -m src.kill lines          write config/kill_rules.yaml from the live sleeves
    python -m src.kill status         each live sleeve's drawdown, line and status (from logs/)
    python -m src.kill section        write dashboard section 12_kill
    python -m src.kill core-resume    lift the core line's stop on new sleeve entries (you only)
"""
from __future__ import annotations

import csv
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

from . import settings as S

ROOT = S.ROOT
LOGS = ROOT / "logs"
KILL = ROOT / "config" / "kill_rules.yaml"
REVIEW = ROOT / "config" / "review_rules.yaml"
SYSTEM = ROOT / "config" / "system.yaml"
CHANGES = LOGS / "changes.csv"
TRADES = LOGS / "sleeve_trades.csv"
STATUS = LOGS / "kill_status.json"
NY = ZoneInfo("America/New_York")
SLEEVE_MULTIPLE = 2.0
CORE_MULTIPLE = 1.5
BOT_STARTED = "2026-12-17"          # the first paper run (orders for 2026-12-18)
CHANGE_COLS = ["date", "what", "why", "tests", "by"]
TRADE_COLS = ["sleeve", "ticker", "entry_date", "entry_price", "exit_date", "exit_price", "how", "ret"]


# ======================= the lines =======================
def tested_numbers(sleeve: dict) -> dict:
    """The tested drawdowns behind a sleeve's line: its Prompt 4 row, else its bench row."""
    from . import bench
    for c in bench.candidates():
        if bench.same_rules(c["sleeve"], sleeve):
            first = "training" if c["source"] in ("P4", "P4b") else "pick_window"
            second = "locked_test" if c["source"] in ("P4", "P4b") else "recent_year"
            return {"source": c["source"], first + "_max_dd": round(float(c["first_max_dd"]), 4),
                    second + "_max_dd": round(float(c["second_max_dd"]), 4),
                    "worst_tested_dd": round(min(c["first_max_dd"], c["second_max_dd"]), 4),
                    "tested_trades_per_year": round(float(c["trades_per_year"]), 2)}
    raise KeyError(f"{sleeve['name']}: no tested row with these exact rules")


def core_numbers() -> dict:
    c = json.loads((ROOT / "results" / "core.json").read_text())
    tr, te = float(c["step3_train"]["max_drawdown"]), float(c["step5_locked_test"]["max_drawdown"])
    return {"source": "results/core.json", "training_max_dd": round(tr, 4), "locked_test_max_dd": round(te, 4),
            "worst_tested_dd": round(min(tr, te), 4)}


def build_lines(sysd: dict, live_since: dict | None = None) -> dict:
    live_since = live_since or {}
    core = core_numbers()
    out = {"sleeve_multiple": SLEEVE_MULTIPLE, "core_multiple": CORE_MULTIPLE, "bot_started": BOT_STARTED,
           "core": {**core, "line": round(CORE_MULTIPLE * core["worst_tested_dd"], 4),
                    "action": "alert and stop new sleeve entries; the core keeps running"},
           "sleeves": []}
    for s in sysd.get("sleeves", []):
        if not s.get("enabled", True):
            continue
        t = tested_numbers(s)
        out["sleeves"].append({"name": s["name"], **t, "line": round(SLEEVE_MULTIPLE * t["worst_tested_dd"], 4),
                               "live_since": live_since.get(s["name"], BOT_STARTED),
                               "action": "enabled: false in config/system.yaml, closed at the next open"})
    return out


def write_lines(lines: dict, path: Path | None = None) -> None:
    path = path or KILL
    head = ("# Kill lines (Prompt 12). Written by `python -m src.kill lines` from the tested drawdowns;\n"
            "# src/rotate.py adds a line when you say yes to a swap. Drawdowns are fractions (-0.32 = -32%).\n"
            "# A sleeve: off when its live drawdown on its own money is deeper than sleeve_multiple x its worst\n"
            "#   tested max drawdown (the worse of training and the locked test; re-pick: pick window and recent year).\n"
            "# The core: when the account's drawdown since bot_started is deeper than core_multiple x the core's\n"
            "#   worst tested drawdown, alert and stop new sleeve entries. The core keeps running; only you change it.\n")
    path.write_text(head + yaml.safe_dump(lines, sort_keys=False, width=200))


def load_lines(path: Path | None = None) -> dict:
    path = path or KILL
    return yaml.safe_load(path.read_text())


# ======================= live drawdowns =======================
def sleeve_curve(close: pd.Series, trades: list[dict], since) -> pd.Series:
    """A sleeve's equity on its own money (1.0 at go-live), all in while in a trade, marked at closes.
    trades: entry_date, entry_price, exit_date (None = still open), exit_price."""
    idx = close.index[close.index >= pd.Timestamp(since)]
    if not len(idx):
        return pd.Series(dtype=float)
    mult = pd.Series(1.0, index=idx)
    for t in trades:
        e = pd.Timestamp(t["entry_date"])
        x = pd.Timestamp(t["exit_date"]) if t.get("exit_date") else None
        prev = float(t["entry_price"])
        for d in idx[(idx >= e) & ((idx < x) if x is not None else True)]:
            mult[d] *= float(close[d]) / prev
            prev = float(close[d])
        if x is not None:
            at = idx[idx >= x]
            d = at[0] if len(at) else idx[-1]
            mult[d] *= float(t["exit_price"]) / prev
    return mult.cumprod()


def dd_now(eq: pd.Series) -> tuple[float, float]:
    """(drawdown now, deepest drawdown so far)."""
    if eq is None or not len(eq):
        return 0.0, 0.0
    dd = eq / eq.cummax() - 1
    return float(dd.iloc[-1]), float(dd.min())


def closed_trades(name: str | None = None, path: Path | None = None) -> list[dict]:
    path = path or TRADES
    if not path.exists():
        return []
    rows = list(csv.DictReader(path.open()))
    return [r for r in rows if name is None or r["sleeve"] == name]


def live_trades(name: str, book: dict | None, path: Path | None = None) -> list[dict]:
    tr = closed_trades(name, path)
    if book and book.get("in_trade") and book.get("entry_price"):
        tr.append({"entry_date": book["entry_date"], "entry_price": book["entry_price"], "exit_date": None})
    return tr


def account_curve(equity_now: float | None, today, runs: Path | None = None) -> pd.Series:
    runs = runs or LOGS / "runs.csv"
    """Paper equity at each evening run since the bot started, plus tonight's, from $100,000."""
    pts = {pd.Timestamp(BOT_STARTED) - pd.Timedelta(days=1): float(S.load().starting_money)}
    if runs.exists():
        df = pd.read_csv(runs)
        df = df[(df["mode"] == "paper") & pd.to_numeric(df["equity"], errors="coerce").notna()]
        for _, r in df.iterrows():
            pts[pd.Timestamp(r["as_of"])] = float(r["equity"])
    if equity_now is not None:
        pts[pd.Timestamp(today)] = float(equity_now)
    return pd.Series(pts).sort_index()


# ======================= status =======================
def kill_rows(path: Path | None = None) -> list[dict]:
    path = path or CHANGES
    if not path.exists():
        return []
    return list(csv.DictReader(path.open()))


def status_of(dd: float, line: float, n_trades: int, days_live: int, live_tpy: float, tested_tpy: float,
              killed: bool, review: dict | None = None) -> tuple[str, str]:
    """keep / watch / review / out, and why (config/review_rules.yaml)."""
    rv = (review or load_review())["status"]
    if killed:
        return "out", "crossed its kill line"
    if days_live >= rv["review"]["min_days_live"] and tested_tpy > 0:
        lo, hi = rv["review"]["slower_than"], rv["review"]["faster_than"]
        if live_tpy < lo * tested_tpy:
            return "review", f"trades {live_tpy:.1f}/yr live vs {tested_tpy:.1f}/yr tested (under {lo:g}x)"
        if live_tpy > hi * tested_tpy:
            return "review", f"trades {live_tpy:.1f}/yr live vs {tested_tpy:.1f}/yr tested (over {hi:g}x)"
    why = []
    if dd < rv["watch"]["past_line_fraction"] * line:
        why.append(f"drawdown {dd:.1%} is past half its line {line:.1%}")
    if n_trades < rv["watch"]["min_live_trades"]:
        why.append(f"{n_trades} live trades (under {rv['watch']['min_live_trades']})")
    if why:
        return "watch", "; ".join(why)
    return "keep", "no removal rule applies"


def load_review(path: Path | None = None) -> dict:
    path = path or REVIEW
    return yaml.safe_load(path.read_text())


def sleeve_rows(sysd: dict, closes: dict[str, pd.Series], books: dict, today, lines: dict | None = None,
                logs: Path | None = None) -> list[dict]:
    lines = lines or load_lines()
    review = load_review()
    lg = logs or LOGS
    killed = {r["what"].split(":")[0].replace("switched off ", "").strip()
              for r in kill_rows(CHANGES if logs is None else lg / "changes.csv") if r["what"].startswith("switched off")}
    out = []
    by_name = {s["name"]: s for s in sysd.get("sleeves", [])}
    for ln in lines["sleeves"]:
        s = by_name.get(ln["name"])
        if s is None:
            continue
        tr = live_trades(ln["name"], books.get(ln["name"]), TRADES if logs is None else lg / "sleeve_trades.csv")
        eq = sleeve_curve(closes[s["ticker"]], tr, ln["live_since"]) if s["ticker"] in closes else pd.Series(dtype=float)
        now, worst = dd_now(eq)
        days = (pd.Timestamp(today) - pd.Timestamp(ln["live_since"])).days
        tpy = len(tr) / (days / 365.25) if days > 0 else 0.0
        st, why = status_of(now, ln["line"], len(tr), days, tpy, ln.get("tested_trades_per_year", 0),
                            ln["name"] in killed or not s.get("enabled", True), review)
        out.append({"name": ln["name"], "ticker": s["ticker"], "enabled": bool(s.get("enabled", True)),
                    "live_since": ln["live_since"], "days_live": days, "live_trades": len(tr),
                    "live_trades_per_year": round(tpy, 2), "tested_trades_per_year": ln.get("tested_trades_per_year"),
                    "drawdown": round(now, 4), "deepest": round(worst, 4), "line": ln["line"],
                    "worst_tested_dd": ln["worst_tested_dd"], "return_since_live": round(float(eq.iloc[-1] - 1), 4) if len(eq) else 0.0,
                    "return_per_drawdown_since_live": (float(eq.iloc[-1] - 1) / abs(worst)) if len(eq) and worst < 0 else 0.0,
                    "status": st, "why": why})
    return out


# ======================= the change log and system.yaml =======================
def log_change(what: str, why: str, tests: str, by: str, when=None, path: Path | None = None) -> dict:
    path = path or CHANGES
    path.parent.mkdir(exist_ok=True)
    row = {"date": str(when or datetime.now(NY).date()), "what": what, "why": why, "tests": tests, "by": by}
    new = not path.exists()
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CHANGE_COLS)
        if new:
            w.writeheader()
        w.writerow(row)
    return row


def set_enabled(name: str, on: bool, path: Path | None = None) -> None:
    """Flips enabled: on one sleeve's line in config/system.yaml, keeping every comment."""
    path = path or SYSTEM
    lines = path.read_text().splitlines(keepends=True)
    pat = re.compile(r"\{\s*name:\s*" + re.escape(name) + r"\s*,")
    hit = [i for i, l in enumerate(lines) if pat.search(l)]
    if len(hit) != 1:
        raise ValueError(f"{name}: found {len(hit)} lines in {path.name}")
    i = hit[0]
    new = re.sub(r"enabled:\s*(true|false)", f"enabled: {'true' if on else 'false'}", lines[i])
    if new == lines[i] and f"enabled: {'true' if on else 'false'}" not in lines[i]:
        raise ValueError(f"{name}: no enabled: on its line")
    lines[i] = new
    text = "".join(lines)
    chk = next(s for s in yaml.safe_load(text)["sleeves"] if s["name"] == name)
    assert bool(chk["enabled"]) is on
    path.write_text(text)


# ======================= the evening check =======================
def check(sysd: dict, bars: dict, state: dict, equity: float, today, dry: bool, log, send=None,
          logs: Path | None = None, system_path: Path | None = None) -> dict:
    """Run by the evening run after reconcile and before signals. Edits sysd in place for a sleeve it
    switches off, so tonight's signals close it. Returns {"core_kill": bool, "killed": [...], "rows": [...]}."""
    lines = load_lines()
    closes = {t: df["close"] for t, df in bars.items()}
    rows = sleeve_rows(sysd, closes, state["books"], today, lines, logs)
    changes = CHANGES if logs is None else logs / "changes.csv"
    killed = []
    for r in rows:
        if not r["enabled"]:
            continue
        if r["drawdown"] < r["line"]:
            msg = (f"kill line: {r['name']} is {r['drawdown']:.1%} down on its own money since {r['live_since']}, past its line "
                   f"{r['line']:.1%} (2x its worst tested {r['worst_tested_dd']:.1%}); switched off, closes at the next open")
            if dry:
                log.info("[dry run] would switch off: " + msg)
            else:
                set_enabled(r["name"], False, system_path)
                log_change(f"switched off {r['name']}: enabled false in config/system.yaml",
                           f"live drawdown {r['drawdown']:.2%} past its kill line {r['line']:.2%}",
                           f"worst tested max drawdown {r['worst_tested_dd']:.2%} (config/kill_rules.yaml)", "kill check", today,
                           changes)
                log.alert(msg)
                if send:
                    send("auto_trader: " + msg)
            for s in sysd["sleeves"]:
                if s["name"] == r["name"]:
                    s["enabled"] = False
            r.update(enabled=False, status="out", why="crossed its kill line")
            killed.append(r["name"])
    # the core line (latched until you lift it)
    cl = lines["core"]
    acct = account_curve(equity, today, None if logs is None else logs / "runs.csv")
    cdd, cworst = dd_now(acct)
    ck = state.setdefault("core_kill", {"on": False})
    if not ck.get("on") and cdd < cl["line"]:
        msg = (f"core kill line: the account is {cdd:.1%} below its high since {BOT_STARTED}, past {cl['line']:.1%} "
               f"(1.5x the core's worst tested {cl['worst_tested_dd']:.1%}); new sleeve entries stopped, the core keeps "
               f"running. Only you change the core; `python -m src.kill core-resume` lifts the stop")
        if dry:
            log.info("[dry run] would stop new sleeve entries: " + msg)
        else:
            ck.update(on=True, since=str(today), drawdown=cdd)
            log_change("stopped new sleeve entries (core kill line)", f"account drawdown {cdd:.2%} past {cl['line']:.2%}",
                       f"core worst tested drawdown {cl['worst_tested_dd']:.2%} (results/core.json)", "kill check", today, changes)
            log.alert(msg)
            if send:
                send("auto_trader: " + msg)
        core_kill = True
    else:
        core_kill = bool(ck.get("on"))
        if core_kill:
            log.info(f"core kill line: new sleeve entries still stopped since {ck.get('since')} (core-resume lifts it)")
    log.info(f"kill check: account {cdd:.1%} vs core line {cl['line']:.1%}; " +
             ", ".join(f"{r['name']} {r['drawdown']:.1%} vs {r['line']:.1%} ({r['status']})" for r in rows))
    out = {"as_of": str(today), "core": {"drawdown": round(cdd, 4), "deepest": round(cworst, 4), "line": cl["line"],
                                         "worst_tested_dd": cl["worst_tested_dd"], "stopped_entries": core_kill},
           "sleeves": rows, "killed": killed, "core_kill": core_kill}
    if not dry:
        (STATUS if logs is None else logs / "kill_status.json").write_text(json.dumps(out, indent=2, default=str))
    return out


def status_now(today=None) -> dict:
    """From logs/ and the saved bars, without the broker."""
    from . import account as A
    from .data import load_bars
    cfg = S.load()
    sysd = A.load_system()
    today = today or datetime.now(NY).date()
    state = json.loads((LOGS / "state.json").read_text()) if (LOGS / "state.json").exists() else {"books": {}}
    ticks = [s["ticker"] for s in sysd["sleeves"]]
    bars = load_bars(ticks, cfg.data_start, today)
    rows = sleeve_rows(sysd, {t: df["close"] for t, df in bars.items()}, state["books"], today)
    eq = state.get("equity")
    cdd, cworst = dd_now(account_curve(eq, today))
    return {"as_of": str(today), "core": {"drawdown": cdd, "deepest": cworst, "line": load_lines()["core"]["line"],
                                          "stopped_entries": bool(state.get("core_kill", {}).get("on"))}, "sleeves": rows}


# ======================= dashboard section 12_kill =======================
SECTION = ROOT / "dashboard" / "sections" / "12_kill.html"


def _e(x) -> str:
    import html
    return html.escape(str(x))


def section(st: dict | None = None, rebuild: bool = True) -> None:
    from . import bench as BN
    st = st or status_now()
    rows = st["sleeves"]
    core = st["core"]
    labels = [r["name"] for r in rows] + ["core (account)"]
    used = [100 * r["drawdown"] / r["line"] for r in rows] + [100 * core["drawdown"] / core["line"]]
    tips = [f"{r['name']}: {r['drawdown']:.1%} live drawdown vs kill line {r['line']:.1%} (2x worst tested {r['worst_tested_dd']:.1%})"
            for r in rows] + [f"account: {core['drawdown']:.1%} since {BOT_STARTED} vs core line {core['line']:.1%}"]
    colors = ["#0f766e"] * len(rows) + ["#a16207"]
    chart = {"labels": labels, "values": [round(u, 2) for u in used], "tips": tips, "colors": colors}
    srows = "".join(
        f"<tr><td style='text-align:left'>{_e(r['name'])}</td><td>{_e(r['live_since'])}</td><td>{r['live_trades']}</td>"
        f"<td>{r['live_trades_per_year']:.1f} / {r['tested_trades_per_year']:.1f}</td><td>{r['drawdown']:.1%}</td>"
        f"<td>{r['line']:.1%}</td><td><b>{_e(r['status'])}</b></td><td style='text-align:left;white-space:normal'>{_e(r['why'])}</td></tr>"
        for r in rows)
    b = BN.load()
    ccols = [c for c in b.columns if c.startswith("corr ")]
    brows = "".join(
        f"<tr><td style='text-align:left'>{_e(r.sleeve)}</td><td>{_e(r.source)}</td>"
        f"<td style='text-align:left;white-space:normal;font-size:12px'>{_e(r.rules)}</td>"
        f"<td>{r.return_per_drawdown:.2f} ({_e(r.rpd_window)})</td><td>{r.result_return:.1%} / {r.result_max_dd:.1%}</td>"
        f"<td>{r.result_return_per_drawdown:.2f} ({_e(r.result_window)})</td><td>{r.corr_core:.2f}</td>"
        + "".join(f"<td>{r[c]:.2f}</td>" for c in ccols) + "</tr>" for _, r in b.iterrows())
    bhead = "".join(f"<th>Corr {_e(c[5:])}</th>" for c in ccols)
    dr = ROOT / "results" / "rotate_dry_run.json"
    dry = json.loads(dr.read_text()) if dr.exists() else None
    dtxt = (f"Rotation dry run: retire {dry['retire']}, add {dry['add']} (nothing changed)." if dry and dry.get("add")
            else f"Rotation dry run: {dry['result']}." if dry else "")
    ch = kill_rows()
    crows = "".join(f"<tr><td>{_e(c['date'])}</td><td style='text-align:left;white-space:normal'>{_e(c['what'])}</td>"
                    f"<td style='text-align:left;white-space:normal'>{_e(c['why'])}</td>"
                    f"<td style='text-align:left;white-space:normal'>{_e(c['tests'])}</td><td>{_e(c['by'])}</td></tr>" for c in ch) \
        or "<tr><td colspan='5' style='text-align:left'>No changes yet.</td></tr>"
    stop = " New sleeve entries are stopped by the core line." if core.get("stopped_entries") else ""
    out = f"""<section class="panel" id="kill_lines">
  <h2>Kill lines: how much of each line is used</h2>
  <p class="sub">Live drawdown as a % of its kill line on {_e(st['as_of'])}; 100% switches a sleeve off. <span style='color:#a16207;font-weight:700'>Core</span>: account since {BOT_STARTED}.{stop}</p>
  <div class="chart" id="kill_chart"></div>
</section>
<section class="panel" id="kill_status">
  <h2>Sleeve status</h2>
  <p class="sub">keep, watch, review or out, by config/review_rules.yaml. Never because of one bad week or one losing month.</p>
  <table class='assets' style='width:100%'><thead><tr><th style='text-align:left'>Sleeve</th><th>Live since</th><th>Live trades</th>
  <th>Trades/yr live / tested</th><th>Drawdown</th><th>Kill line</th><th>Status</th><th style='text-align:left'>Why</th></tr></thead><tbody>{srows}</tbody></table>
</section>
<section class="panel" id="kill_bench">
  <h2>The bench: {len(b)} tested sleeves not in the account</h2>
  <p class="sub">Sorted by locked test or recent year return per drawdown. {_e(dtxt)}</p>
  <div style="max-height:520px;overflow:auto"><table class='assets' style='width:100%'><thead><tr><th style='text-align:left'>Sleeve</th><th>From</th>
  <th style='text-align:left'>Rules</th><th>Return/DD tested</th><th>Result return / max DD</th><th>Result return/DD</th><th>Corr core</th>{bhead}</tr></thead>
  <tbody>{brows}</tbody></table></div>
</section>
<section class="panel" id="kill_changes">
  <h2>Change log</h2>
  <p class="sub">Every change to the sleeves from logs/changes.csv: the date, what, why and the tests behind it.</p>
  <table class='assets' style='width:100%'><thead><tr><th>Date</th><th style='text-align:left'>What</th><th style='text-align:left'>Why</th>
  <th style='text-align:left'>Tests</th><th>By</th></tr></thead><tbody>{crows}</tbody></table>
</section>
<script>addEventListener('load',()=>{{dash.barChart('kill_chart',{json.dumps(chart)});}});</script>
"""
    SECTION.write_text(out, encoding="utf-8")
    if rebuild:
        try:
            sys.path.insert(0, str(ROOT / "dashboard"))
            import build
            build.build()
        except Exception as e:                                       # noqa: BLE001
            print("dashboard not rebuilt:", e)


def main(argv=None) -> int:
    a = (argv if argv is not None else sys.argv[1:]) or ["status"]
    if a[0] == "lines":
        from . import account as A
        old = {s["name"]: s["live_since"] for s in (load_lines()["sleeves"] if KILL.exists() else [])}
        ln = build_lines(A.load_system(), old)
        write_lines(ln)
        print(yaml.safe_dump(ln, sort_keys=False, width=200))
        print(f"kill lines: {len(ln['sleeves']) + 1} -> {KILL.relative_to(ROOT)}")
    elif a[0] == "status":
        st = status_now()
        print(f"core: account {st['core']['drawdown']:.1%} (deepest {st['core']['deepest']:.1%}) vs line {st['core']['line']:.1%}"
              + ("; new sleeve entries STOPPED" if st["core"]["stopped_entries"] else ""))
        for r in st["sleeves"]:
            print(f"{r['name']}: {r['drawdown']:.1%} vs line {r['line']:.1%}, {r['live_trades']} live trades -> {r['status']} ({r['why']})")
    elif a[0] == "section":
        section()
        print(f"wrote {SECTION.relative_to(ROOT)}")
    elif a[0] == "core-resume":
        sf = LOGS / "state.json"
        st = json.loads(sf.read_text())
        if not st.get("core_kill", {}).get("on"):
            print("the core line hasn't stopped anything"); return 0
        st["core_kill"] = {"on": False, "lifted": str(datetime.now(NY).date())}
        sf.write_text(json.dumps(st, indent=2, default=str))
        log_change("lifted the core kill line's stop on new sleeve entries", "you ran core-resume", "", "you")
        print("new sleeve entries allowed again from the next evening run")
    else:
        print(__doc__); return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
