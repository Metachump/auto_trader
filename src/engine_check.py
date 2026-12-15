"""Check the backtester on fake data before any real result goes through it.

Run:  .venv/bin/python -m src.engine_check
Writes results/engine_check.json and dashboard/sections/02_engine.html
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import backtest as B
from . import settings as S
from . import signals
from .data import load_bars

ROOT = S.ROOT
N = 1500
# Pass ranges, fixed before any run.
PLANTED_RANGE = (0.006, 0.012)
NOISE_RANGE = (-0.004, 0.002)
CHEAT_EXPECT = "signal uses future data"


def fake_bars(seed: int, plant: float = 0.0) -> dict[str, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    open_moves = rng.normal(0, 0.005, N)
    close_moves = rng.normal(0, 0.008, N)
    flags = rng.random(N) < 0.10
    o, c = np.empty(N), np.empty(N)
    prev = 100.0
    for d in range(N):
        o[d] = prev * (1 + open_moves[d])
        c[d] = o[d] * (1 + close_moves[d])
        prev = c[d]
    if plant:
        # after every flagged close on day t, every price from the open of day t+2 onward x 1.01
        add = np.zeros(N)
        for t in np.flatnonzero(flags):
            if t + 2 < N:
                add[t + 2] += 1
        factor = (1 + plant) ** np.cumsum(add)
        o, c = o * factor, c * factor
    hi, lo = np.maximum(o, c) * 1.002, np.minimum(o, c) * 0.998
    idx = pd.bdate_range("2000-01-03", periods=N)
    return {"FAKE": pd.DataFrame({"open": o, "high": hi, "low": lo, "close": c, "flag": flags}, index=idx)}


def flag_signal(bars):
    """Test strategy: buy at the next open after every flagged close (held one bar)."""
    return bars["FAKE"]["flag"].astype(bool)


def cheating_signal(bars):
    """Buy when the next day's close is higher than today's. Uses the future on purpose."""
    c = bars["FAKE"]["close"]
    return c.shift(-1) > c


def main():
    cfg = S.load()
    checks = []

    # 1. planted edge
    planted = fake_bars(7, plant=0.01)
    r1 = B.run(planted, flag_signal, kind="events", ticker="FAKE", name="flag_signal", cash_ticker="")
    a1 = r1.report["avg_trade"]
    checks.append({"check": "planted edge", "seed": 7, "pass_range": list(PLANTED_RANGE), "result": a1,
                   "trades": r1.report["trades"], "pass": PLANTED_RANGE[0] <= a1 <= PLANTED_RANGE[1]})

    # 2. pure noise
    noise = fake_bars(8)
    r2 = B.run(noise, flag_signal, kind="events", ticker="FAKE", name="flag_signal", cash_ticker="")
    a2 = r2.report["avg_trade"]
    checks.append({"check": "pure noise", "seed": 8, "pass_range": list(NOISE_RANGE), "result": a2,
                   "trades": r2.report["trades"], "pass": NOISE_RANGE[0] <= a2 <= NOISE_RANGE[1]})

    # 3. cheating signal on the planted-edge bars
    try:
        B.run(planted, cheating_signal, kind="events", ticker="FAKE", name="cheating_signal", cash_ticker="")
        cheat = "not stopped"
    except B.LookAheadError as e:
        cheat = str(e)
    cheat_ok = cheat == CHEAT_EXPECT
    checks.append({"check": "cheating signal", "pass_range": f"stopped with '{CHEAT_EXPECT}'",
                   "result": "stopped" if cheat_ok else cheat, "message": cheat, "pass": cheat_ok})

    # 3b. the real trend switch through the same guard (training window only)
    bars = load_bars([cfg.market_ticker, cfg.cash_ticker], cfg.data_start, cfg.train_end)
    bars = {t: df.loc[:str(cfg.train_end)] for t, df in bars.items()}
    params = {"engine": cfg.market_ticker, "safe": cfg.cash_ticker, "line_bars": 200}
    try:
        g = B.guard(signals.trend_switch, B._align(bars), params, name="trend_switch", force=True)
        real = {"status": "got through", "days_checked": g["days_checked"], "days_differ": 0}
        real_ok = True
    except B.LookAheadError as e:
        real, real_ok = {"status": str(e)}, False
    checks.append({"check": "real trend switch", "signal": f"trend_switch({cfg.market_ticker} / {cfg.cash_ticker}, 200-day line)",
                   "pass_range": "gets through the guard", "result": real["status"],
                   "days_checked": real.get("days_checked"), "pass": real_ok})

    # 3c. the same guard on every engine candidate (cash ticker as the safe asset)
    per = {}
    for eng in cfg.engine_candidates:
        b = load_bars([eng, cfg.cash_ticker], cfg.data_start, cfg.train_end)
        b = B._align({t: df.loc[:str(cfg.train_end)] for t, df in b.items()})
        try:
            B.guard(signals.trend_switch, b, {"engine": eng, "safe": cfg.cash_ticker, "line_bars": 200},
                    name="trend_switch", force=True)
            per[eng] = "got through"
        except B.LookAheadError as e:
            per[eng] = str(e)
    checks.append({"check": "trend switch on every engine candidate", "pass_range": "all get through the guard",
                   "result": per, "pass": all(v == "got through" for v in per.values())})

    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "results" / "engine_check.json").write_text(json.dumps(checks, indent=2, default=str))
    write_section(checks, (planted, r1), (noise, r2))
    fp = (f"FINGERPRINT P2: planted edge={a1*100:.2f}% {'pass' if checks[0]['pass'] else 'fail'}, "
          f"noise={a2*100:.2f}% {'pass' if checks[1]['pass'] else 'fail'}, "
          f"cheating signal={'stopped' if cheat_ok else 'not stopped'}, real signal={'pass' if real_ok else 'fail'}")
    return checks, fp


def _gauge(value, lo, hi, vmin, vmax):
    W, H = 260, 22
    x = lambda v: 6 + (W - 12) * (min(max(v, vmin), vmax) - vmin) / (vmax - vmin)
    return (f'<svg width="{W}" height="{H}" style="vertical-align:middle">'
            f'<line x1="6" x2="{W-6}" y1="11" y2="11" stroke="rgba(30,58,95,.25)" stroke-width="2"/>'
            f'<rect x="{x(lo)}" y="4" width="{x(hi)-x(lo)}" height="14" fill="rgba(15,118,110,.22)" stroke="#0f766e"'
            f' data-tip="pass range {lo*100:.1f}% to {hi*100:.1f}%"/>'
            f'<circle cx="{x(value)}" cy="11" r="5" fill="#a16207" data-tip="average trade {value*100:.2f}%"/></svg>')


def _chart_panel(pid, title, check, bars, res, vmin, vmax):
    eq = res.equity
    px = bars["FAKE"]["close"]
    step = 3
    data = {"x": [str(d.date()) for d in eq.index[::step]],
            "series": [{"name": "Strategy equity", "values": [round(v, 2) for v in eq.iloc[::step]], "color": "#0f766e"},
                       {"name": "Fake price, scaled to $100k", "values": [round(v, 2) for v in (px / px.iloc[0] * eq.iloc[0]).iloc[::step]], "color": "#1e3a5f"}]}
    lo, hi = check["pass_range"]
    verdict = "pass" if check["pass"] else "fail"
    return f"""<section class="panel" id="{pid}">
  <h2>{title}</h2>
  <p class="sub">Average trade {check['result']*100:.2f}% over {check['trades']} trades, pass range {lo*100:.1f}% to {hi*100:.1f}%: <b>{verdict}</b> {_gauge(check['result'], lo, hi, vmin, vmax)}</p>
  <div class="chart" id="{pid}_chart"></div>
  <script>addEventListener('load',()=>dash.lineChart('{pid}_chart',{json.dumps(data)}));</script>
