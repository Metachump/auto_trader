"""Store the Alpaca paper keys in Windows Credential Manager (or the OS keyring elsewhere).

    python -m src.keys_setup            # prompts for each field; input is hidden for the keys
    python -m src.keys_setup --delete   # removes them

Each field is saved as a generic credential named ALPACA_...@auto_trader (service "auto_trader").
"""
from __future__ import annotations

import getpass
import sys

import keyring

from .keys import FIELDS, OPTIONAL, SECRET_FIELDS, SERVICE


def main(argv=None) -> None:
    argv = sys.argv[1:] if argv is None else argv
    print("keyring backend:", type(keyring.get_keyring()).__name__)
    if "--delete" in argv:
        for f in FIELDS:
            try:
                keyring.delete_password(SERVICE, f); print(f, "deleted")
            except keyring.errors.PasswordDeleteError:
                print(f, "was not stored")
        return
    for f in FIELDS:
        if f in SECRET_FIELDS:
            tag = ", optional" if f in OPTIONAL else ""
            v = getpass.getpass(f"{f} (hidden{tag}, Enter to skip/keep current): ").strip()
        else:
            v = input(f"{f} [true]: ").strip() or "true"
        if v:
            keyring.set_password(SERVICE, f, v)
            print(f, "saved")
    print("Now run: python -m src.keys_check")


if __name__ == "__main__":
    main()
