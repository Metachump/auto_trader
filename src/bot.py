"""The evening run. Trades config/system.yaml on the Alpaca PAPER account with the signal code the
backtest uses (src/signals.py). Orders are market-on-open (time in force "opg") for the next
session, sent after 7:00 pm New York time.

    python -m src.bot                         real paper run (7:00 pm to midnight New York, trading days)
    python -m src.bot --dry-run               every step except sending orders and changing files
    python -m src.bot --dry-run --as-of DATE  as if it were 7:30 pm on that trading day
    python -m src.bot --dry-run --offline     no broker at all: an empty $100,000 account and the
                                              data's trading days as the calendar (for a machine
                                              without keys; the real run never does this)
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import sys
import traceback
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

from . import settings as S
from . import signals
from .account import DRIFT, FAMILY, sleeve_params
from .backtest import _align
from .broker import OPEN_STATUSES
from . import limits as L

NY = ZoneInfo("America/New_York")
ROOT = S.ROOT
LOGS = ROOT / "logs"
CALLS = ROOT / "calls" / "fed"          # never calls/practice
SYSTEM = ROOT / "config" / "system.yaml"
LOCK_HOURS = 6
EQUITY_DROP = 0.03
OVER_TARGET = 1.05
PAUSE_FILE = L.PAUSE


class Stop(Exception):
    """Stop the run without trading (the reason is logged)."""


# ======================= small helpers =======================
def slug(book: str) -> str:
    return "core" if book == "core" else book.replace(" ", "-")


def client_order_id(session: str, ticker: str, side: str, book: str) -> str:
    """The trading date the order is for, the ticker, the side and the sleeve name or "core"."""
    return f"{session}-{ticker}-{side}-{slug(book)}"


def load_system(path: Path = SYSTEM) -> tuple[dict, list[str]]:
    """config/system.yaml. With no funding or no sleeves, the core trades alone at 100%, ai_layer false."""
    notes = []
    sysd = yaml.safe_load(path.read_text()) or {}
    if "funding" not in sysd or "sleeves" not in sysd:
        notes.append("config/system.yaml has no funding or sleeves yet: trading the core alone at 100%, ai_layer false")
        sysd = {**sysd, "funding": "inside", "sleeves": [], "ai_layer": False}
    sysd.setdefault("cash", S.load().cash_ticker)
    sysd.setdefault("slot", 0.20)
    sysd.setdefault("size_rule", False)
    sysd.setdefault("ai_layer", False)
    return sysd, notes


def tickers_for(sysd: dict) -> list[str]:
    core = sysd["core"]
    return list(dict.fromkeys([core["engine"], core["safe"], *[s["ticker"] for s in sysd.get("sleeves", [])], sysd["cash"]]))


def empty_books(sysd: dict) -> dict:
    b = {"core": {"shares": {}}}
    for s in sysd.get("sleeves", []):
        b[s["name"]] = {"ticker": s["ticker"], "in_trade": False, "shares": 0, "entry_date": None, "entry_price": None,
                        "stop_price": None, "stop_order_id": None, "stop_cid": None, "needs_stop": False}
    return b


def expected_positions(books: dict) -> dict[str, float]:
    out: dict[str, float] = {}
    for k, b in books.items():
        if k == "core":
            for t, q in b["shares"].items():
                out[t] = out.get(t, 0) + q
        elif b.get("shares"):
            out[b["ticker"]] = out.get(b["ticker"], 0) + b["shares"]
    return {t: q for t, q in out.items() if q}


# ======================= the AI call =======================
def sync_calls() -> str:
    """The Fed check runs in the cloud and pushes calls/fed to GitHub. Before reading calls, a real run
    takes calls/fed (and only calls/fed) from origin/main. Never touches code or config. Best effort."""
    import subprocess
    if not (ROOT / ".git").exists():
        return "calls sync: not a git checkout, using local calls/fed"
    try:
        for cmd in (["git", "fetch", "-q", "origin", "main"], ["git", "checkout", "origin/main", "--", "calls/fed"]):
            r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=60)
            if r.returncode:
                return f"calls sync: {' '.join(cmd[:2])} failed ({(r.stderr or r.stdout).strip()[:120]}), using local calls/fed"
        n = len(list(CALLS.glob("*.json")))
        return f"calls sync: calls/fed taken from GitHub ({n} call{'s' if n != 1 else ''})"
    except Exception as e:                                          # noqa: BLE001
        return f"calls sync: {type(e).__name__}, using local calls/fed"


def load_calls(folder: Path = CALLS) -> list[dict]:
    """calls/fed/<statement date>.json with saved_at (New York time), action and days."""
    out = []
    if "practice" in str(folder):
        raise ValueError("never read calls/practice")
    for f in sorted(folder.glob("*.json")):
        j = json.loads(f.read_text())
        t = datetime.fromisoformat(j["saved_at"])
        t = t.replace(tzinfo=NY) if t.tzinfo is None else t.astimezone(NY)
        out.append({"file": f.name, "date": f.stem, "saved_at": t, "action": j["action"], "days": int(j.get("days") or 0),
                    "reason": j.get("reason", "")})
    return out


def ai_core(sysd: dict, base: str, calls: list[dict], opens: list, session: int) -> tuple[str, str]:
    """Returns (core ticker tomorrow, log text). ai_layer false: seen, layer off, nothing changes."""
    c = signals.ai_call_covering(calls, opens, session)
    if c is None:
        return base, "no active call"
    tag = f"{c['date']} {c['action']} {c['days']}d"
    if not sysd.get("ai_layer", False):
        return base, f"{tag} (seen, layer off)"
    if c["action"] == "hold":
        return base, f"{tag} (hold: no change)"
    core = sysd["core"]
    want = {"cash": sysd["cash"], core["engine"]: core["engine"], core["safe"]: core["safe"]}.get(c["action"])
    if want is None:
        return base, f"{tag} (unknown action, ignored)"
    return want, f"{tag} (used: core holds {want})"


# ======================= signals for tomorrow =======================
def closes_in_trade(idx: pd.DatetimeIndex, entry_date: str | None, d: int) -> int:
    if not entry_date:
        return 0
    return int(d - idx.searchsorted(pd.Timestamp(entry_date)) + 1)


def decide(sysd: dict, bars: dict[str, pd.DataFrame], books: dict, d: int = -1) -> dict:
    """The core's holding for tomorrow and enter / exit / no change for each enabled sleeve, at close d."""
    idx = next(iter(bars.values())).index
    d = d % len(idx)
    core = sysd["core"]
    base = signals.core_holding(bars, core["engine"], core["safe"], int(core.get("line_days", 200))).iloc[d]
    out = {"core": base, "sleeves": {}}
    for s in sysd.get("sleeves", []):
        if not s.get("enabled", True):
            out["sleeves"][s["name"]] = "close" if books.get(s["name"], {}).get("shares") else "off"
            continue
        fn, _ = FAMILY[s["family"]]
        rules = signals.RULES[fn](bars, s["ticker"], **sleeve_params(s))
        b = books.get(s["name"], {})
        out["sleeves"][s["name"]] = signals.sleeve_tonight(rules, d, bool(b.get("in_trade")),
                                                           closes_in_trade(idx, b.get("entry_date"), d))
    return out


