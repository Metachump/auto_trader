"""Read the project settings from CLAUDE.md so every prompt uses the same values."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
_DATE = r"(\d{4}-\d{2}-\d{2})"


@dataclass(frozen=True)
class Settings:
    bar_size: str
    data_start: date
    data_end: date
    train_start: date
    train_end: date
    test_start: date
    test_end: date
    study_tickers: tuple[str, ...]
    market_ticker: str
    engine_candidates: tuple[str, ...]
    safe_candidates: tuple[str, ...]
    cash_ticker: str
    never_traded: tuple[str, ...]
    cost_rate: float
    starting_money: float

    @property
    def sleeve_tickers(self) -> tuple[str, ...]:
        skip = {self.cash_ticker, *self.never_traded}
        return tuple(t for t in self.study_tickers if t not in skip)


def _line(text: str, label: str) -> str:
    m = re.search(rf"^{re.escape(label)}:\s*(.+)$", text, re.M)
    if not m:
        raise ValueError(f"CLAUDE.md is missing '{label}:'")
    return m.group(1).strip()


def _tickers(s: str) -> tuple[str, ...]:
    return tuple(t.strip(".,") for t in s.split(".")[0].split())


def load(path: Path | None = None) -> Settings:
    text = (path or ROOT / "CLAUDE.md").read_text(encoding="utf-8")
    data = re.findall(_DATE, _line(text, "Data"))
    train_line = _line(text, "Training")
    tr = re.findall(_DATE, train_line)
    d = date.fromisoformat
    return Settings(
        bar_size=_line(text, "Bar size").split(".")[0],
        data_start=d(data[0]), data_end=d(data[1]),
        train_start=d(tr[0]), train_end=d(tr[1]),
        test_start=d(tr[2]), test_end=d(tr[3]),
        study_tickers=_tickers(_line(text, "Study tickers")),
        market_ticker=_tickers(_line(text, "Market ticker"))[0],
        engine_candidates=_tickers(_line(text, "Engine candidates")),
        safe_candidates=_tickers(_line(text, "Safe candidates")),
        cash_ticker=_tickers(_line(text, "Cash ticker"))[0],
        never_traded=_tickers(_line(text, "Studied but never traded")),
        cost_rate=float(re.search(r"([\d.]+)%", _line(text, "Cost")).group(1)) / 100,
        starting_money=float(re.sub(r"[^\d.]", "", _line(text, "Starting money").rstrip("."))),
    )
