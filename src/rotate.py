"""Swap a live sleeve for a bench sleeve (Prompt 12). Shows the checks; changes nothing without --yes.

    python -m src.rotate --retire "USO dip-buy" --add "XLI dip-buy"           show the checks only
    python -m src.rotate --retire "USO dip-buy" --add "XLI dip-buy" --yes     make the swap (after your yes)
    python -m src.rotate --dry-run                                            pick both sides, change nothing

The checks on the bench sleeve, before it's added:
  1. its ticker isn't used by a live sleeve (the one being retired doesn't count)
  2. its correlation with the core and with each live sleeve is 0.6 or lower (results/bench.csv)
  3. the account's return per drawdown (src/account.py) is at least as good with the swap as without,
     on training for sleeves from Prompts 4, 4b and 4c or any idea tested through src/gates.py,
     or on the recent year for a re-pick sleeve
  4. the evening run has this family's rules (signals.RULES), so it can trade it
With --yes and every check passed: the retired sleeve gets enabled: false (closed at the next open),
the new sleeve's line goes at the end of config/system.yaml, its kill line into config/kill_rules.yaml,
and the change into logs/changes.csv. It takes effect at the next evening run.
--dry-run: retires the live sleeve with the lowest return per drawdown since it went live and adds the
best bench sleeve (by its locked test or recent year return per drawdown) that passes every check.
"""
from __future__ import annotations

import argparse
import json
from datetime import datetime
from zoneinfo import ZoneInfo

import pandas as pd
import yaml

from . import account as A
from . import bench as BN
from . import kill as K
from . import settings as S
from . import signals

NY = ZoneInfo("America/New_York")
MAX_CORR = 0.6


def check_window(row) -> tuple[str, str]:
    cfg = S.load()
    if row["check_window"] == "training":
        return str(cfg.train_start), str(cfg.train_end)
    w = json.loads(BN.latest_repick().read_text())["windows"]
    return w["recent_start"], w["recent_end"]


def checks(system: dict, retire: str, row, bars=None) -> list[dict]:
    live = [s for s in system["sleeves"] if s.get("enabled", True) and s["name"] != retire]
    new = BN.sleeve_from_row(row)
    out = []
    used = [s["name"] for s in live if s["ticker"] == new["ticker"]]
    out.append({"check": "ticker free", "pass": not used,
                "detail": f"{new['ticker']} " + (f"is used by {', '.join(used)}" if used else "isn't used by a live sleeve")})
    cs = {"core": float(row["corr_core"])}
    for s in live:
        col = f"corr {s['name']}"
        if col in row and pd.notna(row[col]):
            cs[s["name"]] = float(row[col])
        else:                                                   # a live sleeve the bench wasn't built against
            a, b = row["tested_window"].split("..")
            bars = bars or BN.all_bars(system, [new["ticker"]], S.load().test_end)
            cs[s["name"]] = BN.corr(BN.sleeve_returns(new, bars, a, b), BN.sleeve_returns(s, bars, a, b))
    bad = {k: v for k, v in cs.items() if not (v <= MAX_CORR)}
    out.append({"check": "correlation 0.6 or lower", "pass": not bad,
                "detail": ", ".join(f"{k} {v:.2f}" for k, v in cs.items())})
    a, b = check_window(row)
    after = {**system, "sleeves": [({**s, "enabled": False} if s["name"] == retire else s) for s in system["sleeves"]] + [new]}
    bars = BN.all_bars(after, [new["ticker"]], S.load().test_end)
    without = A.rpd(A.run(system, a, b, bars=bars, market_filter=False).report)
    with_ = A.rpd(A.run(after, a, b, bars=bars, market_filter=False).report)
    out.append({"check": f"account return per drawdown on {row['check_window']} ({a} to {b})", "pass": with_ >= without,
                "detail": f"with the swap {with_:.3f} vs now {without:.3f}", "with": with_, "without": without})
    fam_ok = A.family_fn(new["family"]) in signals.RULES
    out.append({"check": "the evening run can trade it", "pass": fam_ok,
                "detail": f"{new['family']} " + ("has live rules in signals.RULES" if fam_ok else
                                                 "has backtest rules only; the evening run has no rules for it yet")})
    return out


def apply(retire: str, row, cks: list[dict], today=None) -> None:
    today = today or datetime.now(NY).date()
    new = BN.sleeve_from_row(row)
    K.set_enabled(retire, False)
    text = K.SYSTEM.read_text()
    if not text.endswith("\n"):
        text += "\n"
    K.SYSTEM.write_text(text + f"  - {row['yaml']}\n")
    chk = A.load_system()
    assert any(BN.same_rules(s, new) for s in chk["sleeves"])
    lines = K.load_lines()
    t = K.tested_numbers(new)
    lines["sleeves"].append({"name": new["name"], **t, "line": round(K.SLEEVE_MULTIPLE * t["worst_tested_dd"], 4),
                             "live_since": str(today), "action": "enabled: false in config/system.yaml, closed at the next open"})
    K.write_lines(lines)
    K.log_change(f"swapped {retire} out, {new['name']} in ({row['source']})", "rotation you said yes to",
                 "; ".join(f"{c['check']}: {c['detail']}" for c in cks), "you (src/rotate.py --yes)", today)


