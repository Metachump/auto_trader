"""Build dashboard/index.html by joining dashboard/sections/* in name order.

Run:  python dashboard/build.py
The result opens by double-clicking. No server, no internet, standard library only.

Section files are HTML fragments, normally one <section class="panel"> each.
Placeholders filled in at build time:
  {{PROJECT}}         project name
  {{TODAY}}           today's date
  {{SETTINGS_TABLE}}  the settings from CLAUDE.md as a table
Charts: call dash.lineChart(elementId, {x:[...], series:[{name, values, color}]})
inside a <script> in a section; hovering shows the values.
"""
from __future__ import annotations

import datetime as dt
import html
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SECTIONS = HERE / "sections"
OUT = HERE / "index.html"
PROJECT = "auto_trader"


def settings_table() -> str:
    path = ROOT / "CLAUDE.md"
    if not path.exists():
        return "<p>CLAUDE.md not found.</p>"
    paras = [p.strip() for p in path.read_text(encoding="utf-8").split("\n\n") if p.strip()]
    rows = []
    for p in paras[1:]:  # first paragraph is the intro line
        m = re.match(r"^([A-Z][A-Za-z ]{1,40}):\s+(.*)$", p, re.S)
        label, value = (m.group(1), m.group(2)) if m else ("Rule", p)
        rows.append(f"<tr><th>{html.escape(label)}</th><td>{html.escape(value)}</td></tr>")
    return '<table class="kv">' + "".join(rows) + "</table>"


