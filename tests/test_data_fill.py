"""When Yahoo has no bar for today, the bot fills that one day from Alpaca's daily bar; with neither, it stops."""
from datetime import datetime, time, timedelta

import pandas as pd

from src import bot
from test_limits import NY, FakeBroker, world  # noqa: F401


def _run(bars, idx, fill):
    days = [d.date() for d in idx] + [idx[-1].date() + timedelta(days=3)]
    b = FakeBroker(days, 100_000.0)
    day = idx[-1]
    cut = {t: df.loc[:idx[-2]] for t, df in bars.items()}         # Yahoo is missing the last day
    return bot.run(dry=True, broker=b, bars=cut, now=datetime.combine(day.date(), time(19, 30), NY), today_fill=fill)


def test_missing_yahoo_bar_is_filled_from_alpaca(world):
    _, bars, idx = world
    day = idx[-1]
    fill = lambda ticks, d: {t: bars[t].loc[[day]] for t in ticks}  # noqa: E731
    r = _run(bars, idx, fill)
    assert r["result"].startswith("ok") and any("bar from Alpaca" in n for n in r["notes"])


def test_no_bar_anywhere_stops(world):
    _, bars, idx = world
    r = _run(bars, idx, lambda ticks, d: {})
    assert r["result"].startswith("stopped: data: last bar isn't")
