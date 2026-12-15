"""Where the bot finds its Alpaca keys. Secrets are never printed or logged.

Order, first hit wins for each field:
  1. the process environment (also what `pplx credentials run` or a CI secret sets)
  2. .env in the repo root (python-dotenv; .env is gitignored)
  3. Windows Credential Manager, through `keyring` (service "auto_trader", one entry per field).
     Store them with:  python -m src.keys_setup
"""
from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values

ROOT = Path(__file__).resolve().parents[1]
SERVICE = "auto_trader"
FIELDS = ("ALPACA_API_KEY", "ALPACA_SECRET_KEY", "ALPACA_PAPER", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
SECRET_FIELDS = ("ALPACA_API_KEY", "ALPACA_SECRET_KEY", "TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")
OPTIONAL = ("TELEGRAM_BOT_TOKEN", "TELEGRAM_CHAT_ID")   # phone alerts, Prompt 9
# In a sandbox where an HTTPS proxy injects the key headers, the keys never reach this process.
PROXY_FLAG = "AUTO_TRADER_KEYS_FROM_PROXY"


def _keyring_get(field: str) -> str | None:
    try:
        import keyring
        from keyring.backends import fail
        if isinstance(keyring.get_keyring(), fail.Keyring):
            return None
        return keyring.get_password(SERVICE, field)
    except Exception:
        return None


def load() -> tuple[dict[str, str | None], dict[str, str]]:
    """Returns (values, where each came from)."""
    dot = dotenv_values(ROOT / ".env") if (ROOT / ".env").exists() else {}
    vals, src = {}, {}
    proxy = (os.environ.get(PROXY_FLAG) or dot.get(PROXY_FLAG) or "").lower() == "true"
    for f in FIELDS:
        if os.environ.get(f):
            vals[f], src[f] = os.environ[f], "environment"
        elif dot.get(f):
            vals[f], src[f] = dot[f], ".env"
        elif (v := _keyring_get(f)):
            vals[f], src[f] = v, "Windows Credential Manager"
        elif proxy and f in ("ALPACA_API_KEY", "ALPACA_SECRET_KEY"):
            # placeholder: the proxy replaces the APCA headers on the wire
            vals[f], src[f] = "from-proxy", "sandbox credential proxy"
        else:
            vals[f], src[f] = None, "not set"
    return vals, src


def paper_flag(vals: dict) -> bool:
    return str(vals.get("ALPACA_PAPER") or "").strip().lower() == "true"


def trading_client():
    """TradingClient on the paper account. Refuses unless ALPACA_PAPER is true."""
    from alpaca.trading.client import TradingClient
    vals, _ = load()
    if not paper_flag(vals):
        raise SystemExit("ALPACA_PAPER is not true; the bot only trades the paper account.")
    if not (vals["ALPACA_API_KEY"] and vals["ALPACA_SECRET_KEY"]):
        raise SystemExit("Alpaca keys are not set; run python -m src.keys_check")
    return TradingClient(vals["ALPACA_API_KEY"], vals["ALPACA_SECRET_KEY"], paper=True)