TEMPLATE = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>__PROJECT__ dashboard</title>
<style>
:root{--teal:#0f766e;--navy:#1e3a5f;--bronze:#a16207;--amber:#f59e0b;--bg:#f3f8fc;--ink:#000}
*{box-sizing:border-box}
html,body{margin:0}
body{background-color:var(--bg);
 background-image:linear-gradient(rgba(30,58,95,.06) 1px,transparent 1px),
  linear-gradient(90deg,rgba(30,58,95,.06) 1px,transparent 1px);
 background-size:24px 24px;color:var(--ink);
 font-family:"Inter","Segoe UI","Helvetica Neue",Arial,sans-serif;line-height:1.45}
header.top{padding:22px 32px 6px;color:var(--navy)}
header.top h1{margin:0;font-size:22px;font-weight:650;letter-spacing:.01em}
header.top .hint{font-size:12.5px;color:#334155;margin-top:2px}
main{padding:12px 32px 48px;display:flex;flex-direction:column;gap:22px;max-width:1200px}
.panel{background:rgba(255,255,255,.92);border:1px solid var(--teal);border-radius:6px;padding:18px 22px}
.panel h2{margin:0;font-size:19px;font-weight:650;color:var(--ink)}
.panel .sub{margin:3px 0 14px;font-size:13.5px;color:#1f2937}
table.kv{border-collapse:collapse;width:100%;font-size:14px}
table.kv th{text-align:left;vertical-align:top;white-space:nowrap;padding:7px 18px 7px 0;color:var(--navy);font-weight:600;width:1%}
table.kv td{padding:7px 0}
table.kv tr{border-top:1px solid rgba(15,118,110,.18)}
table.kv tr:hover{background:rgba(15,118,110,.05)}
.chart{position:relative;width:100%;height:360px}
.tip{position:fixed;pointer-events:none;background:#fff;border:1px solid var(--teal);border-radius:4px;
 padding:6px 9px;font-size:12.5px;display:none;z-index:50;box-shadow:0 2px 8px rgba(0,0,0,.08)}
#ring{position:fixed;width:38px;height:38px;margin:-19px 0 0 -19px;border:3px solid var(--amber);
 border-radius:50%;pointer-events:none;z-index:9998;left:-100px;top:-100px}
#ink{position:fixed;inset:0;pointer-events:none;z-index:9997}
body.drawing{user-select:none;cursor:crosshair}
body.present header.top{display:none}
body.present main{padding:0;max-width:none}
body.present .panel{display:none}
body.present .panel.current{display:block;position:fixed;left:0;top:0;width:1100px;transform-origin:0 0;margin:0}
</style></head><body>
<header class="top"><h1>__PROJECT__</h1>
<div class="hint">P presents one panel at a time, arrow keys step, Escape returns. Shift-drag highlights.</div></header>
<main>
__SECTIONS__
</main>
<div id="ring"></div><canvas id="ink"></canvas><div class="tip" id="tip"></div>
<script>
(function(){
const ring=document.getElementById('ring'),cv=document.getElementById('ink'),cx=cv.getContext('2d');
const tip=document.getElementById('tip');
function size(){cv.width=innerWidth*devicePixelRatio;cv.height=innerHeight*devicePixelRatio;cx.setTransform(devicePixelRatio,0,0,devicePixelRatio,0,0);}
size();addEventListener('resize',()=>{size();if(presenting)place();});
// amber ring follows the mouse
addEventListener('mousemove',e=>{ring.style.left=e.clientX+'px';ring.style.top=e.clientY+'px';});
// shift-drag highlighter, fades ~2s after release
let strokes=[],cur=null;
addEventListener('mousedown',e=>{if(!e.shiftKey)return;e.preventDefault();document.body.classList.add('drawing');
 cur={pts:[[e.clientX,e.clientY]],end:null};strokes.push(cur);});
addEventListener('mousemove',e=>{if(cur)cur.pts.push([e.clientX,e.clientY]);});
addEventListener('mouseup',()=>{if(cur){cur.end=performance.now();cur=null;document.body.classList.remove('drawing');}});
(function loop(t){cx.clearRect(0,0,innerWidth,innerHeight);
 strokes=strokes.filter(s=>!s.end||t-s.end<2000);
 for(const s of strokes){const a=s.end?1-(t-s.end)/2000:1;if(s.pts.length<2)continue;
  cx.globalAlpha=0.45*a;cx.strokeStyle='#f59e0b';cx.lineWidth=14;cx.lineCap='round';cx.lineJoin='round';
  cx.beginPath();cx.moveTo(...s.pts[0]);for(const p of s.pts.slice(1))cx.lineTo(...p);cx.stroke();}
 cx.globalAlpha=1;requestAnimationFrame(loop);})(0);
// presenter mode
const panels=[...document.querySelectorAll('.panel')];let idx=0,presenting=false;
function place(){const p=panels[idx];if(!p)return;p.style.transform='none';
 const w=p.offsetWidth,h=p.offsetHeight,W=innerWidth,H=innerHeight,m=16;
 // keep bottom-right 25% width x 30% height empty: fit in left 75% (full height) or top 70% (full width)
 const a={w:W*0.75-2*m,h:H-2*m},b={w:W-2*m,h:H*0.70-2*m};
 const sa=Math.min(a.w/w,a.h/h),sb=Math.min(b.w/w,b.h/h);
 const box=sa>=sb?a:b,s=Math.max(sa,sb);
 const x=m+(box.w-w*s)/2,y=m+(box.h-h*s)/2;
 p.style.transform=`translate(${x}px,${y}px) scale(${s})`;}
function show(i){panels.forEach(p=>{p.classList.remove('current');p.style.transform='';});
 idx=(i+panels.length)%panels.length;
 if(presenting){panels[idx].classList.add('current');place();}
 else panels[idx].scrollIntoView({behavior:'smooth',block:'start'});}
addEventListener('keydown',e=>{tip.style.display='none';if(e.target.closest&&e.target.closest('input,textarea'))return;
 if(e.key==='p'||e.key==='P'){presenting=true;document.body.classList.add('present');show(idx);}
 else if(e.key==='Escape'){presenting=false;document.body.classList.remove('present');panels.forEach(p=>{p.classList.remove('current');p.style.transform='';});}
 else if(['ArrowRight','ArrowDown','PageDown'].includes(e.key)){e.preventDefault();show(idx+1);}
 else if(['ArrowLeft','ArrowUp','PageUp'].includes(e.key)){e.preventDefault();show(idx-1);}});
// any element with data-tip shows it on hover
document.addEventListener('mousemove',e=>{const el=e.target.closest&&e.target.closest('[data-tip]');
 if(!el){if(tip.dataset.own==='1'){tip.style.display='none';tip.dataset.own='';}return;}
 tip.dataset.own='1';tip.innerHTML=el.getAttribute('data-tip');tip.style.display='block';
 tip.style.left=(e.clientX+14)+'px';tip.style.top=(e.clientY+14)+'px';});
// horizontal bar chart with hover values: dash.barChart(id,{labels,values,tips},{fmt,color,log})
window.dash=window.dash||{};
const barChart=(id,d,o={})=>{const el=document.getElementById(id),n=d.labels.length,row=30,L=Math.max(80,12+7.5*Math.max(...d.labels.map(x=>String(x).length))),R=70,W=el.clientWidth||900,H=n*row+10;
 const fmt=o.fmt||(v=>v.toFixed(2)),vals=d.values,pos=vals.filter(v=>v>0);
 const lo=o.log?Math.min(...pos)/2:Math.min(0,...vals),hi=Math.max(o.log?0:0,...vals)||1;
 const X=v=>o.log?L+(W-L-R)*(Math.log10(Math.max(v,lo))-Math.log10(lo))/(Math.log10(hi)-Math.log10(lo)):L+(W-L-R)*(v-lo)/(hi-lo);
 const x0=o.log?L:X(0);
 let s=`<svg width="${W}" height="${H}" style="display:block">`;
 vals.forEach((v,i)=>{const y=5+i*row,c=(d.colors&&d.colors[i])||(o.colors&&o.colors[i])||o.color||'#0f766e';
  s+=`<text x="${L-8}" y="${y+row/2+4}" text-anchor="end" font-size="12" font-weight="600">${d.labels[i]}</text>`;
  const a=o.log?L:Math.min(X(v),x0),bw=o.log?X(v)-L:Math.abs(X(v)-x0);
  s+=`<rect x="${a}" y="${y+5}" width="${Math.max(bw,1)}" height="${row-10}" fill="${c}" data-tip="${(d.tips&&d.tips[i]||d.labels[i]+': '+fmt(v)).replace(/"/g,'&quot;')}"/>`;
  s+=`<text x="${Math.max(X(v),x0)+6}" y="${y+row/2+4}" font-size="12">${fmt(v)}</text>`;});
 if(!o.log&&lo<0)s+=`<line x1="${x0}" x2="${x0}" y1="0" y2="${H}" stroke="#1e3a5f" stroke-width="1"/>`;
 el.innerHTML=s+'</svg>';};
// simple SVG line chart with hover values, for later sections
window.dash={barChart,lineChart(id,d){const el=document.getElementById(id);const W=el.clientWidth||900,H=el.clientHeight||360,
 L=60,R=16,T=12,B=28,n=d.x.length;let lo=Infinity,hi=-Infinity;
 d.series.forEach(s=>s.values.forEach(v=>{if(v!=null){lo=Math.min(lo,v);hi=Math.max(hi,v);}}));
 if(lo===hi){lo-=1;hi+=1;}const X=i=>L+(W-L-R)*i/Math.max(1,n-1),Y=v=>T+(H-T-B)*(1-(v-lo)/(hi-lo));
 const cols=['#0f766e','#1e3a5f','#a16207'];let svg=`<svg width="${W}" height="${H}" style="display:block">`;
 for(let k=0;k<=4;k++){const v=lo+(hi-lo)*k/4,y=Y(v);svg+=`<line x1="${L}" x2="${W-R}" y1="${y}" y2="${y}" stroke="rgba(30,58,95,.12)"/><text x="${L-6}" y="${y+4}" text-anchor="end" font-size="11">${v.toLocaleString(undefined,{maximumFractionDigits:Math.abs(hi)>=1000?0:2})}</text>`;}
 if(d.shadeFrom!=null)svg+=`<rect x="${X(d.shadeFrom)}" y="${T}" width="${W-R-X(d.shadeFrom)}" height="${H-T-B}" fill="#a16207" opacity="0.08"/><text x="${X(d.shadeFrom)+6}" y="${T+14}" font-size="11" fill="#a16207">${d.shadeLabel||'locked test'}</text>`;
 if(d.bands){const hw=(W-L-R)/Math.max(1,n-1)/2;d.bands.forEach(([a,b])=>{const x0=Math.max(L,X(a)-hw),x1=Math.min(W-R,X(b)+hw);svg+=`<rect x="${x0}" y="${T}" width="${Math.max(1,x1-x0)}" height="${H-T-B}" fill="${d.bandColor||'#0f766e'}" opacity="0.28"/>`;});}
 [[0,'start'],[Math.floor(n/2),'middle'],[n-1,'end']].forEach(([i,an])=>{svg+=`<text x="${X(i)}" y="${H-8}" text-anchor="${an}" font-size="11">${d.x[i]}</text>`;});
 d.series.forEach((s,j)=>{let p='';s.values.forEach((v,i)=>{if(v!=null)p+=(p?'L':'M')+X(i)+','+Y(v);});
  svg+=`<path d="${p}" fill="none" stroke="${s.color||cols[j%3]}" stroke-width="2"/>`;});
 if(d.marks)d.marks.forEach(m=>{const v=d.series[0].values[m.i];if(v==null)return;svg+=`<circle cx="${X(m.i)}" cy="${Y(v)}" r="${m.r||5}" fill="${m.color}" stroke="#fff" stroke-width="1.5" data-tip="${String(m.tip||'').replace(/"/g,'&quot;')}"/>`;});
 svg+=`<line id="${id}_g" y1="${T}" y2="${H-B}" stroke="#a16207" stroke-dasharray="3 3" visibility="hidden"/></svg>`;
 el.innerHTML=svg;const g=document.getElementById(id+'_g');
 el.onmousemove=e=>{const r=el.getBoundingClientRect(),sx=r.width/W,i=((e.clientX-r.left)/sx-L)/((W-L-R)/Math.max(1,n-1));
  const k=Math.max(0,Math.min(n-1,Math.round(i)));g.setAttribute('x1',X(k));g.setAttribute('x2',X(k));g.setAttribute('visibility','visible');
  tip.innerHTML=`<b>${d.x[k]}</b><br>`+d.series.map((s,j)=>`<span style="color:${s.color||cols[j%3]}">${s.name}</span>: ${s.values[k]==null?'n/a':s.values[k].toLocaleString(undefined,{maximumFractionDigits:4})}`).join('<br>')+(d.tips?'<br>'+d.tips[k]:'');
  tip.style.display='block';tip.style.left=(e.clientX+14)+'px';tip.style.top=(e.clientY+14)+'px';};
 el.onmouseleave=()=>{tip.style.display='none';g.setAttribute('visibility','hidden');};}};
// lineChart extras: shadeFrom (index, bronze to the end), bands [[i0,i1],...] (shaded spans), tips,
// marks [{i,color,tip,r}] (dots on the first series, hover shows tip)
// stacked area chart (values as fractions, shown as %): dash.areaChart(id,{x,series:[{name,values,color}],shadeFrom,ref})
window.dash.areaChart=(id,d)=>{const el=document.getElementById(id);const W=el.clientWidth||900,H=el.clientHeight||360,L=60,R=16,T=12,B=28,n=d.x.length;
 const cum=[];let acc=new Array(n).fill(0);d.series.forEach(s=>{const lo=acc.slice();acc=acc.map((a,i)=>a+(s.values[i]||0));cum.push([lo,acc.slice()]);});
 const hi=Math.max(...acc)*1.05||1,X=i=>L+(W-L-R)*i/Math.max(1,n-1),Y=v=>T+(H-T-B)*(1-v/hi);
 let svg=`<svg width="${W}" height="${H}" style="display:block">`;
 for(let k=0;k<=4;k++){const v=hi*k/4,y=Y(v);svg+=`<line x1="${L}" x2="${W-R}" y1="${y}" y2="${y}" stroke="rgba(30,58,95,.12)"/><text x="${L-6}" y="${y+4}" text-anchor="end" font-size="11">${Math.round(v*100)}%</text>`;}
 if(d.shadeFrom!=null)svg+=`<rect x="${X(d.shadeFrom)}" y="${T}" width="${W-R-X(d.shadeFrom)}" height="${H-T-B}" fill="#a16207" opacity="0.08"/><text x="${X(d.shadeFrom)+6}" y="${T+14}" font-size="11" fill="#a16207">locked test</text>`;
 d.series.forEach((s,j)=>{const [lo,up]=cum[j];let p='M'+X(0)+','+Y(up[0]);for(let i=1;i<n;i++)p+='L'+X(i)+','+Y(up[i]);for(let i=n-1;i>=0;i--)p+='L'+X(i)+','+Y(lo[i]);
  svg+=`<path d="${p}Z" fill="${s.color}" opacity="0.85"/>`;});
 if(d.ref!=null)svg+=`<line x1="${L}" x2="${W-R}" y1="${Y(d.ref)}" y2="${Y(d.ref)}" stroke="#000" stroke-dasharray="4 3"/><text x="${W-R-4}" y="${Y(d.ref)-4}" text-anchor="end" font-size="11">100% of equity</text>`;
 [[0,'start'],[Math.floor(n/2),'middle'],[n-1,'end']].forEach(([i,an])=>{svg+=`<text x="${X(i)}" y="${H-8}" text-anchor="${an}" font-size="11">${d.x[i]}</text>`;});
 svg+=`<line id="${id}_g" y1="${T}" y2="${H-B}" stroke="#a16207" stroke-dasharray="3 3" visibility="hidden"/></svg>`;el.innerHTML=svg;const g=document.getElementById(id+'_g');
 el.onmousemove=e=>{const r=el.getBoundingClientRect(),sx=r.width/W,i=((e.clientX-r.left)/sx-L)/((W-L-R)/Math.max(1,n-1));const k=Math.max(0,Math.min(n-1,Math.round(i)));
  g.setAttribute('x1',X(k));g.setAttribute('x2',X(k));g.setAttribute('visibility','visible');
  tip.innerHTML=`<b>${d.x[k]}</b><br>`+d.series.filter(s=>s.values[k]>0.0005).map(s=>`<span style="color:${s.color}">${s.name}</span>: ${(s.values[k]*100).toFixed(1)}%`).join('<br>')+`<br><b>total ${(acc[k]*100).toFixed(1)}%</b>`;
  tip.style.display='block';tip.style.left=(e.clientX+14)+'px';tip.style.top=(e.clientY+14)+'px';};
 el.onmouseleave=()=>{tip.style.display='none';g.setAttribute('visibility','hidden');};};
})();
</script></body></html>
"""


def build() -> Path:
    files = sorted(p for p in SECTIONS.iterdir() if p.is_file() and not p.name.startswith("."))
    fills = {
        "{{PROJECT}}": PROJECT,
        "{{TODAY}}": dt.date.today().strftime("%A, %B %d, %Y").replace(" 0", " "),
        "{{SETTINGS_TABLE}}": settings_table(),
    }
    parts = []
    for f in files:
        text = f.read_text(encoding="utf-8")
        for k, v in fills.items():
            text = text.replace(k, v)
        parts.append(f"<!-- {f.name} -->\n{text}")
    page = TEMPLATE.replace("__PROJECT__", PROJECT).replace("__SECTIONS__", "\n".join(parts))
    OUT.write_text(page, encoding="utf-8")
    return OUT


if __name__ == "__main__":
    print(f"wrote {build()}")
