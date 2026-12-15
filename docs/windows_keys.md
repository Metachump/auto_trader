# Alpaca keys on Windows (Credential Manager)

The bot looks for each field in this order: the process environment, then `.env`, then
Windows Credential Manager (service `auto_trader`, through the `keyring` package). Nothing
prints a key. `.env` is gitignored; with Credential Manager you don't need a `.env` at all.

Fields: `ALPACA_API_KEY`, `ALPACA_SECRET_KEY` (secrets), `ALPACA_PAPER` (must be `true`),
`TELEGRAM_BOT_TOKEN`, `TELEGRAM_CHAT_ID` (optional until Prompt 9).

## One-time setup (PowerShell, in the repo folder)

```powershell
git pull
py -3.12 -m venv .venv            # skip if .venv exists
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m src.keys_setup      # prompts; keys are typed hidden; ALPACA_PAPER defaults to true
.\.venv\Scripts\python -m src.keys_check      # prints only set / NOT SET and where each came from
```

Alternatives, one field at a time (each prompts for the value, hidden):

```powershell
.\.venv\Scripts\python -m keyring set auto_trader ALPACA_API_KEY
.\.venv\Scripts\python -m keyring set auto_trader ALPACA_SECRET_KEY
.\.venv\Scripts\python -m keyring set auto_trader ALPACA_PAPER        # type: true
.\.venv\Scripts\python -m keyring set auto_trader TELEGRAM_BOT_TOKEN
.\.venv\Scripts\python -m keyring set auto_trader TELEGRAM_CHAT_ID
```

They show up in Control Panel > Credential Manager > Windows Credentials as generic
credentials for `auto_trader`. To list them: `cmdkey /list | Select-String auto_trader`.
To remove them all: `.\.venv\Scripts\python -m src.keys_setup --delete`.

## Prompt 8 checks, in order

```powershell
.\.venv\Scripts\python -m src.keys_check                # stop if ALPACA_PAPER isn't true
.\.venv\Scripts\python -m src.connect                   # status, equity, cash, buying power, multiplier, positions, orders
.\.venv\Scripts\python -m pytest -q tests\test_signals.py tests\test_orders.py tests\test_ai_call.py
.\.venv\Scripts\python -m src.bot --dry-run             # on a trading day after the close; else add --as-of YYYY-MM-DD
.\.venv\Scripts\python -m src.test_order                # 1 SPY limit buy at half the last close, day order, then canceled
```

Real paper run (7:00 pm to midnight New York, trading days): `.\.venv\Scripts\python -m src.bot`.
Morning check (9:35 to 11:00 am): `.\.venv\Scripts\python -m src.morning`.
