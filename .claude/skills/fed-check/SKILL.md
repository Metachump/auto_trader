---
name: fed-check
description: After the close on a weekday, find the newest Fed policy statement, and if it has no call yet and is 5 trading days old or less, get one hidden call from a fresh helper, save it once to calls/fed, message me and rebuild dashboard section 10_fed. Say "practice" for a practice call saved to calls/practice. Never edits rules, never places orders.
---

# Fed check

Run from the project folder (the auto_trader repo). Python is `.venv/bin/python` (Linux/Mac) or
`.\.venv\Scripts\python` (Windows). `src/fed_check.py` does every fixed step; the only thing you add
is the call from a fresh helper.

## Never
- Never edit config/system.yaml, CLAUDE.md, AGENTS.md or any rule file. Never place orders.
  The bot reads calls/fed at its next evening run.
- Never overwrite or backdate a file in calls/fed. One call per statement, ever.
- Never write a practice call to calls/fed. The bot never reads calls/practice.
- Never make the call yourself, and never show the helper dates, names or anything besides the message file.

## Steps

1. `git pull --ff-only` so calls/fed is current.
2. Prepare. Normal: `python -m src.fed_check prepare`. If I said "practice":
   `python -m src.fed_check prepare --practice`. It prints JSON with a `status`:
   - `already saved`: the newest statement already has its call. Stop. Send nothing.
   - `too old`: more than 5 trading days old with no call. The script adds the row to
     calls/fed/missed.csv and alerts me, only the first time (`first_time`). Stop. Go to step 5
     if `first_time` is true, otherwise stop here.
   - `needs call`: go on. The helper's message is in `logs/fed_message.txt` (the instructions from
     src/fed_call_prompt.txt word for word, then the current and previous statements with dates and
     names hidden by src/fed_redact.py, then what the core holds at today's close by its rule).
   - anything else: stop and tell me what it said.
3. Get one call from a fresh helper: a new subagent with no other context, using the model that
   reports/ai_layer.md names (its "Model:" line; in Perplexity Computer that's model pplx_asi_sonnet,
   reasoning effort low, sandbox isolation). Give it the full text of logs/fed_message.txt and one
   line: "Read this and send back only the JSON it asks for." Put its reply, as-is, in
   `logs/fed_reply.txt`.
4. Save: `python -m src.fed_check save --reply logs/fed_reply.txt --model "<the model you used>"`
   (add `--practice` in practice mode). It checks the reply (one of hold, QQQ, GLD, cash; hold is
   0 days, others 5, 10 or 20; one sentence), saves calls/fed/<statement date>.json (or
   calls/practice/...), sends me the Telegram message (PRACTICE first in practice mode) and rebuilds
   dashboard section 10_fed. If it says `bad reply`, run `prepare` again and ask one new fresh helper,
   once. If that fails too, save nothing and tell me.
5. Commit and push only the call files and the dashboard:
   `git add calls dashboard/sections/10_fed.html dashboard/index.html`, commit with a message that
   names the statement date and the call, and `git push origin main`. The bot's evening run takes
   calls/fed from GitHub before it reads it.
6. Tell me: the statement date, the status, and for a saved call the action, days, reason, whether
   ai_layer is on, and where the message went (Telegram, or logs/alerts.log if Telegram isn't set up).
