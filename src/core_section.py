"""Dashboard section 03_core, drawn from results/core.json and results/core_daily.csv."""
from __future__ import annotations

import csv
import json

import pandas as pd

from . import settings as S

ROOT = S.ROOT
TEAL, NAVY, BRONZE, GREY = "#0f766e", "#1e3a5f", "#a16207", "#94a3b8"
pct = lambda x, d=1: f"{x*100:.{d}f}%" if isinstance(x, (int, float)) else "n/a"


def main():
    o = json.loads((ROOT / "results" / "core.json").read_text())
    daily = pd.read_csv(ROOT / "results" / "core_daily.csv", index_col=0, parse_dates=True)
    ideas = sum(1 for _ in csv.DictReader(open(ROOT / "results" / "ideas_tested.csv")))
    e1, e2 = o["step1_engine"], o["step2_safe"]
    eng, safe = e1["engine"], e2["safe"]

    g = sorted(e1["trend_gap"].items(), key=lambda kv: -kv[1])
    d_gap = {"labels": [k for k, _ in g], "values": [v * 100 for _, v in g],
             "colors": [BRONZE if k == eng else (NAVY if k == e1.get("rule_pick") else TEAL) for k, _ in g],
             "tips": [f"<b>{k}</b><br>trend gap {v*100:.1f}%" + ("<br>engine used" if k == eng else "")
                      + ("<br>biggest trend gap" if k == e1.get("rule_pick") else "") for k, v in g]}
    sc = sorted(e2["candidates"].items(), key=lambda kv: -kv[1]["down_return"])
    d_safe = {"labels": [k for k, _ in sc], "values": [v["down_return"] * 100 for _, v in sc],
              "colors": [BRONZE if k == safe else (TEAL if v["corr_engine"] < 0.5 else GREY) for k, v in sc],
              "tips": [f"<b>{k}</b><br>{v['down_return']*100:.1f}% a year on {eng}'s downtrend days<br>correlation with {eng} {v['corr_engine']:.2f}"
                       + ("<br>can be picked" if v["corr_engine"] < 0.5 else "<br>correlation too high") + ("<br>picked" if k == safe else "")
                       for k, v in sc]}
    nb = o["step4_neighbors"]["results"]
    d_nb = {"labels": list(nb), "values": [v["total_return"] * 100 for v in nb.values()],
            "colors": [NAVY if "core" in k else (TEAL if v["total_return"] > 0 else BRONZE) for k, v in nb.items()],
            "tips": [f"<b>{k}</b><br>total return {v['total_return']*100:.1f}% after costs<br>{v['return_per_year']*100:.1f}% a year"
                     f"<br>max drawdown {v['max_drawdown']*100:.1f}%<br>{v['switches']} switches" for k, v in nb.items()]}
    eq = daily["equity"]
    dd = eq / eq.cummax() - 1
    d_eq = {"x": [str(d.date()) for d in daily.index], "eq": [round(v, 2) for v in eq], "dd": [round(v, 5) for v in dd],
            "held": daily["held"].tolist(), "win": daily["window"].tolist(),
            "colors": {eng: TEAL, safe: NAVY, "none": "#e2e8f0"}}

    t, lt, cc = o["step3_train"], o.get("step5_locked_test", {}), o.get("step6_cost_check", {})
    verdict = ("saved to config/system.yaml" if o.get("passed") else
               f"failed step {o.get('failed_step')}: nothing saved")
    test_line = (f"Locked test {pct(lt.get('return_per_year'))} a year, max drawdown {pct(lt.get('max_drawdown'))}."
                 if "return_per_year" in lt else "Locked test not run, kept unused.")

    def cost_row(name, w):
        r = cc.get(w)
        if not isinstance(r, dict):
            return f"<tr><td>{name}</td><td colspan='4'>{r or 'not run'}</td></tr>"
        base = t if w == "train" else lt
        return (f"<tr><td>{name}</td><td>{pct(base.get('return_per_year'))}</td><td>{pct(r['return_per_year'])}</td>"
                f"<td>{pct(r['max_drawdown'])}</td><td>${r['costs_paid']:,.0f}</td></tr>")

    sec = f"""<style>.legend span{{display:inline-block;margin-right:14px;font-size:12.5px}}.legend i{{display:inline-block;width:11px;height:11px;margin-right:5px;vertical-align:-1px}}</style>
<section class="panel" id="core_gap">
  <h2>Core: engine candidates by trend gap</h2>
  <p class="sub">Training window. Bronze is the engine used ({eng}, {e1.get('chosen_by','')}); navy is the biggest trend gap.</p>
  <div id="core_gap_chart"></div>
</section>
<section class="panel" id="core_safe">
  <h2>Core: safe candidates on {eng}'s downtrend days</h2>
  <p class="sub">Annualized return on those days; grey has a correlation of 0.5 or more. Picked: {safe}.</p>
  <div id="core_safe_chart"></div>
</section>
<section class="panel" id="core_neighbors">
  <h2>Core: neighbors on the training window</h2>
  <p class="sub">Total return after costs. Every neighbor must make money: <b>{'pass' if o['step4_neighbors']['pass'] else 'fail'}</b>.</p>
  <div id="core_nb_chart"></div>
</section>
<section class="panel" id="core_equity">
  <h2>Core: {eng} / {safe} on the 200-day line</h2>
  <p class="sub">Training {pct(t['return_per_year'])} a year, max drawdown {pct(t['max_drawdown'])}, {t['switches_per_year']:.1f} switches a year. {test_line} Result: {verdict}. Ideas tested so far: {ideas}.</p>
  <div id="core_eq_chart"></div>
  <div class="legend"><span><i style="background:{TEAL}"></i>holding {eng}</span><span><i style="background:{NAVY}"></i>holding {safe}</span></div>
</section>
<section class="panel" id="core_cost">
  <h2>Core: cost check at double cost</h2>
  <p class="sub">The same rule at {pct(cc.get('cost_rate', 0), 2)} on every buy and sell instead of {pct(o['settings']['cost_rate'], 2)}.</p>
  <table class="kv"><tr><th>Window</th><th>Return/yr at normal cost</th><th>Return/yr at double cost</th><th>Max drawdown</th><th>Costs paid</th></tr>
  {cost_row('Training', 'train')}{cost_row('Locked test', 'test')}</table>
</section>
<script>addEventListener('load',()=>{{
 dash.barChart('core_gap_chart',{json.dumps(d_gap)},{{fmt:v=>v.toFixed(1)+'%'}});
 dash.barChart('core_safe_chart',{json.dumps(d_safe)},{{fmt:v=>v.toFixed(1)+'%'}});
 dash.barChart('core_nb_chart',{json.dumps(d_nb)},{{fmt:v=>v.toFixed(1)+'%'}});
 (function(){{const d={json.dumps(d_eq)},el=document.getElementById('core_eq_chart'),W=el.clientWidth||1000,
  L=70,R=14,T1=10,H1=250,G=14,H2=90,S=18,H=T1+H1+G+H2+8+S+22,n=d.x.length,tip=document.getElementById('tip');
  const X=i=>L+(W-L-R)*i/(n-1);const lo=Math.min(...d.eq),hi=Math.max(...d.eq),Y=v=>T1+H1*(1-(v-lo)/(hi-lo||1));
  const dmin=Math.min(...d.dd)||-0.01,Y2=v=>T1+H1+G+H2*(v/dmin);
  let s=`<svg width="${{W}}" height="${{H}}" style="display:block">`;
  const t0=d.win.indexOf('test');
  if(t0>=0){{s+=`<rect x="${{X(t0)}}" y="${{T1}}" width="${{X(n-1)-X(t0)}}" height="${{H1+G+H2}}" fill="rgba(161,98,7,.08)"/>`;
   s+=`<text x="${{X(t0)+6}}" y="${{T1+14}}" font-size="12" fill="#a16207" font-weight="600">locked test</text>`;}}
  for(let k=0;k<=4;k++){{const v=lo+(hi-lo)*k/4;s+=`<line x1="${{L}}" x2="${{W-R}}" y1="${{Y(v)}}" y2="${{Y(v)}}" stroke="rgba(30,58,95,.12)"/><text x="${{L-6}}" y="${{Y(v)+4}}" text-anchor="end" font-size="11">$${{Math.round(v/1000)}}k</text>`;}}
  [0,.5,1].forEach(f=>{{const v=dmin*f;s+=`<text x="${{L-6}}" y="${{Y2(v)+4}}" text-anchor="end" font-size="11">${{(v*100).toFixed(0)}}%</text>`;}});
  let p='',q=`M${{X(0)}},${{Y2(0)}}`;d.eq.forEach((v,i)=>{{p+=(i?'L':'M')+X(i)+','+Y(v);q+='L'+X(i)+','+Y2(d.dd[i]);}});
  q+=`L${{X(n-1)}},${{Y2(0)}}Z`;
  s+=`<path d="${{p}}" fill="none" stroke="#0f766e" stroke-width="2"/><path d="${{q}}" fill="rgba(161,98,7,.35)" stroke="#a16207" stroke-width="1"/>`;
  s+=`<text x="${{L}}" y="${{T1+H1+G-3}}" font-size="11" fill="#334155">drawdown</text>`;
  const ys=T1+H1+G+H2+8;let a=0;
  for(let i=1;i<=n;i++){{if(i===n||d.held[i]!==d.held[a]){{s+=`<rect x="${{X(a)}}" y="${{ys}}" width="${{Math.max(X(Math.min(i,n-1))-X(a),1)}}" height="${{S}}" fill="${{d.colors[d.held[a]]||'#cbd5e1'}}"/>`;a=i;}}}}
  [0,Math.floor(n/2),n-1].forEach((i,k)=>{{s+=`<text x="${{X(i)}}" y="${{H-4}}" font-size="11" text-anchor="${{['start','middle','end'][k]}}">${{d.x[i]}}</text>`;}});
  s+=`<line id="core_g" y1="${{T1}}" y2="${{ys+S}}" stroke="#a16207" stroke-dasharray="3 3" visibility="hidden"/></svg>`;
  el.innerHTML=s;const g=document.getElementById('core_g');
  el.onmousemove=e=>{{const r=el.getBoundingClientRect(),sx=r.width/W,i=Math.max(0,Math.min(n-1,Math.round(((e.clientX-r.left)/sx-L)/((W-L-R)/(n-1)))));
   g.setAttribute('x1',X(i));g.setAttribute('x2',X(i));g.setAttribute('visibility','visible');
   tip.innerHTML=`<b>${{d.x[i]}}</b> (${{d.win[i]==='test'?'locked test':'training'}})<br>equity $${{d.eq[i].toLocaleString(undefined,{{maximumFractionDigits:0}})}}<br>drawdown ${{(d.dd[i]*100).toFixed(1)}}%<br>holding ${{d.held[i]}}`;
   tip.style.display='block';tip.style.left=(e.clientX+14)+'px';tip.style.top=(e.clientY+14)+'px';}};
  el.onmouseleave=()=>{{tip.style.display='none';g.setAttribute('visibility','hidden');}};}})();
}});</script>
"""
    (ROOT / "dashboard" / "sections" / "03_core.html").write_text(sec, encoding="utf-8")


if __name__ == "__main__":
    main()