def regimes(sysd: dict, bars: dict[str, pd.DataFrame]) -> dict:
    lb = int(sysd["core"].get("line_days", 200))
    out = {}
    for t, df in bars.items():
        r = signals.regime(df["close"], lb).iloc[-1]
        out[t] = {"close": float(df["close"].iloc[-1]), "line": float(signals.line(df["close"], lb).iloc[-1]),
                  "above": bool(r["above"]), "wild": bool(r["wild"])}
    return out


# ======================= weights, risk, orders =======================
def targets(sysd: dict, funding: str, books: dict, dec: dict, close: dict[str, float], equity: float,
            wild: dict[str, bool], block_entries: bool, limits: dict | None = None) -> tuple[dict, list[str], dict]:
    """Whole-share targets per book: {book: {ticker: shares}}, notes, and how each sleeve trade is
    funded ("on_top" = borrowed, "inside" = its slot comes out of the core).
    limits (Prompt 8b): pause (no new sleeve trades, nothing new borrowed), sell_all (every target 0),
    borrow_stop (new sleeve trades funded inside), borrowed_now (what the account borrows tonight)."""
    lim = {"pause": False, "sell_all": False, "borrow_stop": False, "borrowed_now": 0.0, "pause_name": "pause", "core_kill": False,
           **(limits or {})}
    notes = []
    slot = float(sysd["slot"])
    tg: dict[str, dict[str, int]] = {}
    funded: dict[str, str] = {}
    cur = {t: q for t, q in books["core"]["shares"].items() if q}
    if lim["sell_all"]:
        for s in sysd.get("sleeves", []):
            tg[s["name"]] = {s["ticker"]: 0}
            if books[s["name"]]["shares"]:
                dec["sleeves"][s["name"]] = "sell all"
        tg["core"] = {t: 0 for t in cur}
        dec["core_after_limits"] = "nothing (sell all)"
        return tg, ["sell all: every position goes at the next open"], funded
    moved_inside = False
    for s in sysd.get("sleeves", []):
        name, t = s["name"], s["ticker"]
        b = books[name]
        act = dec["sleeves"].get(name, "no change")
        was = b.get("funded") or funding
        if act in ("exit", "close", "off"):
            tg[name] = {t: 0}
            moved_inside |= bool(b["shares"]) and was == "inside"
        elif act == "enter":
            if block_entries:
                tg[name] = {t: 0}
                dec["sleeves"][name] = "entry blocked (equity drop)"
                notes.append(f"{name}: entry blocked, equity more than 3% below the previous close")
            elif lim["core_kill"]:
                tg[name] = {t: 0}
                dec["sleeves"][name] = "entry blocked (core kill line)"
                notes.append(f"{name}: entry blocked, the account is past the core's kill line")
            elif lim["pause"]:
                tg[name] = {t: 0}
                dec["sleeves"][name] = f"entry blocked ({lim['pause_name']})"
                notes.append(f"{name}: entry blocked by the {lim['pause_name']}")
            else:
                half = bool(sysd.get("size_rule")) and wild.get(t, False)
                q = int(math.floor(slot * equity * (0.5 if half else 1.0) / close[t]))
                tg[name] = {t: q}
                f = "inside" if (funding == "inside" or lim["borrow_stop"]) else "on_top"
                funded[name] = f
                moved_inside |= f == "inside"
                if lim["borrow_stop"] and funding == "on_top":
                    notes.append(f"{name}: slot taken from the core (borrowing stop)")
        else:
            tg[name] = {t: int(b["shares"])}
            if b["shares"]:
                funded[name] = was
    val = {k: sum(q * close[t] for t, q in v.items()) for k, v in tg.items()}
    inside_val = sum(val[k] for k, f in funded.items() if f == "inside")
    on_top_val = sum(val[k] for k, f in funded.items() if f == "on_top")
    want = dec["core"]
    core_dollars = equity - inside_val
    if lim["pause"]:                                   # borrow nothing new
        core_dollars = min(core_dollars, equity + max(lim["borrowed_now"], 0.0) - on_top_val)
    cur_val = sum(q * close[t] for t, q in cur.items())
    rebalance = (set(cur) != {want} or abs(cur_val / equity - core_dollars / equity) > DRIFT or moved_inside)
    if rebalance:
        tg["core"] = {**{t: 0 for t in cur}, want: int(math.floor(max(core_dollars, 0) / close[want]))}
    else:
        tg["core"] = dict(cur)
    # risk: the targets add up to no more than 100% of equity plus one slot per sleeve trade on borrowed money
    n_on_top = sum(1 for k, f in funded.items() if f == "on_top" and val[k] > 0)
    cap = equity * (1 + slot * n_on_top)
    if lim["pause"]:
        cap = min(cap, equity + max(lim["borrowed_now"], 0.0))
    tot = sum(val[k] for k in tg if k != "core") + sum(q * close[t] for t, q in tg["core"].items())
    if tot > cap + 1e-6 and tg["core"].get(want, 0) > 0:
        cut = min(int(math.ceil((tot - cap) / close[want])), tg["core"][want])
        tg["core"][want] -= cut
        notes.append(f"targets were {tot:,.0f} > cap {cap:,.0f}: core {want} cut by {cut} shares")
    return tg, notes, funded


