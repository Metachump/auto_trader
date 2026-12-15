"""Loads .env (then the environment and Windows Credential Manager) and prints only whether each
field is set and where it came from. Never prints a value. Exits 1 if ALPACA_PAPER isn't true."""
from __future__ import annotations

import sys

from .keys import FIELDS, OPTIONAL, load, paper_flag


def main() -> int:
    vals, src = load()
    for f in FIELDS:
        print(f"{f:18s} {'set' if vals[f] else 'NOT SET':8s} ({src[f]}){'  optional until Prompt 9' if f in OPTIONAL and not vals[f] else ''}")
    ok = paper_flag(vals)
    print("ALPACA_PAPER is true:", "yes" if ok else "NO - stop: the bot only runs against the paper account")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
