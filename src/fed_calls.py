"""Prompt 7: the Fed-call replay plumbing.

- write_prompt(): fills the instructions from config/system.yaml into src/fed_call_prompt.txt
- packets(kind): one packet per replay statement, kind = "dated" or "hidden"
- message(packet): the exact text a fresh helper gets (instructions word for word + packet)
- check(reply): the reply rules (one of four actions, 0 days for hold, 5/10/20 otherwise, one sentence)
- save(kind, date, record): writes results/ai_replay/<kind>/<date>.json once, never overwrites
- seal() / verify_seal(): results/ai_replay/sealed.json with a sha256 of every call file

    .venv/bin/python -m src.fed_calls prompt     # write the prompt file
    .venv/bin/python -m src.fed_calls seal       # after both passes
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from datetime import date

from . import account as A
from . import settings as S
from . import signals
from .data import load_bars
from .fed_redact import redact

ROOT = S.ROOT
FED = ROOT / "data" / "fed"
PROMPT = ROOT / "src" / "fed_call_prompt.txt"
OUT = ROOT / "results" / "ai_replay"
SEAL = OUT / "sealed.json"
MODEL = "Claude Sonnet 5.5 (pplx_asi_sonnet), reasoning effort low, one fresh sandboxed subagent per call"

TEMPLATE = (
    "Read the current and previous Fed policy statements and what the core holds now. "
    "The core holds <engine> when <engine> is above its <line>-day average, and <safe> when it's below. "
    "Make your own judgment about what the core should hold for the next few weeks. "
    "Pick one action: hold (no change), <engine>, <safe> or cash. "
    "For anything but hold, pick how many trading days it lasts: 5, 10 or 20. Hold is always 0 days. "
    "The action starts at the next market open and then ends. "
    "Give exactly one sentence of reasoning, based only on these statements. "
    'Reply with only this JSON: {"action": "...", "days": 0, "reason": "..."}'
)


def core_cfg():
    return A.load_system()["core"]


def write_prompt() -> str:
    c = core_cfg()
    text = (TEMPLATE.replace("<engine>", c["engine"]).replace("<safe>", c["safe"])
            .replace("<line>", str(c["line_days"])))
    PROMPT.write_text(text + "\n")
    return text


def instructions() -> str:
    return PROMPT.read_text().strip()


def sources():
    with (FED / "sources.csv").open() as fh:
        return list(csv.DictReader(fh))


def core_held():
    """What the core held at each close (trend switch, no layer)."""
    c = core_cfg()
    cfg = S.load()
    bars = load_bars([c["engine"], c["safe"]], cfg.data_start, cfg.data_end)
    w = signals.trend_switch(bars, c["engine"], c["safe"], int(c["line_days"]))
    return w[c["engine"]].map(lambda v: c["engine"] if v > 0 else c["safe"])


def packets(kind: str) -> list[dict]:
    assert kind in ("dated", "hidden")
    rows = sources()
    held = core_held()
    out = []
    for i, r in enumerate(rows):
        if r["role"] != "replay":
            continue
        prev = rows[i - 1]
        cur_t = (FED / f"{r['date']}.txt").read_text()
        prev_t = (FED / f"{prev['date']}.txt").read_text()
        d = held.index[held.index <= r["date"]][-1]
        holds = held.loc[d]
        if kind == "hidden":
            cur_t, prev_t = redact(cur_t), redact(prev_t)
            text = ("CURRENT STATEMENT:\n" + cur_t.strip() + "\n\nPREVIOUS STATEMENT:\n" + prev_t.strip()
                    + f"\n\nTHE CORE HELD AT THAT DAY'S CLOSE: {holds}")
        else:
            text = (f"CURRENT STATEMENT (released {r['date']}):\n" + cur_t.strip()
                    + f"\n\nPREVIOUS STATEMENT (released {prev['date']}):\n" + prev_t.strip()
                    + f"\n\nTHE CORE HELD AT THE CLOSE ON {r['date']}: {holds}")
        out.append({"date": r["date"], "kind": kind, "held": holds, "packet": text})
    return out


def message(packet_text: str) -> str:
    return instructions() + "\n\n" + packet_text


def _sentences(s: str) -> int:
    s = s.strip()
    # sentence ends: . ! ? followed by space+capital or end; ignore abbreviations like U.S.
    body = re.sub(r"\b(?:U\.S|e\.g|i\.e|vs|etc)\.", "X", s)
    return len(re.findall(r"[.!?](?=\s+[A-Z\[]|\s*$)", body)) or (1 if body else 0)


def check(reply: str):
    """Returns (ok, parsed or None, problem)."""
    c = core_cfg()
    try:
        m = re.search(r"\{.*\}", reply, re.S)
        j = json.loads(reply.strip() if reply.strip().startswith("{") else m.group())
    except Exception:
        return False, None, "not JSON"
    if set(j) != {"action", "days", "reason"}:
        return False, j, "wrong keys"
    acts = {"hold", c["engine"], c["safe"], "cash"}
    if j["action"] not in acts:
        return False, j, "action not one of " + ", ".join(sorted(acts))
    if not isinstance(j["days"], int) or isinstance(j["days"], bool):
        return False, j, "days not a whole number"
    if j["action"] == "hold" and j["days"] != 0:
        return False, j, "hold needs 0 days"
    if j["action"] != "hold" and j["days"] not in (5, 10, 20):
        return False, j, "days must be 5, 10 or 20"
    if not isinstance(j["reason"], str) or _sentences(j["reason"]) != 1:
        return False, j, "reason must be exactly one sentence"
    return True, j, ""


def save(kind: str, d: str, record: dict):
    p = OUT / kind / f"{d}.json"
    p.parent.mkdir(parents=True, exist_ok=True)
    if p.exists():
        raise FileExistsError(f"{p} already saved; never overwrite")
    with p.open("x") as fh:
        json.dump(record, fh, indent=2)
    return p


def _sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def seal():
    if SEAL.exists():
        raise FileExistsError("sealed.json already exists")
    n = len(packets("dated"))
    files = {}
    for kind in ("dated", "hidden"):
        fs = sorted((OUT / kind).glob("*.json"))
        assert len(fs) == n, f"{kind}: {len(fs)} files, expected {n}"
        for f in fs:
            files[str(f.relative_to(ROOT))] = _sha(f)
    rec = {"sealed_on": date.today().isoformat(), "model": MODEL, "calls_per_pass": n, "files": files}
    with SEAL.open("x") as fh:
        json.dump(rec, fh, indent=2)
    return rec


def verify_seal():
    if not SEAL.exists():
        raise RuntimeError("results/ai_replay/sealed.json doesn't exist; nothing gets scored before it does")
    rec = json.loads(SEAL.read_text())
    for f, h in rec["files"].items():
        if _sha(ROOT / f) != h:
            raise RuntimeError(f"{f} changed after sealing")
    return rec


def load_calls(kind: str) -> list[dict]:
    verify_seal()
    return [json.loads(p.read_text()) for p in sorted((OUT / kind).glob("*.json"))]


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "prompt"
    if cmd == "prompt":
        print(write_prompt())
    elif cmd == "seal":
        print(json.dumps(seal(), indent=2)[:400])
    elif cmd == "packets":
        for p in packets(sys.argv[2]):
            print(p["date"], p["held"], len(p["packet"]))