def plan_orders(session: str, books: dict, tg: dict, funded: dict | None = None) -> list[dict]:
    """Orders that take each book from what it holds to its target. Opposite sides on one ticker are
    netted into one order (Alpaca rejects a buy and a sell of the same ticker as a possible wash trade)."""
    deltas: dict[str, dict[str, int]] = {}
    for book, want in tg.items():
        have = books["core"]["shares"] if book == "core" else {books[book]["ticker"]: books[book]["shares"]}
        for t in set(want) | set(have):
            dq = int(want.get(t, have.get(t, 0))) - int(have.get(t, 0))
            if dq:
                deltas.setdefault(t, {})[book] = dq
    orders = []
    for t, parts in deltas.items():
        sides = {p > 0 for p in parts.values()}
        groups = [parts] if len(sides) > 1 else [{k: v} for k, v in parts.items()]
        for g in groups:
            net = sum(g.values())
            if net == 0:
                continue
            side = "buy" if net > 0 else "sell"
            book = "+".join(sorted(g, key=lambda k: (k != "core", k)))
            orders.append({"session": session, "symbol": t, "side": side, "qty": abs(net), "books": book,
                           "parts": g, "client_order_id": client_order_id(session, t, side, book),
                           "funded": {k: (funded or {}).get(k) for k in g if k != "core" and (funded or {}).get(k)},
                           "limit": ""})
    return sorted(orders, key=lambda o: (o["side"] != "sell", o["symbol"], o["books"]))


def check_risk(orders: list[dict], books: dict, tg: dict) -> None:
    """No order leaves a position bigger than 105% of its target."""
    for o in orders:
        for book, dq in o["parts"].items():
            have = books["core"]["shares"].get(o["symbol"], 0) if book == "core" else books[book]["shares"]
            want = tg[book].get(o["symbol"], 0)
            if dq > 0 and have + dq > OVER_TARGET * want + 1e-9:
                raise Stop(f"risk: {book} {o['symbol']} would be {have + dq} shares, over 105% of target {want}")


def fit_qty(o: dict, e: Exception) -> int | None:
    """After Alpaca rejects a buy for buying power: the share count that fits, cut only from the core part.
    Alpaca's error carries buying_power and cost_basis (its own price estimate x qty). Keeps 0.2% spare.
    None if the numbers aren't there, the order has no core buy part, or nothing would be left."""
    import re
    t = str(e)
    bp = re.search(r'"buying_power"\s*:\s*"?([0-9.]+)', t)
    cb = re.search(r'"cost_basis"\s*:\s*"?([0-9.]+)', t)
    core = o.get("parts", {}).get("core", 0)
    if not (bp and cb) or core <= 0 or not o["qty"]:
        return None
    per = float(cb.group(1)) / o["qty"]
    fit = int(math.floor(float(bp.group(1)) * 0.998 / per))
    fit = max(fit, o["qty"] - core)                  # never cut a sleeve's part
    return fit if 0 < fit < o["qty"] else None


