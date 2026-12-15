"""reports/ai_layer.md and dashboard/sections/07_ai.html from the sealed calls and
results/ai_replay/score.json (written by src.ai_replay; nothing is re-scored here).

    .venv/bin/python -m src.ai_report
"""
from __future__ import annotations

import html
import json

import pandas as pd

from . import account as A
from . import fed_calls as F
from . import settings as S
from .data import load_bars

ROOT = S.ROOT
RES = ROOT / "results" / "ai_replay"
COL = {"hold": "#94a3b8", "QQQ": "#0f766e", "GLD": "#a16207", "cash": "#1e3a5f"}
pct = lambda x, d=2: f"{x*100:.{d}f}%"
WINS = ("whole replay", "training", "locked test")
RUNS = ("core alone", "dated calls", "hidden calls")


def act(c):
    return "hold" if c["action"] == "hold" else f"{c['action']} {c['days']}d"


def main():
    F.verify_seal()
    cfg = S.load()
    o = json.loads((RES / "score.json").read_text())
    d, h = F.load_calls("dated"), F.load_calls("hidden")
    held = {p["date"]: p["held"] for p in F.packets("dated")}
    t = o["table"]
    core = A.load_system()["core"]
    name = o["model"].split(" (")[0]
    fp = (f"FINGERPRINT P7: statements={o['statements']}, model={name}, calls dated={o['calls_dated']}, "
          f"calls hidden={o['calls_hidden']}, agreed={o['agreed_pct']:.1f}%, "
          f"core return/dd={t['core alone']['whole replay']['return_per_drawdown']:.3f}, "
          f"dated return/dd={t['dated calls']['whole replay']['return_per_drawdown']:.3f}, "
          f"hidden return/dd={t['hidden calls']['whole replay']['return_per_drawdown']:.3f}, answer={o['answer']}")
    rp = {k: t[k]["whole replay"]["return_per_drawdown"] for k in RUNS}

    R = [f"# AI layer: Fed statement replay ({name})", "",
         f"Model: **{o['model']}**.", "",
         "This is a replay, not a clean test. The model may remember what happened after these dates, and even with the dates "
         "hidden, a statement's wording can give away when it was written.", "",
         fp, "",
         "## The answer", "",
         f"Rule, set before scoring: turn the layer on only if the core with the hidden calls beats the core alone on return per "
         f"drawdown over the whole replay ({cfg.train_start} to {cfg.test_end}).", "",
         f"- Core alone: **{rp['core alone']:.3f}**. Hidden calls: **{rp['hidden calls']:.3f}**. Dated calls: **{rp['dated calls']:.3f}**.",
         f"- Answer: **{o['answer']}**. The hidden calls beat the core alone by {rp['hidden calls'] - rp['core alone']:+.3f}.",
         f"- Memory check: the dated calls did {rp['dated calls'] - rp['hidden calls']:+.3f} better than the hidden calls, so the dates "
         "did not make them do much better.",
         "- config/system.yaml is unchanged (ai_layer: false) until Brennan says yes.", "",
         "Where the gain came from: "
         f"{sum(c['action'] != 'hold' and c['date'] < '2023' for c in d)} of the dated pass's {sum(c['action'] != 'hold' for c in d)} "
         f"non-hold calls and {sum(c['action'] != 'hold' and c['date'] < '2023' for c in h)} of the hidden pass's "
         f"{sum(c['action'] != 'hold' for c in h)} came in 2022, while the Fed was raising rates and the core was "
         f"already in {core['safe']}. Stepping into cash for 10 days cut the deepest drawdown from "
         f"{pct(t['core alone']['whole replay']['max_drawdown'])} to {pct(t['hidden calls']['whole replay']['max_drawdown'])}, "
         "but the hidden calls' return per year was lower than the core's in every window. On the locked test alone the hidden calls did worse than the core "
         f"({t['hidden calls']['locked test']['return_per_drawdown']:.3f} vs {t['core alone']['locked test']['return_per_drawdown']:.3f}); "
         "the dated calls made no changes there at all.", "",
         "## How the calls were made", "",
         f"- Statements: {o['statements']} FOMC policy statements from {d[0]['date']} to {d[-1]['date']}, plus 2021-12-15 as the first one's "
         "previous statement (data/fed/, sources in data/fed/sources.csv).",
         "- Instructions: src/fed_call_prompt.txt, word for word, filled in from config/system.yaml "
         f"(engine {core['engine']}, safe {core['safe']}, {core['line_days']}-day line).",
         "- Packet: the statement, the one before it, and what the core held at that day's close. Dated packets show the release "
         "dates; hidden packets run both statements through src/fed_redact.py and show no dates.",
         "- Each call came from a fresh sandboxed subagent that got one file (the instructions followed by its packet) and a "
         "one-line note to read it and send back only the JSON. Hidden helpers were separate from the dated ones, and their "
         "files were named call_01..call_38 so the name gave no date.",
         f"- Every reply was checked (one of hold, {core['engine']}, {core['safe']}, cash; 0 days for hold, 5, 10 or 20 otherwise; one "
         f"sentence). Retries needed: 0. Failed calls: dated {o['failed_dated']}, hidden {o['failed_hidden']}.",
         "- Each reply was saved to results/ai_replay/dated/ or hidden/ when it came back (write-once). results/ai_replay/sealed.json "
         f"holds a sha256 of all {o['sealed_files']} files; the scoring code refuses to run unless every hash matches.",
         "- Scoring: a call on release day d starts at the next trading day's open and lasts its days; a newer call replaces an "
         f"older one (none overlapped); cash = {cfg.cash_ticker}. Core only (no sleeves), cost 0.05% per fill, $100,000.", "",
         "## How often the passes agreed", "",
         f"Same action and days on {round(o['agreed_pct'] * o['statements'] / 100)} of {o['statements']} statements "
         f"(**{o['agreed_pct']:.1f}%**). Non-hold calls: dated {sum(c['action'] != 'hold' for c in d)}, "
         f"hidden {sum(c['action'] != 'hold' for c in h)}. Days the core was overridden: dated {o['days_overridden']['dated']}, "
         f"hidden {o['days_overridden']['hidden']}.", "",
         "| Statement | Dated | Hidden |", "|---|---|---|"]
    for x, y in zip(d, h):
        if act(x) != act(y):
            R.append(f"| {x['date']} | {act(x)} | {act(y)} |")
    R += ["", "## Results", "", "| Run | Window | Return/yr | Max drawdown | Return per drawdown | Core switches |", "|---|---|---|---|---|---|"]
    for k in RUNS:
        for w in WINS:
            r = t[k][w]
            R.append(f"| {k} | {w} | {pct(r['return_per_year'])} | {pct(r['max_drawdown'])} | {r['return_per_drawdown']:.3f} | {r['core_switches']} |")
    R += ["", f"Windows: whole replay {cfg.train_start} to {cfg.test_end}; training {cfg.train_start} to {cfg.train_end}; "
          f"locked test {cfg.test_start} to {cfg.test_end}. Each window starts with $100,000 at the close before its first day.", "",
          "## Every call", ""]
    for x, y in zip(d, h):
        R += [f"### {x['date']} (core held {held[x['date']]})", "",
              f"- Dated: **{act(x)}**. {x['reason']}",
              f"- Hidden: **{act(y)}**. {y['reason']}", ""]
    sample = (ROOT / "data" / "fed" / "2022-03-16.txt").read_text()
    from .fed_redact import redact
    R += ["## Redaction example (2022-03-16)", "", "Before:", "", "```", sample.strip(), "```", "", "After:", "", "```",
          redact(sample).strip(), "```", ""]
    (ROOT / "reports" / "ai_layer.md").write_text("\n".join(R), encoding="utf-8")

    # ---------- dashboard 07_ai ----------
    q = load_bars([core["engine"]], cfg.data_start, cfg.test_end)[core["engine"]]["close"]
    q = q.loc[pd.Timestamp(cfg.train_start):pd.Timestamp(cfg.test_end)]
    x = [str(i.date()) for i in q.index]
    pos = {s: i for i, s in enumerate(x)}
    marks = [{"i": pos[c["date"]], "color": COL[c["action"]], "r": 6 if c["action"] != "hold" else 4,
              "tip": html.escape(f"{c['date']} hidden call: {act(c)} (dated: {act(dd)}). {c['reason']}")}
             for c, dd in zip(h, d)]
    test_i = int(q.index.searchsorted(pd.Timestamp(cfg.test_start)))
    d_q = {"x": x, "shadeFrom": test_i, "marks": marks,
           "series": [{"name": f"{core['engine']} close", "values": q.round(2).tolist(), "color": "#1e3a5f"}]}
    e = pd.read_csv(RES / "equity.csv", index_col=0, parse_dates=True)
    cols = {"core alone": "#1e3a5f", "dated calls": "#a16207", "hidden calls": "#0f766e"}
    d_e = {"x": [str(i.date()) for i in e.index], "shadeFrom": int(e.index.searchsorted(pd.Timestamp(cfg.test_start))),
           "series": [{"name": f"{k}: ${e[k].iloc[-1]:,.0f}", "values": e[k].round(0).tolist(), "color": cols[k]} for k in RUNS]}
    leg = " ".join(f"<span style='color:{c};font-weight:700'>&#9679; {a}</span>" for a, c in COL.items())
    th = "".join(f"<th>{w}</th>" for w in WINS)
    rows = ""
    for k in RUNS:
        rows += (f"<tr><th style='text-align:left;color:{cols[k]}'>{k}</th>" + "".join(
            f"<td title='{k}, {w}: {t[k][w]['core_switches']} core switches'>{pct(t[k][w]['return_per_year'],1)}/yr &middot; "
            f"DD {pct(t[k][w]['max_drawdown'],1)} &middot; <b>{t[k][w]['return_per_drawdown']:.2f}</b></td>" for w in WINS) + "</tr>")
    calls = ""
    for xx, yy in zip(d, h):
        same = act(xx) == act(yy)
        calls += (f"<tr><td>{xx['date']}</td><td>{held[xx['date']]}</td>"
                  f"<td style='color:{COL[xx['action']]};font-weight:700'>{act(xx)}</td><td style='text-align:left;font-size:12px;white-space:normal;min-width:260px;line-height:1.35'>{html.escape(xx['reason'])}</td>"
                  f"<td style='color:{COL[yy['action']]};font-weight:700'>{act(yy)}</td><td style='text-align:left;font-size:12px;white-space:normal;min-width:260px;line-height:1.35'>{html.escape(yy['reason'])}</td>"
                  f"<td>{'yes' if same else '<b>no</b>'}</td></tr>")
    sec = f"""<section class="panel" id="ai_marks">
  <h2>AI layer: {core['engine']} with each Fed statement, colored by its hidden call</h2>
  <p class="sub">{leg} &nbsp; Hover a dot for the call and its reason; bronze = locked test. Model: {name}.</p>
  <div class="chart" id="ai_marks_chart"></div>
</section>
<section class="panel" id="ai_eq">
  <h2>AI layer: the core alone, with dated calls and with hidden calls</h2>
  <p class="sub">Whole replay {cfg.train_start} to {cfg.test_end}, $100,000, core only. Answer: <b>{o['answer']}</b> (hidden {rp['hidden calls']:.3f} vs core {rp['core alone']:.3f} return per drawdown), waiting for a yes.</p>
  <div class="chart" id="ai_eq_chart"></div>
</section>
<section class="panel" id="ai_tab">
  <h2>AI layer: return per year, max drawdown and return per drawdown</h2>
  <p class="sub">Bold = return per drawdown. Replay, not a clean test: the model may remember these years. Passes agreed on {o['agreed_pct']:.0f}% of calls.</p>
  <table class='assets'><thead><tr><th style='text-align:left'>Run</th>{th}</tr></thead><tbody>{rows}</tbody></table>
</section>
<section class="panel" id="ai_calls">
  <h2>AI layer: every call with its reason</h2>
  <p class="sub">{o['statements']} statements, one fresh helper per call; 0 retries, 0 failed. "Core held" is at the statement day's close.</p>
  <div style="max-height:560px;overflow:auto"><table class='assets' style='width:100%'><thead><tr><th>Statement</th><th>Core held</th><th>Dated</th><th style='text-align:left'>Dated reason</th><th>Hidden</th><th style='text-align:left'>Hidden reason</th><th>Same</th></tr></thead><tbody>{calls}</tbody></table></div>
</section>
<script>addEventListener('load',()=>{{dash.lineChart('ai_marks_chart',{json.dumps(d_q)});dash.lineChart('ai_eq_chart',{json.dumps(d_e)});}});</script>
"""
    (ROOT / "dashboard" / "sections" / "07_ai.html").write_text(sec, encoding="utf-8")
    print(fp)
    return fp


if __name__ == "__main__":
    main()
