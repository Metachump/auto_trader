import json

import pandas as pd
import pytest

from src import fed_calls as F
from src.ai_replay import override
from src.fed_redact import redact


def test_redact_hides_dates_names_rates_events():
    s = ("On Wednesday, March 16, 2022, the Federal Open Market Committee raised the rate to 1/4 to 1/2 percent "
         "and by 0.5 percentage point. The invasion of Ukraine by Russia and the pandemic weigh on the U.S. economy. "
         "Beginning in June, the Committee will act; see https://www.federalreserve.gov/x.htm. "
         "Voting for the action were Jerome H. Powell, Chair; John C. Williams, Vice Chair; and Lael Brainard. "
         "Neel Kashkari voted as an alternate member. COVID-19 cases rose in 2021.")
    r = redact(s)
    for bad in ("March", "Wednesday", "June", "2022", "2021", "Ukraine", "Russia", "U.S.", "Powell", "Williams",
                "Brainard", "Kashkari", "COVID", "pandemic", "percent", "http", "Federal", "Committee"):
        assert bad not in r, bad
    for tag in ("[YEAR]", "[RATE]", "[NAME]", "[EVENT]"):
        assert tag in r
    assert "Vice Chair" in r
    assert redact(s) == r                      # the same way every time


def test_check_rules():
    assert F.check('{"action": "hold", "days": 0, "reason": "Nothing changed."}')[0]
    assert F.check('{"action": "cash", "days": 20, "reason": "Rates are rising fast."}')[0]
    assert not F.check('{"action": "hold", "days": 5, "reason": "x."}')[0]
    assert not F.check('{"action": "QQQ", "days": 7, "reason": "x."}')[0]
    assert not F.check('{"action": "SPY", "days": 5, "reason": "x."}')[0]
    assert not F.check('{"action": "GLD", "days": 5, "reason": "One. Two."}')[0]
    assert not F.check('not json')[0]


def test_override_timing_and_replacement():
    idx = pd.bdate_range("2024-01-01", periods=40)
    calls = [{"date": str(idx[5].date()), "action": "cash", "days": 5},
             {"date": str(idx[8].date()), "action": "hold", "days": 0},
             {"date": str(idx[20].date()), "action": "GLD", "days": 10}]
    ov = override(calls, idx, "QQQ", "GLD", "BIL")
    # cash set at closes 5..7 (opens 6..8), then the hold at close 8 ends it
    f = lambda v: v if isinstance(v, str) else None
    assert [f(v) for v in ov.iloc[4:10]] == [None, "BIL", "BIL", "BIL", None, None]
    assert [f(v) for v in ov.iloc[19:31]] == [None] + ["GLD"] * 10 + [None]


def test_seal_matches_and_files_never_overwrite(tmp_path, monkeypatch):
    rec = F.verify_seal()
    assert len(rec["files"]) == 76
    monkeypatch.setattr(F, "OUT", tmp_path)
    F.save("dated", "2099-01-01", {"a": 1})
    with pytest.raises(FileExistsError):
        F.save("dated", "2099-01-01", {"a": 2})
    assert json.loads((tmp_path / "dated" / "2099-01-01.json").read_text()) == {"a": 1}


def test_prompt_file_matches_config():
    assert F.instructions() == F.write_prompt()
    assert "QQQ when QQQ is above its 200-day average, and GLD when it's below" in F.instructions()