def send_orders(broker, orders: list[dict], dry: bool, log) -> list[dict]:
    """Sends every order as market-on-open with its client_order_id. An order whose id already exists
    is skipped, so a rerun can't place it twice. Returns one result row per order."""
    rows = []
    for o in orders:
        row = {**{k: o[k] for k in ("session", "client_order_id", "symbol", "side", "qty", "books")},
               "type": "market", "tif": "opg", "limit": o.get("limit", ""), "status": "", "broker_id": "", "note": ""}
        found = broker.order_by_client_id(o["client_order_id"]) if broker is not None else None
        if found is not None:
            row.update(status="skipped (id exists)", broker_id=found["id"], note=found["status"])
        elif dry:
            row["status"] = "dry run (not sent)"
        else:
            try:
                r = broker.submit_opg(o["symbol"], o["qty"], o["side"], o["client_order_id"])
                row.update(status="sent", broker_id=r["id"], note=r["status"])
            except Exception as e:                                   # noqa: BLE001
                from .broker import is_buying_power_error
                row.update(status="rejected", note=str(e)[:200])
                bp_err = o["side"] == "buy" and is_buying_power_error(e)
                log.alert(("buy rejected for buying power: " if bp_err else "order rejected: ")
                          + f"{o['client_order_id']} {e}")
                fit = fit_qty(o, e) if bp_err else None
                if fit:
                    cut = o["qty"] - fit
                    o["parts"]["core"] -= cut
                    o["qty"] = fit
                    try:
                        r = broker.submit_opg(o["symbol"], o["qty"], o["side"], o["client_order_id"])
                        row.update(qty=fit, status="sent", broker_id=r["id"], note=f"{r['status']} (resized: core cut by {cut})")
                        log.alert(f"resent {o['client_order_id']} as {fit} shares (core cut by {cut} to fit buying power)")
                    except Exception as e2:                          # noqa: BLE001
                        row.update(qty=fit, status="rejected", note=f"resize to {fit} also rejected: {str(e2)[:150]}")
                        log.alert(f"resized order also rejected: {o['client_order_id']} {e2}")
        rows.append(row)
    return rows


# ======================= settling fills and stops (shared with the morning check) =======================
def apply_fill(sysd: dict, books: dict, o: dict, filled_qty: float, price: float | None, log,
               closed: list | None = None) -> None:
    frac = filled_qty / o["qty"] if o["qty"] else 0
    for book, dq in o["parts"].items():
        q = int(round(dq * frac))
        if book == "core":
            sh = books["core"]["shares"]
            sh[o["symbol"]] = sh.get(o["symbol"], 0) + q
            if not sh[o["symbol"]]:
                sh.pop(o["symbol"])
            continue
        b = books[book]
        was = b["shares"]
        b["shares"] = was + q
        if was == 0 and b["shares"] > 0:                       # sleeve entry filled
            sl = next(s for s in sysd["sleeves"] if s["name"] == book)
            b.update(in_trade=True, entry_date=o["session"], entry_price=price, funded=(o.get("funded") or {}).get(book),
                     stop_price=signals.stop_price(price, float(sl["stop"])), stop_order_id=None, stop_cid=None,
                     needs_stop=True)
            log.info(f"{book}: entry filled {b['shares']} {b['ticker']} at {price}; stop {b['stop_price']}")
        elif b["shares"] <= 0:
            if closed is not None and b.get("entry_price"):
                closed.append(trade_row(book, b, o["session"], price, "exit"))
            b.update(empty_books({"core": {}, "sleeves": [{"name": book, "ticker": b["ticker"]}]})[book])
            log.info(f"{book}: exit filled at {price}")


def trade_row(name: str, b: dict, exit_date: str, price, how: str) -> dict:
    """A closed sleeve trade for logs/sleeve_trades.csv (the kill check's live drawdowns)."""
    ep, xp = float(b["entry_price"]), float(price) if price is not None else float("nan")
    return {"sleeve": name, "ticker": b["ticker"], "entry_date": b["entry_date"], "entry_price": ep,
            "exit_date": exit_date, "exit_price": xp, "how": how, "ret": round(xp / ep - 1, 6)}


def settle(broker, sysd: dict, state: dict, today: str, log, place: bool, restop: bool = True) -> list[str]:
    """Reads the fills of orders sent for sessions up to today and updates the books; places stops for
    filled sleeve entries; checks each sleeve's stop (filled = the sleeve is flat, expected; gone without
    filling = place it again at the same price). Returns problems to alert on."""
    problems = []
    books = state["books"]
    keep = []
    for o in state.get("pending", []):
        if o["session"] > today:
            keep.append(o); continue
        r = broker.order_by_client_id(o["client_order_id"])
        if r is None:
            problems.append(f"order {o['client_order_id']} is not at the broker"); continue
        if r["filled_qty"] > 0:
            apply_fill(sysd, books, o, r["filled_qty"], r["filled_avg_price"], log, state.setdefault("closed_today", []))
        if r["status"] in ("filled",):
            continue
        if r["status"] in OPEN_STATUSES:
            keep.append(o); continue
        problems.append(f"order didn't fill: {o['client_order_id']} ({r['status']}, filled {r['filled_qty']:g} of {o['qty']})")
        for book in o["parts"]:
            if book != "core" and books[book]["in_trade"] and not books[book]["stop_order_id"]:
                books[book]["needs_stop"] = True               # an exit that didn't fill keeps its trade, so it needs its stop back
    state["pending"] = keep
    for name, b in books.items():
        if name == "core" or not b.get("in_trade"):
            continue
        if b.get("stop_order_id"):
            r = broker.order_by_id(b["stop_order_id"])
            st = r["status"] if r else "missing"
            if st == "filled":
                log.info(f"{name}: stop filled at {r['filled_avg_price']} (expected, the sleeve is flat)")
                if b.get("entry_price"):
                    state.setdefault("closed_today", []).append(
                        trade_row(name, b, str(r.get("filled_at") or today)[:10], r["filled_avg_price"], "stop"))
                b.update(empty_books({"core": {}, "sleeves": [{"name": name, "ticker": b["ticker"]}]})[name])
                state.setdefault("stopped_today", []).append(name)
                continue
            if st in OPEN_STATUSES:
                continue
            log.info(f"{name}: stop {b['stop_order_id']} is {st} without filling; placing it again at {b['stop_price']}")
            b["needs_stop"] = True
        if b.get("needs_stop") and not restop:
            log.info(f"{name}: no stop placed (sell all: the position goes at the next open)")
            continue
        if b.get("needs_stop"):
            n = int(b.get("stop_tries", 0))
            cid = f"{b['entry_date']}-{b['ticker']}-stop-{slug(name)}" + (f"-r{n}" if n else "")
            if not place:
                log.info(f"[dry run] would place stop {cid}: sell {b['shares']} {b['ticker']} at {b['stop_price']}")
                continue
            found = broker.order_by_client_id(cid)
            r = found if (found and found["status"] in OPEN_STATUSES) else None
            if r is None:
                if found is not None:
                    n += 1; cid = f"{b['entry_date']}-{b['ticker']}-stop-{slug(name)}-r{n}"
                r = broker.submit_stop(b["ticker"], b["shares"], b["stop_price"], cid)
            b.update(stop_order_id=r["id"], stop_cid=cid, needs_stop=False, stop_tries=n)
            log.info(f"{name}: stop placed {cid} at {b['stop_price']} (order {r['id']})")
    return problems


