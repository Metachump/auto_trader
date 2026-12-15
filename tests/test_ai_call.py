"""AI call coverage: a call saved after a session's open doesn't cover that session; a call covers
exactly its number of days; hold changes nothing; with ai_layer false nothing changes."""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from src import bot, signals

NY = ZoneInfo("America/New_York")
DAYS = [date(2026, 3, 2) + timedelta(days=i) for i in range(40)]
DAYS = [d for d in DAYS if d.weekday() < 5]
OPENS = [datetime.combine(d, time(9, 30), NY) for d in DAYS]
SYS = {"core": {"engine": "QQQ", "safe": "GLD"}, "cash": "BIL", "ai_layer": True}


def call(saved, action="cash", days=5):
    return {"date": "x", "saved_at": saved, "action": action, "days": days}


def covered(calls):
    return [i for i in range(len(OPENS)) if signals.ai_call_covering(calls, OPENS, i) is not None]


def test_saved_after_open_skips_that_session():
    c = call(OPENS[3] + timedelta(minutes=1))            # 9:31 on session 3
    assert covered([c])[0] == 4
    c = call(OPENS[3] - timedelta(minutes=1))            # 9:29: covers session 3
    assert covered([c])[0] == 3
    c = call(datetime.combine(DAYS[2], time(14, 0), NY))  # 2 pm statement: next open
    assert covered([c])[0] == 3


def test_covers_exactly_its_days():
    for n in (5, 10, 20):
        c = call(datetime.combine(DAYS[1], time(14, 0), NY), days=n)
        assert covered([c]) == list(range(2, 2 + n))


def test_newer_call_replaces_older():
    a = call(datetime.combine(DAYS[0], time(14, 0), NY), "GLD", 20)
    b = call(datetime.combine(DAYS[4], time(14, 0), NY), "cash", 5)
    assert signals.ai_call_covering([a, b], OPENS, 3)["action"] == "GLD"
    assert signals.ai_call_covering([a, b], OPENS, 5)["action"] == "cash"
    assert signals.ai_call_covering([a, b], OPENS, 10) is None     # b ended; a was replaced


def test_hold_changes_nothing():
    h = call(datetime.combine(DAYS[1], time(14, 0), NY), "hold", 0)
    for i in range(len(OPENS)):
        assert bot.ai_core(SYS, "QQQ", [h], OPENS, i)[0] == "QQQ"
    a = call(datetime.combine(DAYS[0], time(14, 0), NY), "GLD", 20)
    assert bot.ai_core(SYS, "QQQ", [a, h], OPENS, 5)[0] == "QQQ"     # a newer hold ends the GLD call


def test_layer_on_uses_the_call_and_cash_means_the_cash_ticker():
    c = call(datetime.combine(DAYS[1], time(14, 0), NY), "cash", 5)
    assert bot.ai_core(SYS, "QQQ", [c], OPENS, 2)[0] == "BIL"
    assert bot.ai_core(SYS, "QQQ", [c], OPENS, 7)[0] == "QQQ"


def test_layer_off_changes_nothing():
    off = {**SYS, "ai_layer": False}
    c = call(datetime.combine(DAYS[1], time(14, 0), NY), "cash", 5)
    t, txt = bot.ai_core(off, "QQQ", [c], OPENS, 2)
    assert t == "QQQ" and "seen, layer off" in txt
    assert bot.ai_core(off, "QQQ", [], OPENS, 2) == ("QQQ", "no active call")


def test_never_reads_practice(tmp_path):
    import pytest
    with pytest.raises(ValueError):
        bot.load_calls(tmp_path / "calls" / "practice")
