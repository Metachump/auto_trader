"""The morning check, 9:35 to 11:00 am New York time on trading days.

Reads the fills from the open and updates logs/state.json; places each filled sleeve entry's
good-til-canceled stop (the sleeve's stop percentage below the fill, rounded down to the cent) and
saves its order id; checks every sleeve's stop is still open and places it again at the same price
if it's gone without filling; alerts for any order that didn't fill.

    python -m src.morning            real paper check
    python -m src.morning --dry-run  reads and prints, places nothing, writes nothing
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, time, timedelta

from . import limits as L
from .bot import LOGS, NY, Log, load_system, settle


def run(dry: bool = False, broker=None, now: datetime | None = None) -> str:
    log = Log(dry)
    now = now or datetime.now(NY)
    today = now.date()
    if not dry:
        from .keys import load, paper_flag
        if not paper_flag(load()[0]):
            return "stopped: ALPACA_PAPER is not true"
        if not (time(9, 35) <= now.time() <= time(11, 0)):
            return f"stopped: outside 9:35 to 11:00 am New York time ({now:%H:%M})"
    if broker is None:
        from .broker import AlpacaBroker
        broker = AlpacaBroker()
    if today not in {c["date"] for c in broker.calendar(today - timedelta(days=1), today)}:
        log.info(f"{today} isn't a trading day")
        return "not a trading day"
    sf = LOGS / "state.json"
    if not sf.exists():
        log.info("no logs/state.json yet: nothing to check")
        return "ok (no state)"
    state = json.loads(sf.read_text())
    sysd, _ = load_system()
    p = L.read_pause()
    probs = settle(broker, sysd, state, str(today), log, place=not dry, restop=not (p and p["mode"] == L.SELL_ALL))
    for p in probs:
        log.alert(p)
    still = [o["client_order_id"] for o in state.get("pending", []) if o["session"] <= str(today)]
    for cid in still:
        log.alert(f"order didn't fill by the morning check: {cid}")
    state.pop("stopped_today", None)
    if dry:
        state.pop("closed_today", None)
    if not dry:
        from .bot import _append_csv
        from .kill import TRADE_COLS
        _append_csv(LOGS / "sleeve_trades.csv", [{k: t[k] for k in TRADE_COLS} for t in state.pop("closed_today", [])])
        state["morning_at"] = now.isoformat(timespec="seconds")
        sf.write_text(json.dumps(state, indent=2, default=str))
    return "ok" + (" (with alerts)" if log.alerts else "")


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.morning")
    ap.add_argument("--dry-run", action="store_true")
    r = run(dry=ap.parse_args(argv).dry_run)
    print("result:", r)
    return 0 if r.startswith(("ok", "not a")) else 1


if __name__ == "__main__":
    sys.exit(main())
