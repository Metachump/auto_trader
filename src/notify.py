"""Send me a message: Telegram when TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID are set (environment,
.env or Windows Credential Manager, the same order as src/keys.py), otherwise logs/alerts.log only.

    python -m src.notify "text"
"""
from __future__ import annotations

import sys
from datetime import datetime
from zoneinfo import ZoneInfo

from . import settings as S

LOGS = S.ROOT / "logs"
NY = ZoneInfo("America/New_York")


def _log(text: str) -> None:
    LOGS.mkdir(exist_ok=True)
    with (LOGS / "alerts.log").open("a", encoding="utf-8") as fh:
        fh.write(f"{datetime.now(NY).isoformat(timespec='seconds')} {text}\n")


def send(text: str) -> str:
    """Returns where it went: "telegram", or "logs/alerts.log (telegram not set up)" / "(telegram failed: ...)"."""
    _log(text)
    try:
        from .keys import load
        vals = load()[0]
    except Exception:                                            # noqa: BLE001
        vals = {}
    tok, chat = vals.get("TELEGRAM_BOT_TOKEN"), vals.get("TELEGRAM_CHAT_ID")
    if not (tok and chat):
        return "logs/alerts.log (telegram not set up)"
    try:
        import requests
        r = requests.post(f"https://api.telegram.org/bot{tok}/sendMessage",
                          data={"chat_id": chat, "text": text}, timeout=20)
        r.raise_for_status()
        return "telegram"
    except Exception as e:                                       # noqa: BLE001
        return f"logs/alerts.log (telegram failed: {type(e).__name__})"


if __name__ == "__main__":
    print(send(" ".join(sys.argv[1:]) or "test message from auto_trader"))