def lowest_live(system: dict) -> tuple[str | None, str]:
    st = K.status_now()
    rows = [r for r in st["sleeves"] if r["enabled"]]
    if not rows:
        return None, "no sleeve is live"
    sc = pd.read_csv(S.ROOT / "results" / "sleeve_candidates.csv")
    def tested_rpd(name):
        s = next(x for x in system["sleeves"] if x["name"] == name)
        for c in BN.candidates():
            if BN.same_rules(c["sleeve"], s):
                return c["result_rpd"]
        return float("inf")
    rows.sort(key=lambda r: (r["return_per_drawdown_since_live"], tested_rpd(r["name"])))
    lo = rows[0]
    tie = [r["name"] for r in rows if r["return_per_drawdown_since_live"] == lo["return_per_drawdown_since_live"]]
    why = f"{lo['name']}: return per drawdown since {lo['live_since']} is {lo['return_per_drawdown_since_live']:.2f}"
    if len(tie) > 1:
        why += (f" (a tie with {', '.join(t for t in tie if t != lo['name'])}: no trades closed or marked yet, so the tie "
                f"goes to the lower locked test return per drawdown, {tested_rpd(lo['name']):.2f})")
    return lo["name"], why


def show(retire, row, cks) -> bool:
    print(f"retire {retire}; add {row['sleeve']} ({row['source']}, {row['yaml']})")
    for c in cks:
        print(f"  [{'pass' if c['pass'] else 'FAIL'}] {c['check']}: {c['detail']}")
    ok = all(c["pass"] for c in cks)
    print("  every check passed" if ok else "  not every check passed")
    return ok


def dry_run(system=None) -> dict:
    system = system or A.load_system()
    bench = BN.load()
    retire, why = lowest_live(system)
    out = {"retire": retire, "retire_why": why, "tried": [], "add": None, "result": ""}
    if bench.empty:
        out["result"] = "nothing to swap: the bench is empty"; return out
    if retire is None:
        out["result"] = "nothing to swap: no sleeve is live"; return out
    for _, row in bench.iterrows():
        cks = checks(system, retire, row)
        out["tried"].append({"sleeve": row["sleeve"], "source": row["source"],
                             "result_rpd": float(row["result_return_per_drawdown"]), "checks": cks})
        if all(c["pass"] for c in cks):
            out["add"] = row["sleeve"]; break
    out["result"] = "ok" if out["add"] else "nothing to swap: no bench sleeve passes every check"
    return out


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m src.rotate")
    ap.add_argument("--retire"); ap.add_argument("--add")
    ap.add_argument("--yes", action="store_true", help="make the swap (only after you said yes)")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args(argv)
    system = A.load_system()
    if a.dry_run and not (a.retire and a.add):
        r = dry_run(system)
        print(f"retire: {r['retire'] or '-'} ({r['retire_why']})")
        for t in r["tried"]:
            print(f"try {t['sleeve']} ({t['source']}, {t['result_rpd']:.2f}):")
            for c in t["checks"]:
                print(f"  [{'pass' if c['pass'] else 'FAIL'}] {c['check']}: {c['detail']}")
        print(f"rotation dry run: {r['result']}" + (f": retire {r['retire']}, add {r['add']}; nothing changed" if r["add"] else ""))
        (S.ROOT / "results" / "rotate_dry_run.json").write_text(json.dumps(r, indent=2, default=str))
        return 0
    if not (a.retire and a.add):
        ap.error("--retire and --add, or --dry-run")
    if not any(s["name"] == a.retire and s.get("enabled", True) for s in system["sleeves"]):
        ap.error(f"{a.retire} isn't a live sleeve")
    b = BN.load()
    hit = b[b.sleeve == a.add]
    if hit.empty:
        ap.error(f"{a.add} isn't on the bench (results/bench.csv)")
    row = hit.iloc[0]
    cks = checks(system, a.retire, row)
    ok = show(a.retire, row, cks)
    if not a.yes or a.dry_run:
        print("nothing changed (add --yes after you say yes)")
        return 0
    if not ok:
        print("not changed: a check failed"); return 1
    apply(a.retire, row, cks)
    print("config/system.yaml, config/kill_rules.yaml and logs/changes.csv updated; takes effect at the next evening run")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
