"""Prompt 10: the Fed check. The fixed steps of the fed-check skill (.claude/skills/fed-check/SKILL.md).
The only step that isn't here is the call itself, which a fresh helper makes from the message file.

    python -m src.fed_check prepare [--practice]       find the statement, decide, write the helper's message
    python -m src.fed_check save --reply FILE --model "..." [--practice]
                                                       check the reply, save the call once, message me, rebuild 10_fed
    python -m src.fed_check report                     rebuild dashboard section 10_fed only

Rules (Prompt 10): each statement gets one call, ever (calls/fed/<statement date>.json, never overwritten).
A statement more than 5 trading days old with no call is missed: one row in calls/fed/missed.csv and one
alert, the first time; a late call is never backdated. Practice calls go to calls/practice, which the bot
never reads. This never edits config/system.yaml or any rule file and never places orders.
"""
from __future__ import annotations

import argparse
import csv
import html
import json
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from . import account as A
from . import settings as S
from . import signals
from .fed_calls import check, instructions
from .fed_download import CAL, get, statement_links, statement_text
from .fed_redact import redact

ROOT = S.ROOT
NY = ZoneInfo("America/New_York")
FED_TXT = ROOT / "data" / "fed"
CALLS = ROOT / "calls" / "fed"
PRACTICE = ROOT / "calls" / "practice"
MISSED = CALLS / "missed.csv"
LOGS = ROOT / "logs"
PENDING = LOGS / "fed_pending.json"
MESSAGE = LOGS / "fed_message.txt"
SECTION = ROOT / "dashboard" / "sections" / "10_fed.html"
MAX_AGE = 5                       # trading days
AI_MD = ROOT / "reports" / "ai_layer.md"


# ---------------- trading days (NYSE holidays by rule; no keys needed) ----------------
def _nth_weekday(y, m, wd, n):
    d = date(y, m, 1)
    d += timedelta(days=(wd - d.weekday()) % 7)
    return d + timedelta(weeks=n - 1)


def _last_weekday(y, m, wd):
    d = date(y, m + 1, 1) - timedelta(days=1) if m < 12 else date(y, 12, 31)
    return d - timedelta(days=(d.weekday() - wd) % 7)


def _easter(y):
    a, b, c = y % 19, y // 100, y % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * l) // 451
    mo = (h + l - 7 * m + 114) // 31
    return date(y, mo, (h + l - 7 * m + 114) % 31 + 1)


def _observed(d):
    return d - timedelta(days=1) if d.weekday() == 5 else d + timedelta(days=1) if d.weekday() == 6 else d


def holidays(y: int) -> set[date]:
    h = {_nth_weekday(y, 1, 0, 3), _nth_weekday(y, 2, 0, 3), _easter(y) - timedelta(days=2),
         _last_weekday(y, 5, 0), _observed(date(y, 7, 4)), _nth_weekday(y, 9, 0, 1),
         _nth_weekday(y, 11, 3, 4), _observed(date(y, 12, 25))}
    if y >= 2022:
        h.add(_observed(date(y, 6, 19)))
    ny = date(y, 1, 1)
    if ny.weekday() != 5:                      # NYSE doesn't close the Friday before a Saturday New Year
        h.add(_observed(ny))
    return h


def is_trading_day(d: date) -> bool:
    return d.weekday() < 5 and d not in holidays(d.year)


def age_trading_days(statement: date, today: date) -> int:
    """Trading days after the statement day, up to and including today (0 on the statement day)."""
    n, d = 0, statement
    while d < today:
        d += timedelta(days=1)
        n += is_trading_day(d)
    return n


def session_opens(first: date, last: date) -> list[datetime]:
    out, d = [], first
    while d <= last:
        if is_trading_day(d):
            out.append(datetime.combine(d, time(9, 30), NY))
        d += timedelta(days=1)
    return out


# ---------------- pieces ----------------
def model_name() -> str:
    for line in AI_MD.read_text(encoding="utf-8").splitlines():
        if line.startswith("Model:"):
            return line.split(":", 1)[1].strip().strip("*").strip(". ").replace("**", "")
    return ""


def statements(today: date) -> list[tuple[date, str]]:
    """Every statement released on or before today, oldest first."""
    return [x for x in statement_links(get(CAL)) if x[0] <= today]


def text_of(d: date, url: str) -> str:
    f = FED_TXT / f"{d}.txt"
    if not f.exists():
        FED_TXT.mkdir(parents=True, exist_ok=True)
        f.write_text(statement_text(get(url)), encoding="utf-8")
    return f.read_text(encoding="utf-8")


def core_now(today: date) -> tuple[str, str]:
    """(what the core holds at the latest close by its rule, that close's date)."""
    from .data import load_live_bars
    c = A.load_system()["core"]
    bars = load_live_bars([c["engine"], c["safe"]], today - timedelta(days=500), today)
    if today not in {d.date() for d in bars[c["engine"]].index}:
        try:
            from .data import alpaca_today_bars
            import pandas as pd
            add = alpaca_today_bars([c["engine"], c["safe"]], today)
            for t, df in add.items():
                bars[t] = pd.concat([bars[t], df]).sort_index()
        except Exception:                                    # noqa: BLE001  (no keys here: use the last close)
            pass
    held = signals.core_holding(bars, c["engine"], c["safe"], int(c["line_days"]))
    return str(held.iloc[-1]), str(held.index[-1].date())


