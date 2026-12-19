"""Prompt 10: the Fed check's fixed rules."""
import json
from datetime import date, datetime
from zoneinfo import ZoneInfo

import pytest

from src import fed_check as F

NY = ZoneInfo("America/New_York")
LINKS = [(date(2026, 10, 28), "https://x/monetary20261028a.htm"), (date(2026, 12, 9), "https://x/monetary20261209a.htm")]


@pytest.fixture
def tmp(tmp_path, monkeypatch):
    for name, sub in (("CALLS", "calls/fed"), ("PRACTICE", "calls/practice"), ("LOGS", "logs")):
        (tmp_path / sub).mkdir(parents=True, exist_ok=True)
        monkeypatch.setattr(F, name, tmp_path / sub)
    monkeypatch.setattr(F, "MISSED", tmp_path / "calls/fed/missed.csv")
    monkeypatch.setattr(F, "PENDING", tmp_path / "logs/fed_pending.json")
    monkeypatch.setattr(F, "MESSAGE", tmp_path / "logs/fed_message.txt")
    monkeypatch.setattr(F, "core_now", lambda today: ("GLD", str(today)))
    monkeypatch.setattr(F, "text_of", lambda d, u: f"The Federal Reserve on December 9, {d.year} held rates at 3-1/2 percent.")
    monkeypatch.setattr(F, "report", lambda now=None: None)
    sent = []
    import src.notify as N
    monkeypatch.setattr(N, "send", lambda t: sent.append(t) or "test")
    return sent


def test_holidays_and_age():
    assert not F.is_trading_day(date(2026, 12, 25)) and not F.is_trading_day(date(2026, 11, 26))
    assert not F.is_trading_day(date(2026, 4, 3))          # Good Friday 2026
    assert F.age_trading_days(date(2026, 12, 9), date(2026, 12, 9)) == 0
    assert F.age_trading_days(date(2026, 12, 9), date(2026, 12, 16)) == 5
    assert F.age_trading_days(date(2026, 12, 9), date(2026, 12, 18)) == 7
    assert F.age_trading_days(date(2026, 12, 22), date(2026, 12, 29)) == 4   # Christmas skipped


def test_fresh_statement_needs_call_and_message_hides_dates(tmp):
    r = F.prepare(now=datetime(2026, 12, 9, 17, 0, tzinfo=NY), links=LINKS)
    assert r["status"] == "needs call" and r["core_holds"] == "GLD"
    msg = F.MESSAGE.read_text()
    assert "December" not in msg and "2026" not in msg and "percent" not in msg and "Federal Reserve" not in msg


def test_too_old_missed_once(tmp):
    now = datetime(2026, 12, 18, 17, 0, tzinfo=NY)
    r1 = F.prepare(now=now, links=LINKS)
    r2 = F.prepare(now=now, links=LINKS)
    assert r1["status"] == r2["status"] == "too old"
    assert r1["first_time"] and not r2["first_time"]
    assert len(F.missed_rows()) == 1 and len(tmp) == 1       # one row, one alert
    assert not F.PENDING.exists()


def test_save_once_never_overwrite(tmp):
    now = datetime(2026, 12, 9, 17, 0, tzinfo=NY)
    F.prepare(now=now, links=LINKS)
    r = F.save('{"action": "cash", "days": 10, "reason": "Inflation is still high."}', "m", now=now)
    assert r["status"] == "saved"
    j = json.loads((F.CALLS / "2026-12-09.json").read_text())
    assert j["saved_at"] == "2026-12-09T17:00:00-05:00" and j["pass"] == "hidden"
    assert F.prepare(now=now, links=LINKS)["status"] == "already saved"


def test_bad_reply_not_saved(tmp):
    now = datetime(2026, 12, 9, 17, 0, tzinfo=NY)
    F.prepare(now=now, links=LINKS)
    assert F.save('{"action": "hold", "days": 5, "reason": "x."}', "m", now=now)["status"] == "bad reply"
    assert not (F.CALLS / "2026-12-09.json").exists()


def test_practice_goes_to_practice_and_starts_with_practice(tmp):
    now = datetime(2026, 12, 18, 17, 0, tzinfo=NY)
    assert F.prepare(practice=True, now=now, links=LINKS)["status"] == "needs call"
    r = F.save('{"action": "GLD", "days": 20, "reason": "Growth is slowing."}', "m", practice=True, now=now)
    assert (F.PRACTICE / "2026-12-09.json").exists()
    assert r["message"].startswith("PRACTICE") and not list(F.CALLS.glob("*.json"))
    F.prepare(practice=True, now=now, links=LINKS)
    F.save('{"action": "hold", "days": 0, "reason": "Nothing changed."}', "m", practice=True, now=now)
    assert (F.PRACTICE / "2026-12-09-2.json").exists()       # never overwritten


def test_bot_never_reads_practice():
    from src import bot
    with pytest.raises(ValueError):
        bot.load_calls(F.ROOT / "calls" / "practice")
