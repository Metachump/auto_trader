---
name: review
description: The Saturday review of the live bot. Each run does whichever parts are due, in order - weekly (every run), monthly (first run of a new month, if the bot was live last month), quarterly (first run after a quarter ends, if the bot was live by then) - writes reports/weekly, reports/monthly, reports/quarterly, sends the first three lines of each to Telegram and rebuilds dashboard section 13_reviews. May fix code that broke the rules or crashed. Never changes a rule, never makes a sleeve swap.
---

# Review

Run from the project folder (the auto_trader repo) on the PC that runs the bot: the logs, the
Alpaca keys and the Telegram keys are there. Python is `.\.venv\Scripts\python` (Windows) or
`.venv/bin/python` (Linux/Mac). `src/review.py` does every fixed step; you read what it wrote,
look for bugs, and add the "for later" ideas.

## Never
- Never change a rule. No edits to config/system.yaml, config/kill_rules.yaml,
  config/review_rules.yaml, CLAUDE.md, AGENTS.md, or any setting, threshold or ticker in code.
  A rule idea goes in the report's "For later (rule ideas, untested)" list; it goes through
  src/gates.py only if I choose to test it.
- Never make a sleeve swap. The quarterly part writes the exact `src.rotate ... --yes` command;
  I run it, or tell you to, after I say yes.
- Never remove or switch off a sleeve because of one bad week, or one losing month on its own.
  Only the kill check switches a sleeve off by itself (config/review_rules.yaml).
- Never place or cancel orders, and never edit logs/state.json or the PAUSE file.

## Steps

1. Run the fixed steps: `python -m src.review`. It prints JSON with each part's status:
   - weekly, every run: reads logs/, calls/fed and the week's Alpaca fills, reruns src/replay.py,
     and writes reports/weekly/<date>.md: the week's return, drawdown from the peak and trades,
     the paper vs backtest gaps by group, every error or warning in the logs, missed runs, any Fed
     call and whether the bot used it, and how far each sleeve is from its kill line. Before the
     bot has a paper run it says there's nothing to compare yet.
   - monthly, the first run of a new month if the bot was live last month: each live sleeve's
     trades against its testing (trades per month, win rate, average trade, drawdown against its
     kill line) and its status from config/review_rules.yaml, in reports/monthly/<YYYY-MM>.md.
     A month with fewer than 10 live trading days gets a short report that says so.
   - quarterly, the first run after a quarter ends if the bot was live by then: runs
     `python -m src.repick --as-of <the quarter's last trading day>`, compares its roster with the
     live sleeves, runs src/rotate.py's checks as a dry run for every change and writes the exact
     command for each, in reports/quarterly/<YYYY>-Q<n>.md. It changes nothing.
   - `pending (...)`: that part is missing data (no bars yet, Alpaca down). reviews/state.json
     keeps it pending and the next run tries again. Say so; don't work around it.
   - `already done`: reviews/state.json says this part was done. It isn't done twice.
   It sends the first three lines of each new report to Telegram (logs/alerts.log if Telegram
   isn't set up) and rebuilds dashboard section 13_reviews.
2. Read every report it wrote. Look for places where the bot didn't follow its rules or crashed:
   a rules gap in the replay (group "rules"), a traceback or "run failed" in the errors list, a
   missed run, an order the rules didn't call for. For each one that's a code bug:
   - fix the code (not a rule), add or adjust a test in tests/, run `python -m pytest -q tests`,
   - one git commit per fix with a plain message saying what broke and what changed, ending with
     the co-author line if the project asks for one,
   - add a line under "## Fixes" at the end of that report (before "For later") naming the commit.
   If the cause isn't clear, don't guess a fix: write what you found under "## Open questions".
3. Rule ideas you noticed (a threshold that looks wrong, a sleeve that looks weak) go in the
   report's "For later (rule ideas, untested)" list, replacing "None this time" if you add any.
   One bad week or one losing month is never a reason on its own.
4. If the quarterly part wrote a proposal, it's already been sent. Tell me the swaps, each one's
   checks, the exact commands, and that nothing changes until I say yes. When I say yes, run the
   command I approved (`python -m src.rotate --retire "<live sleeve>" --add "<bench sleeve>" --yes`);
   it reruns its checks and logs the change in logs/changes.csv.
5. If you changed code or rewrote a report after step 1, run `python -m src.review` again only if
   you need section 13 rebuilt (it won't redo finished parts). Commit the reports, any code fixes
   and the dashboard; push if this machine pushes (the PC usually doesn't; say which).
6. Tell me: each part's status and report path, the first three lines of each report, any fixes
   (with commits) and open questions, the "for later" list, and when each part is next due.
