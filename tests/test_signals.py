"""On each of the last 60 trading days in the research data, the bot's signals match the backtest's.

The bot only sees bars up to that day and decides from the state the backtest was in. The backtest's
answer comes from the same functions run on all the data: the core pick account.run uses
(signals.core_holding) and each sleeve's trade machine (enter / exit at the next open)."""
import numpy as np
import pandas as pd
import pytest

from src import account as A, bot, signals
from src import settings as S


@pytest.fixture(scope="module")
def setup():
    sysd = A.load_system()
    cfg = S.load()
    bars = A._bars_for(sysd, cfg.data_end)
    return sysd, bars


def test_bot_signals_match_backtest_last_60_days(setup):
    sysd, bars = setup
    idx = next(iter(bars.values())).index
    core = sysd["core"]
    full_core = signals.core_holding(bars, core["engine"], core["safe"], core["line_days"])
    machines = {}
    for s in sysd["sleeves"]:
        fn, _ = A.FAMILY[s["family"]]
        machines[s["name"]] = fn(bars, s["ticker"], **A.sleeve_params(s))
    checked = 0
    for d in range(len(idx) - 60, len(idx)):
        day = idx[d]
        cut = {t: df.loc[:day] for t, df in bars.items()}
        books = bot.empty_books(sysd)
        want = {}
        for s in sysd["sleeves"]:
            m = machines[s["name"]]
            hold = bool(m["holding"].iloc[d])
            if hold:
                ent = m.index[: d + 1][m["enter"].to_numpy()[: d + 1]][-1]
                books[s["name"]].update(in_trade=True, shares=1, entry_date=str(ent.date()))
            pos = m["pos"].iloc[d]
            want[s["name"]] = "exit" if hold and pos == 0 else ("enter" if not hold and pos == 1 else "no change")
        got = bot.decide(sysd, cut, books)
        assert got["core"] == full_core.iloc[d], day
        assert got["sleeves"] == want, (day, got["sleeves"], want)
        checked += 1
    assert checked == 60


def test_bot_reads_the_signals_from_signals_py():
    import inspect
    src = inspect.getsource(bot)
    for name in ("signals.core_holding", "signals.RULES", "signals.sleeve_tonight", "signals.regime", "signals.ai_call_covering"):
        assert name in src