</section>"""


def write_section(checks, planted, noise):
    p, n, ch, rl, allc = checks
    cheat_row = ("stopped: \u201csignal uses future data\u201d" if ch["pass"] else f"NOT stopped ({ch['message']})")
    real_row = (f"got through ({rl['days_checked']} random days matched)" if rl["pass"] else f"stopped ({rl['result']})")
    sec = "\n".join([
        _chart_panel("eng_planted", "Planted edge: 1% added to every trade", p, *planted, -0.006, 0.016),
        _chart_panel("eng_noise", "Pure noise: nothing added", n, *noise, -0.008, 0.006),
        f"""<section class="panel" id="eng_guard">
  <h2>Look-ahead guard</h2>
  <p class="sub">30 random days (seed 7): the signal from data up to that day must match the signal from all the data.</p>
  <table class="kv">
    <tr><th>Signal</th><th>Guard result</th><th>Check</th></tr>
    <tr><td>Cheating: buy when tomorrow's close is higher</td><td>{cheat_row}</td><td>{'pass' if ch['pass'] else 'fail'}</td></tr>
    <tr><td>Trend switch: {rl['signal']}</td><td>{real_row}</td><td>{'pass' if rl['pass'] else 'fail'}</td></tr>
    <tr><td>Trend switch on each engine candidate ({', '.join(allc['result'])})</td><td>{sum(v == 'got through' for v in allc['result'].values())} of {len(allc['result'])} got through</td><td>{'pass' if allc['pass'] else 'fail'}</td></tr>
  </table>
</section>"""])
    (ROOT / "dashboard" / "sections" / "02_engine.html").write_text(sec, encoding="utf-8")


if __name__ == "__main__":
    checks, fp = main()
    for c in checks:
        print(c)
    print(fp)