# ======================= the run log =======================
class Log:
    def __init__(self, dry: bool):
        self.dry, self.lines, self.alerts = dry, [], []

    def info(self, msg: str):
        self.lines.append(msg)
        print(msg)

    def alert(self, msg: str):
        self.alerts.append(msg)
        self.info(("[dry run] alert: " if self.dry else "ALERT: ") + msg)
        if not self.dry:
            LOGS.mkdir(exist_ok=True)
            with open(LOGS / "alerts.log", "a") as f:
                f.write(f"{datetime.now(NY).isoformat(timespec='seconds')} {msg}\n")


def _append_csv(path: Path, rows: list[dict]):
    if not rows:
        return
    LOGS.mkdir(exist_ok=True)
    new = not path.exists()
    with open(path, "a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        if new:
            w.writeheader()
        w.writerows(rows)


# ======================= offline stand-ins (dry run only) =======================
class OfflineBroker:
    """An empty $100,000 account, for a dry run on a machine without keys. Never used by the real run."""
    def __init__(self, sessions: list[dict]):
        self.sessions = sessions

    def account(self):
        m = S.load().starting_money
        return {"status": "OFFLINE (no broker)", "equity": m, "cash": m, "buying_power": 2 * m, "multiplier": 2.0,
                "last_equity": m, "currency": "USD", "trading_blocked": False}

    def positions(self): return {}
    def position_rows(self): return []
    def open_orders(self): return []
    def orders_since(self, after): return []
    def order_by_client_id(self, cid): return None
    def order_by_id(self, oid): return None

    def calendar(self, start, end):
        return [s for s in self.sessions if start <= s["date"] <= end]


def data_calendar(days: pd.DatetimeIndex, extra_to: date) -> list[dict]:
    """Trading days from the data plus weekdays after it (holidays unknown), opening 9:30 New York."""
    ds = [d.date() for d in days]
    d = ds[-1]
    while d < extra_to:
        d += timedelta(days=1)
        if d.weekday() < 5:
            ds.append(d)
    return [{"date": x, "open": datetime.combine(x, time(9, 30), NY), "close": datetime.combine(x, time(16, 0), NY)} for x in ds]


# ======================= the evening run =======================
def run(dry: bool = False, as_of: date | None = None, offline: bool = False, broker=None, bars=None,
        now: datetime | None = None, force: str | None = None, today_fill="alpaca") -> dict:
    if force and not dry:
        raise ValueError("--force is only for the dry run")
    log = Log(dry)
    cfg = S.load()
    started = datetime.now(NY)
    now = now or (datetime.combine(as_of, time(19, 30), NY) if as_of else started)
    today = now.date()
    res = {"run_at": started.isoformat(timespec="seconds"), "as_of": str(today), "mode": "dry run" if dry else "paper",
           "result": "", "orders": [], "alerts": log.alerts, "ai_call": "", "notes": []}
    lock = LOGS / "run.lock"
    made_lock = False
    try:
        # ---- guards
        if not dry:
            from .keys import load, paper_flag
            if not paper_flag(load()[0]):
                raise Stop("ALPACA_PAPER is not true: refusing to run")
            if not (time(19, 0) <= now.time() <= time(23, 59, 59)):
                raise Stop(f"outside 7:00 pm to midnight New York time ({now:%H:%M}): refusing to run")
        # ---- lock
        if lock.exists() and (datetime.now().timestamp() - lock.stat().st_mtime) < LOCK_HOURS * 3600:
            raise Stop(f"logs/run.lock is less than {LOCK_HOURS} hours old")
        if not dry:
            LOGS.mkdir(exist_ok=True); lock.write_text(started.isoformat()); made_lock = True

        sysd, notes = load_system()
        for n in notes:
            log.info(n); res["notes"].append(n)
        ticks = tickers_for(sysd)
        if today_fill == "alpaca":
            from .data import alpaca_today_bars as today_fill
        if bars is None:
            from .data import load_live_bars
            bars = load_live_bars(ticks, cfg.data_start, today)
        if broker is None:
            if offline:
                if not dry:
                    raise Stop("--offline is only for the dry run")
                lastday = min(df.index[-1] for df in bars.values()).date()
                broker = OfflineBroker(data_calendar(next(iter(_align(bars).values())).index, lastday + timedelta(days=10)))
                log.info("OFFLINE dry run: empty $100,000 account, data trading days as the calendar")
            else:
                from .broker import AlpacaBroker
                broker = AlpacaBroker()

        # ---- calendar
        cal = broker.calendar(today - timedelta(days=120), today + timedelta(days=10))
        days = {c["date"]: c for c in cal}
        if today not in days:
            res["result"] = f"{today} wasn't a trading day"
            log.info(res["result"])
            return res
        nxt = min(c["date"] for c in cal if c["date"] > today)
        session = str(nxt)
        res["next_session"] = session

        # ---- account and funding
        acct = broker.account()
        res["account"] = acct
        funding = sysd.get("funding", "inside")
        if funding == "on_top" and float(acct["multiplier"]) <= 1:
            n = "funding is on_top but the account's margin multiplier is 1 (it can't borrow): trading it the inside way"
            log.alert(n); res["notes"].append(n)
            funding = "inside"
        res["funding_used"] = funding

        # ---- reconcile
        sf = LOGS / "state.json"
        positions = broker.positions()
        open_orders = broker.open_orders()
        if sf.exists():
            state = json.loads(sf.read_text())
            for name, b in empty_books(sysd).items():           # a sleeve added to the config starts flat
                state["books"].setdefault(name, b)
        else:
            if positions or open_orders:
                raise Stop("first run: the account holds positions or orders the bot didn't place "
                           f"({positions or ''} {len(open_orders)} open orders); clear them or tell the bot what they are")
            state = {"books": empty_books(sysd), "pending": []}
            log.info("first run: no logs/state.json and an empty account, starting empty")
        state["stopped_today"] = []
        pause = L.read_pause(PAUSE_FILE)
        if force in ("pause", "sell-all"):
            pause = {"mode": L.SELL_ALL if force == "sell-all" else "pause", "line": f"[forced] {force}"}
            log.info(f"[forced] PAUSE file taken as: {pause['line']}")
        probs = settle(broker, sysd, state, str(today), log, place=not dry,
                       restop=not (pause and pause["mode"] == L.SELL_ALL))
        for p in probs:
            log.alert(p)
        exp = expected_positions(state["books"])
        diff = {t: (exp.get(t, 0), positions.get(t, 0)) for t in set(exp) | set(positions) if exp.get(t, 0) != positions.get(t, 0)}
        known = {b.get("stop_order_id") for b in state["books"].values() if isinstance(b, dict)} - {None}
        known_cids = {o["client_order_id"] for o in state.get("pending", [])}
        strays = [o for o in broker.open_orders() if o["id"] not in known and o["client_order_id"] not in known_cids]
        if diff or strays:
            msg = "reconcile: " + "; ".join([f"{t} expected {a:g} has {b:g}" for t, (a, b) in sorted(diff.items())] +
                                            [f"open order not the bot's: {o['client_order_id']} {o['side']} {o['qty']:g} {o['symbol']}" for o in strays])
            log.alert(msg)
            raise Stop(msg)
        for n in state["stopped_today"]:
            log.info(f"reconcile: {n} stopped out today, flat as expected")
        log.info("reconcile: Alpaca matches logs/state.json")

        # ---- data
        stale = {t: str(df.index[-1].date()) for t, df in bars.items() if df.index[-1].date() != today}
        if stale and not offline and today_fill is not None:
            try:
                got = today_fill(list(stale), today)
            except Exception as e:                                  # noqa: BLE001
                got = {}
                log.info(f"data: Alpaca's daily bars could not be read ({str(e)[:160]})")
            for t, row in got.items():
                if bars[t].index[-1].date() < today:
                    bars[t] = pd.concat([bars[t], row])
            if got:
                log.info(f"data: Yahoo had no {today} bar for {sorted(got)}; used Alpaca's consolidated daily bar for that day: "
                         + ", ".join(f"{t} close {r['close'].iloc[-1]:,.2f}" for t, r in sorted(got.items())))
                res["notes"].append(f"{today} bar from Alpaca for {sorted(got)}")
            stale = {t: str(df.index[-1].date()) for t, df in bars.items() if df.index[-1].date() != today}
        if stale:
            msg = f"data: last bar isn't {today} for {stale}"
            log.alert(msg)
            raise Stop(msg)
        bars = _align(bars)
        close = {t: float(df["close"].iloc[-1]) for t, df in bars.items()}

        # ---- kill check (Prompt 12): after reconcile, before signals
        try:
            from . import kill as K
            send = None
            if not dry:
                from .notify import send
            kres = K.check(sysd, bars, state, float(acct["equity"]), today, dry, log, send=send, logs=LOGS, system_path=SYSTEM)
        except Exception as e:                                      # noqa: BLE001
            log.alert(f"kill check could not run ({e}): no new sleeve entries tonight")
            kres = {"core_kill": True, "killed": [], "failed": str(e)}
        res["kill"] = kres

        # ---- regime and signals
        reg = regimes(sysd, bars)
        res["regime"] = reg
        dec = decide(sysd, bars, state["books"])
        res["base_core"] = dec["core"]
        # ---- AI call (covers the next session?)
        opens = [days[d]["open"] for d in sorted(days)]
        sess_i = sorted(days).index(nxt)
        if not dry:
            log.info(sync_calls())
        try:
            calls = load_calls()
        except Exception as e:                                      # noqa: BLE001
            calls = []; log.alert(f"calls/fed could not be read: {e}")
        dec["core"], ai_txt = ai_core(sysd, dec["core"], calls, opens, sess_i)
        res["ai_call"] = ai_txt
        log.info(f"AI call: {ai_txt}")
        log.info(f"signals: core holds {dec['core']} tomorrow; " + ", ".join(f"{k}: {v}" for k, v in dec["sleeves"].items()))

        # ---- weights and risk
        equity = float(acct["equity"])
        last_eq = float(acct["last_equity"])
        if force == "bad-day":
            last_eq = equity / 0.94
            log.info(f"[forced] bad-day stop: previous close's equity taken as {last_eq:,.0f} (a 6% drop)")
        drop = equity < (1 - EQUITY_DROP) * last_eq
        if drop:
            log.alert(f"equity {equity:,.0f} is more than 3% below the previous close's {last_eq:,.0f}: no new sleeve entries tonight")

        # ---- risk limits (Prompt 8b): pause, bad-day stop, borrowing stop
        lim_state = {}
        bd = L.bad_day(equity, last_eq)
        if bd is not None:
            line = f"bad-day stop {today}: equity {equity:,.0f} is {bd:.1%} below the previous close's {last_eq:,.0f}"
            if pause is None:
                if dry:
                    log.info(f"[dry run] would make PAUSE: {line}")
                else:
                    L.write_pause(line, PAUSE_FILE)
                pause = {"mode": "pause", "line": line}
            log.alert(line + "; paused until you remove PAUSE")
            lim_state["bad-day stop"] = f"tripped tonight: {bd:.1%} drop"
        else:
            lim_state["bad-day stop"] = f"armed (trips past a {L.BAD_DAY:.0%} drop)"
        if pause is not None:
            log.alert(f"paused ({pause['mode']}): {pause['line']}")
        pause_name = "bad-day stop" if pause and pause["line"].lower().startswith("bad-day stop") else "pause"
        lim_state["pause"] = "off" if pause is None else f"{pause['mode']}: {pause['line']}"
        blim = L.borrow_limit()
        if force == "borrow-stop":
            state["high_equity"] = equity / (1 - blim - 0.01)
            state["borrow_stop"] = {"on": False, "armed": True}
            log.info(f"[forced] borrowing stop: high equity taken as {state['high_equity']:,.0f}")
        bstop, bmsg = L.update_borrow_stop(state, equity, blim)
        if bmsg:
            log.alert(bmsg)
        elif bstop:
            log.info(f"borrowing stop still on ({state['borrow_stop']['distance']:.1%} below the high)")
        lim_state["borrowing stop"] = (f"{'on' if bstop else 'off'}: {state['borrow_stop']['distance']:.1%} below the high "
                                       f"{state['high_equity']:,.0f}; on past {blim:.1%}, off within {blim / 2:.1%}")
        held_val = sum(q * close[t] for t, q in expected_positions(state["books"]).items())
        borrowed_now = max(held_val - equity, 0.0)
        res["limits"] = lim_state
        res["limit_levels"] = {"bad_day": L.BAD_DAY, "borrow_stop": blim, "borrow_back": blim / 2,
                               "high_equity": state["high_equity"], "distance": state["borrow_stop"]["distance"]}

        wild = {t: r["wild"] for t, r in reg.items()}
        steps = [("none", {})]
        if kres.get("core_kill"):
            steps.append(("core kill line", {"core_kill": True}))
        if bstop:
            steps.append(("borrowing stop", {**steps[-1][1], "borrow_stop": True}))
        if pause is not None:
            steps.append((pause_name, {**steps[-1][1], "pause": True, "pause_name": pause_name, "borrowed_now": borrowed_now}))
            if pause["mode"] == L.SELL_ALL:
                steps.append(("sell all", {**steps[-1][1], "sell_all": True}))
        plans, changed, blocked = [], {}, {}
        for name, lm in steps:
            d2 = json.loads(json.dumps(dec))
            tg, tnotes, funded = targets(sysd, funding, state["books"], d2, close, equity, wild, drop, lm)
            plans.append((name, plan_orders(session, state["books"], tg, funded), tg, tnotes, d2, funded))
        for (n0, o0, *_), (n1, o1, *_) in zip(plans, plans[1:]):
            q0 = {o["client_order_id"]: o["qty"] for o in o0}
            q1 = {o["client_order_id"]: o["qty"] for o in o1}
            for cid, q in q1.items():
                if q0.get(cid) != q:
                    changed.setdefault(cid, []).append(n1)
            for o in o0:
                if o["client_order_id"] not in q1:
                    blocked.setdefault(o["client_order_id"], (o, n1))
        _, orders, tg, tnotes, dec, funded = plans[-1]
        for o in orders:
            o["limit"] = ",".join(changed.get(o["client_order_id"], []))
        blocked_rows = [{**{k: o[k] for k in ("session", "client_order_id", "symbol", "side", "qty", "books")},
                         "type": "market", "tif": "opg", "limit": n, "status": f"not sent ({n})", "broker_id": "", "note": ""}
                        for cid, (o, n) in blocked.items() if cid not in {x["client_order_id"] for x in orders}]
        for n in tnotes:
            log.info(n)
        res["targets"] = tg
        tw: dict[str, float] = {}
        for book in tg.values():
            for t, q in book.items():
                tw[t] = tw.get(t, 0) + q * close[t] / equity
        res["target_weights"] = {t: round(w, 4) for t, w in tw.items() if w}
        res["decisions"] = dec
        check_risk(orders, state["books"], tg)

        # ---- orders: cancel the stops of exiting sleeves (sell all: every stop) first, then everything market-on-open
        for name, act in dec["sleeves"].items():
            b = state["books"].get(name, {})
            if act in ("exit", "close", "sell all") and b.get("stop_order_id"):
                if dry:
                    log.info(f"[dry run] would cancel stop {b['stop_order_id']} of {name}")
                else:
                    broker.cancel(b["stop_order_id"])
                    log.info(f"{name}: stop {b['stop_order_id']} canceled before its exit")
                    b.update(stop_order_id=None, stop_cid=None)
        rows = send_orders(broker, orders, dry, log)
        res["orders"] = rows
        res["blocked"] = blocked_rows
        for r in rows + blocked_rows:
            log.info(f"order {r['status']:22s} {r['side']:4s} {r['qty']:>6} {r['symbol']:5s} MOO opg  id={r['client_order_id']}"
                     + (f"  limit={r['limit']}" if r["limit"] else ""))
        if not rows:
            log.info("orders: none tonight")

        res["positions"] = broker.position_rows()
        res["sleeves"] = {k: v for k, v in state["books"].items() if k != "core"}
        res["core_now"] = state["books"]["core"]["shares"]
        res["result"] = "ok" + (" (with alerts)" if log.alerts else "")
        if not dry:
            stamp = started.isoformat(timespec="seconds")
            sent_ids = {r["client_order_id"] for r in rows if r["status"] in ("sent", "skipped (id exists)")}
            state["pending"] = [o for o in state.get("pending", []) if o["client_order_id"] not in sent_ids] + \
                               [o for o in orders if o["client_order_id"] in sent_ids]
            state.update(as_of=str(today), next_session=session, equity=equity, updated_at=stamp)
            state.pop("stopped_today", None)
            from .kill import TRADE_COLS
            _append_csv(LOGS / "sleeve_trades.csv", [{k: t[k] for k in TRADE_COLS} for t in state.pop("closed_today", [])])
            _append_csv(LOGS / "orders.csv", [{"run_at": stamp, **r} for r in rows + blocked_rows])
            sf.write_text(json.dumps(state, indent=2, default=str))
        return res
    except Stop as e:
        res["result"] = f"stopped: {e}"
        log.info(res["result"])
        return res
    except Exception as e:                                          # noqa: BLE001
        res["result"] = f"failed: {e}"
        log.alert(f"run failed: {e}")
        traceback.print_exc()
        return res
    finally:
        if made_lock and lock.exists():
            lock.unlink()
        if not dry:
            _append_csv(LOGS / "runs.csv", [{"run_at": res["run_at"], "as_of": res["as_of"], "mode": res["mode"],
                                            "result": res["result"], "equity": (res.get("account") or {}).get("equity", ""),
                                            "core": (res.get("decisions") or {}).get("core", ""), "ai_call": res["ai_call"],
                                            "orders_sent": sum(r["status"] == "sent" for r in res["orders"]),
                                            "orders_skipped": sum(r["status"].startswith("skipped") for r in res["orders"]),
                                            "alerts": len(log.alerts),
                                            "limits": "; ".join(f"{k}: {v}" for k, v in (res.get("limits") or {}).items())}])
            (LOGS / "last_run.json").write_text(json.dumps(res, indent=2, default=str))
            try:
                from . import live_report
                live_report.write()
                if LOGS == ROOT / "logs":                         # not in tests
                    from . import kill as K
                    K.section(rebuild=True)
            except Exception as e:                                  # noqa: BLE001
                print("dashboard section not updated:", e)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.bot")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--as-of", type=date.fromisoformat)
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--force", choices=["pause", "sell-all", "bad-day", "borrow-stop"],
                    help="dry run: act as if this limit were on")
    ap.add_argument("--json", type=Path, help="dry run: also write the run's result here (outside logs/)")
    a = ap.parse_args(argv)
    if a.as_of and not a.dry_run:
        ap.error("only the dry run takes --as-of")
    if a.offline and not a.dry_run:
        ap.error("only the dry run takes --offline")
    if a.force and not a.dry_run:
        ap.error("only the dry run takes --force")
    res = run(dry=a.dry_run, as_of=a.as_of, offline=a.offline, force=a.force)
    if a.json:
        a.json.write_text(json.dumps(res, indent=2, default=str))
    print("result:", res["result"])
    return 0 if res["result"].startswith("ok") or "wasn't a trading day" in res["result"] else 1


if __name__ == "__main__":
    sys.exit(main())
