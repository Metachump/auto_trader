"""Risk limits on top of the rules (Prompt 8b). They can stop the bot opening new trades or borrowing;
they never change config/system.yaml.

  Pause           a file named PAUSE in the project folder. No new sleeve trades, nothing new borrowed;
                  the core keeps its rule and open trades keep their exits and stops. First line
                  "sell all": cancel every stop and sell every position at the next open, then stay
                  paused holding nothing. The pause ends when the file is gone.
  Bad-day stop    tonight's equity more than 5% below the previous close's: make PAUSE with the reason
                  and the drop on its first line. Nothing new opens until the file is removed.
  Borrowing stop  equity further below its highest close than the full account's training max drawdown
                  (results/account.json): new sleeve trades take their slot out of the core instead of
                  borrowing. Borrowing comes back once equity is within half that distance of its high,
                  or when you say so (python -m src.limits borrow-resume).

    python -m src.limits status | pause | sell-all | resume | borrow-resume
"""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from . import settings as S

NY = ZoneInfo("America/New_York")
ROOT = S.ROOT
PAUSE = ROOT / "PAUSE"
STATE = ROOT / "logs" / "state.json"
BAD_DAY = 0.05
SELL_ALL = "sell all"


def read_pause(path: Path | None = None) -> dict | None:
    """None when there's no PAUSE file; else {"mode": "pause" or "sell all", "line": first line}."""
    p = path or PAUSE
    if not p.exists():
        return None
    first = (p.read_text(encoding="utf-8", errors="replace").splitlines() or [""])[0].strip()
    return {"mode": SELL_ALL if first.lower() == SELL_ALL else "pause", "line": first or "paused"}


def write_pause(line: str, path: Path | None = None) -> None:
    (path or PAUSE).write_text(line.rstrip() + "\n", encoding="utf-8")


def remove_pause(path: Path | None = None) -> bool:
    p = path or PAUSE
    if p.exists():
        p.unlink()
        return True
    return False


def borrow_limit(account_json: Path | None = None) -> float:
    """The full account's max drawdown on training, as a positive fraction."""
    o = json.loads((account_json or ROOT / "results" / "account.json").read_text())
    return abs(float(o["final"]["on_top"]["train"]["max_drawdown"]))


def bad_day(equity: float, last_equity: float) -> float | None:
    """The drop as a positive fraction when it's more than 5%, else None."""
    if last_equity <= 0:
        return None
    drop = 1 - equity / last_equity
    return drop if drop > BAD_DAY else None


def update_borrow_stop(state: dict, equity: float, limit: float) -> tuple[bool, str | None]:
    """Keeps the highest equity at any close and turns the borrowing stop on or off.
    Returns (on, message when it changed)."""
    high = max(float(state.get("high_equity") or 0), equity)
    state["high_equity"] = high
    bs = state.setdefault("borrow_stop", {"on": False, "armed": True})
    dist = 1 - equity / high if high > 0 else 0.0
    bs["distance"] = round(dist, 6)
    msg = None
    if dist <= limit / 2:
        if bs.get("on"):
            msg = f"borrowing stop off: equity {equity:,.0f} is back within {limit / 2:.1%} of its high {high:,.0f}"
        bs.update(on=False, armed=True)
    elif dist > limit and bs.get("armed", True) and not bs.get("on"):
        bs.update(on=True, since=datetime.now(NY).isoformat(timespec="seconds"))
        msg = (f"borrowing stop on: equity {equity:,.0f} is {dist:.1%} below its high {high:,.0f}, past the "
               f"{limit:.1%} training max drawdown; new sleeve trades take their slot from the core")
    return bool(bs.get("on")), msg


def borrow_resume(state: dict) -> None:
    """You said so: borrowing comes back now, and the stop re-arms once equity is within half the distance."""
    bs = state.setdefault("borrow_stop", {})
    bs.update(on=False, armed=False, resumed_at=datetime.now(NY).isoformat(timespec="seconds"))


def describe() -> str:
    p = read_pause()
    lim = borrow_limit()
    st = json.loads(STATE.read_text()) if STATE.exists() else {}
    bs = st.get("borrow_stop", {})
    lines = [f"pause: {'off' if p is None else p['mode'] + ' (' + p['line'] + ')'}",
             f"bad-day stop at: {BAD_DAY:.0%} below the previous close",
             f"borrowing stop at: {lim:.1%} below the high (back within {lim / 2:.1%}); "
             f"now {'on' if bs.get('on') else 'off'}, high {st.get('high_equity', 'not yet')}"]
    return "\n".join(lines)


def main(argv=None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    cmd = (argv or ["status"])[0]
    if cmd == "pause":
        write_pause(f"paused by hand {datetime.now(NY):%Y-%m-%d %H:%M}")
    elif cmd == "sell-all":
        write_pause(SELL_ALL)
    elif cmd == "resume":
        print("PAUSE removed" if remove_pause() else "no PAUSE file")
    elif cmd == "borrow-resume":
        st = json.loads(STATE.read_text())
        borrow_resume(st)
        STATE.write_text(json.dumps(st, indent=2, default=str))
    elif cmd != "status":
        print(__doc__); return 2
    print(describe())
    return 0


if __name__ == "__main__":
    sys.exit(main())