def packet(cur: str, prev: str, holds: str) -> str:
    return ("CURRENT STATEMENT:\n" + redact(cur).strip() + "\n\nPREVIOUS STATEMENT:\n" + redact(prev).strip()
            + f"\n\nTHE CORE HOLDS NOW (AT TODAY'S CLOSE): {holds}")


def missed_rows() -> list[dict]:
    if not MISSED.exists():
        return []
    with MISSED.open(newline="") as fh:
        return list(csv.DictReader(fh))


def add_missed(d: date, age: int, url: str, now: datetime) -> bool:
    """One row per statement, the first time only. True if the row is new."""
    if any(r["statement_date"] == str(d) for r in missed_rows()):
        return False
    new = not MISSED.exists()
    CALLS.mkdir(parents=True, exist_ok=True)
    with MISSED.open("a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["statement_date", "noticed_at", "trading_days_old", "source_url"])
        w.writerow([d, now.isoformat(timespec="seconds"), age, url])
    return True


def call_path(d: str, practice: bool) -> Path:
    if not practice:
        return CALLS / f"{d}.json"
    p, k = PRACTICE / f"{d}.json", 2
    while p.exists():                                         # practice files are never overwritten either
        p, k = PRACTICE / f"{d}-{k}.json", k + 1
    return p


# ---------------- steps ----------------
def prepare(practice: bool = False, now: datetime | None = None, links=None) -> dict:
    now = now or datetime.now(NY)
    today = now.date()
    links = links if links is not None else statements(today)
    if len(links) < 2:
        return {"status": "stopped", "why": "fewer than two statements found"}
    (d, url), (pd_, purl) = links[-1], links[-2]
    age = age_trading_days(d, today)
    out = {"statement_date": str(d), "previous_date": str(pd_), "source_url": url, "age_trading_days": age,
           "practice": practice}
    if not practice:
        if (CALLS / f"{d}.json").exists():
            return {**out, "status": "already saved", "why": f"calls/fed/{d}.json exists: one call per statement, ever"}
        if age > MAX_AGE:
            first = add_missed(d, age, url, now)
            if first:
                from .notify import send
                out["sent_to"] = send(f"Fed check: the {d} statement is {age} trading days old and has no call. "
                                      f"Missed (calls/fed/missed.csv); a late call is never backdated.")
            return {**out, "status": "too old", "first_time": first,
                    "why": f"{age} trading days old (more than {MAX_AGE}) with no call"}
    holds, close_day = core_now(today)
    msg = instructions() + "\n\n" + packet(text_of(d, url), text_of(pd_, purl), holds)
    LOGS.mkdir(exist_ok=True)
    MESSAGE.write_text(msg, encoding="utf-8")
    out.update(status="needs call", core_holds=holds, core_close_day=close_day, message_file=str(MESSAGE),
               prepared_at=now.isoformat(timespec="seconds"))
    PENDING.write_text(json.dumps(out, indent=2))
    return out


def save(reply: str, model: str, practice: bool = False, now: datetime | None = None) -> dict:
    now = now or datetime.now(NY)
    if not PENDING.exists():
        raise SystemExit("no logs/fed_pending.json: run prepare first")
    pend = json.loads(PENDING.read_text())
    if bool(pend["practice"]) != practice:
        raise SystemExit("prepare and save disagree on practice mode")
    ok, j, why = check(reply)
    if not ok:
        return {"status": "bad reply", "why": why, "reply": reply[:300]}
    p = call_path(pend["statement_date"], practice)
    if p.exists():
        raise SystemExit(f"{p} already exists; never overwrite")
    rec = {"statement_date": pend["statement_date"], "saved_at": now.isoformat(timespec="seconds"),
           "action": j["action"], "days": j["days"], "reason": j["reason"], "model": model or model_name(),
           "pass": "hidden", "source_url": pend["source_url"]}
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("x", encoding="utf-8") as fh:
        json.dump(rec, fh, indent=2)
    PENDING.unlink()
    layer = "on" if A.load_system().get("ai_layer") else "off"
    days = "no change, 0 days" if j["action"] == "hold" else f"{j['days']} trading days"
    text = (("PRACTICE " if practice else "") + f"Fed check {rec['statement_date']}: {j['action']} ({days}). "
            f"{j['reason']} ai_layer is {layer}" + (" (the bot only logs it)." if layer == "off" else "."))
    from .notify import send
    sent = send(text)
    report()
    return {"status": "saved", "file": str(p.relative_to(ROOT)) if p.is_relative_to(ROOT) else str(p), "call": rec, "message": text, "sent_to": sent}


# ---------------- dashboard 10_fed ----------------
def _e(x) -> str:
    return html.escape(str(x))


def _load(folder: Path) -> list[dict]:
    return [json.loads(f.read_text(encoding="utf-8")) for f in sorted(folder.glob("*.json"))]


def active_next_session(calls: list[dict], now: datetime) -> tuple[dict | None, str]:
    """The call that covers the next session (the next open after now), the way the bot reads it."""
    if not calls:
        return None, ""
    cs = [{**c, "saved_at": datetime.fromisoformat(c["saved_at"]).astimezone(NY)} for c in calls]
    first = min(c["saved_at"] for c in cs).date()
    opens = session_opens(first, now.date() + timedelta(days=10))
    nxt = next(i for i, o in enumerate(opens) if o > now)
    return signals.ai_call_covering(cs, opens, nxt), opens[nxt].date().isoformat()


def _rows(calls):
    return "".join(
        f"<tr><td>{_e(c['statement_date'])}</td><td>{_e(c['saved_at'][:16].replace('T', ' '))}</td>"
        f"<td>{_e(c['action'])}</td><td>{_e(c['days'])}</td>"
        f"<td style='text-align:left;white-space:normal'>{_e(c['reason'])}</td><td>{_e(c.get('model', '').split(' (')[0])}</td></tr>"
        for c in sorted(calls, key=lambda c: c["saved_at"], reverse=True))


def report(now: datetime | None = None) -> Path:
    now = now or datetime.now(NY)
    real, prac = _load(CALLS), _load(PRACTICE)
    layer = "on" if A.load_system().get("ai_layer") else "off"
    act, nxt = active_next_session(real, now)
    head = ("<thead><tr><th>Statement</th><th>Saved (NY)</th><th>Action</th><th>Days</th>"
            "<th style='text-align:left'>Reason</th><th>Model</th></tr></thead>")
    if real:
        c = max(real, key=lambda c: c["saved_at"])
        state = (f"active for the {nxt} session" if act is not None and act["statement_date"] == c["statement_date"]
                 else f"not active for the {nxt} session")
        newest = (f"<table class='assets'><tbody>"
                  f"<tr><th style='text-align:left'>Statement</th><td>{_e(c['statement_date'])}</td></tr>"
                  f"<tr><th style='text-align:left'>Action</th><td>{_e(c['action'])}</td></tr>"
                  f"<tr><th style='text-align:left'>Days</th><td>{_e(c['days'])}</td></tr>"
                  f"<tr><th style='text-align:left'>Reason</th><td style='text-align:left;white-space:normal'>{_e(c['reason'])}</td></tr>"
                  f"<tr><th style='text-align:left'>Next session</th><td>{_e(state)}</td></tr>"
                  f"<tr><th style='text-align:left'>ai_layer</th><td>{layer}</td></tr></tbody></table>")
        sub = f"Saved {c['saved_at'][:16].replace('T', ' ')} New York time. ai_layer is {layer}."
    else:
        newest = f"<p>No call saved yet. ai_layer is {layer}.</p>"
        sub = "Nothing in calls/fed yet."
    miss = missed_rows()
    miss_txt = (" Missed: " + ", ".join(r["statement_date"] for r in miss) + "." if miss else "")
    out = f"""<section class="panel" id="fed_newest">
  <h2>Fed check: the newest call</h2>
  <p class="sub">{_e(sub)}</p>
  {newest}
</section>
<section class="panel" id="fed_calls">
  <h2>Fed check: every call</h2>
  <p class="sub">{len(real)} calls in calls/fed, one per statement, never overwritten.{_e(miss_txt)}</p>
  <div style="max-height:420px;overflow:auto"><table class='assets' style='width:100%'>{head}<tbody>{_rows(real) or "<tr><td colspan='6' style='text-align:left'>none yet</td></tr>"}</tbody></table></div>
</section>
<section class="panel" id="fed_practice">
  <h2>Fed check: practice calls</h2>
  <p class="sub">{len(prac)} in calls/practice. The bot never reads these.</p>
  <div style="max-height:420px;overflow:auto"><table class='assets' style='width:100%'>{head}<tbody>{_rows(prac) or "<tr><td colspan='6' style='text-align:left'>none yet</td></tr>"}</tbody></table></div>
</section>
"""
    SECTION.write_text(out, encoding="utf-8")
    try:
        sys.path.insert(0, str(ROOT / "dashboard"))
        import build
        build.build()
    except Exception as e:                                    # noqa: BLE001
        print("dashboard not rebuilt:", e)
    return SECTION


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.fed_check")
    ap.add_argument("step", choices=["prepare", "save", "report"])
    ap.add_argument("--practice", action="store_true")
    ap.add_argument("--reply", help="file with the helper's reply")
    ap.add_argument("--model", default="")
    a = ap.parse_args(argv)
    if a.step == "prepare":
        r = prepare(a.practice)
    elif a.step == "save":
        r = save(Path(a.reply).read_text(encoding="utf-8"), a.model, a.practice)
    else:
        r = {"status": "report", "file": str(report())}
    print(json.dumps(r, indent=2, default=str))
    return 0 if r["status"] in ("needs call", "saved", "already saved", "too old", "report") else 1


if __name__ == "__main__":
    sys.exit(main())
