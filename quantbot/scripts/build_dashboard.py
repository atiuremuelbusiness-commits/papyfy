"""Tableau de bord HTML autonome (results/dashboard.html) : résultats de recherche +
suivi du paper trading (journal SQLite). Aucun service externe requis."""
from __future__ import annotations

import json
import sqlite3
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from quantbot.backtest.runner import load_market  # noqa: E402
from quantbot.config import load_config  # noqa: E402

R = ROOT / "results"


def eq(path, col=None):
    df = pd.read_csv(path, index_col=0, parse_dates=True)
    s = df[col] if col else df.iloc[:, 0]
    s.index = pd.to_datetime(s.index, utc=True)
    return s.dropna()


def pts(s: pd.Series, base=100.0):
    s = s / s.iloc[0] * base
    return [[d.strftime("%Y-%m-%d"), round(float(v), 2)] for d, v in s.items()]


def pct(x, d=1):
    return "—" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x * 100:.{d}f} %"


def num(x, d=2):
    return "—" if x is None or (isinstance(x, float) and not np.isfinite(x)) else f"{x:.{d}f}"


def table(df: pd.DataFrame) -> str:
    h = "".join(f"<th>{c}</th>" for c in df.columns)
    rows = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in r) + "</tr>" for r in df.astype(str).values)
    return f"<div class='tw'><table><thead><tr>{h}</tr></thead><tbody>{rows}</tbody></table></div>"


def main():
    cfg = load_config()
    rob = json.load(open(R / "robustness.json"))
    hold = pd.read_csv(R / "holdout_summary.csv")
    p1 = pd.read_csv(R / "phase1_comparison.csv")
    wfc = pd.read_csv(R / "wf_continued_summary.csv")
    it2 = pd.read_csv(R / "iter2_summary.csv")

    heq = eq(R / "holdout_equity.csv.gz")
    data, _ = load_market(tuple(cfg["universe"]))
    btc = data["BTCUSDT"]["close"].resample("D").last().reindex(heq.index).ffill()
    dd = (heq / heq.cummax() - 1) * 100
    wce = pd.read_csv(R / "wf_continued_equity.csv.gz", index_col=0, parse_dates=True)
    charts = {
        "holdout": {"log": True, "unit": "", "series": [
            {"name": "Robot V1 (figé)", "slot": 1, "points": pts(heq)},
            {"name": "BTC buy & hold", "slot": 2, "points": pts(btc)}]},
        "dd": {"log": False, "unit": " %", "area": True, "series": [
            {"name": "Drawdown V1", "slot": 1, "points": [[d.strftime("%Y-%m-%d"), round(float(v), 2)] for d, v in dd.items()]}]},
        "wfc": {"log": False, "unit": "", "series": [
            {"name": "V1 ens3 + macro", "slot": 1, "points": pts(wce["ens3|macro"].dropna())},
            {"name": "V2 ens2 (candidat)", "slot": 2, "points": pts(wce["ens2|macro"].dropna())},
            {"name": "Donchian seul", "slot": 3, "points": pts(wce["donchian_trend|macro"].dropna())}]},
    }

    hb = hold.set_index("scenario").loc["base"]
    d = rob["dsr"]
    mc = rob["mc_holdout_trades"]
    bs = rob["mc_holdout_sharpe"]
    ens3c = wfc[(wfc.variant == "ens3") & (wfc.macro == "macro")].iloc[0]
    checks = [
        ("WF Sharpe agrégé ≥ 0,5 (2023-26)", num(ens3c.sharpe), ens3c.sharpe >= 0.5),
        ("WF PF ≥ 1,1 (2023-26)", num(ens3c.pf), ens3c.pf >= 1.1),
        ("Holdout rendement > 0", pct(hb.total_return), hb.total_return > 0),
        ("Holdout PF ≥ 1,1", num(hb.profit_factor), hb.profit_factor >= 1.1),
        ("Holdout Max DD ≤ 30 %", pct(hb.max_dd), hb.max_dd <= 0.30),
        ("Monte-Carlo DD p95 ≤ 35 %", pct(mc["mdd_p95"]), mc["mdd_p95"] <= 0.35),
        ("P(perte) holdout < 20 %", pct(mc["p_loss"]), mc["p_loss"] < 0.20),
        (f"Deflated Sharpe ≥ 0,90 ({d['n_trials']} essais)", num(d["DSR_holdout"], 4), d["DSR_holdout"] >= 0.9),
        ("Plateau ±25 % (holdout)", "effondrements", False),
    ]
    chk = "".join(f"<tr><td>{a}</td><td class='num'>{b}</td><td><span class='st {'ok' if c else 'ko'}'>"
                  f"{'✔ réussi' if c else '✖ échoué'}</span></td></tr>" for a, b, c in checks)

    t1 = p1[["strategy", "tf", "sharpe_x2", "ret_x2", "maxdd_x2", "pf_x2", "trades", "years_pos",
             "assets_pos", "PASS"]].copy()
    t1["sharpe_x2"] = t1.sharpe_x2.map(num)
    t1["pf_x2"] = t1.pf_x2.map(num)
    t1["ret_x2"] = t1.ret_x2.map(pct)
    t1["maxdd_x2"] = t1.maxdd_x2.map(pct)
    t1["PASS"] = t1.PASS.map({True: "✔", False: "✖"})
    t1.columns = ["Stratégie", "TF", "Sharpe", "Rendement", "Max DD", "PF", "Trades", "Années +", "Actifs +", "Critères"]
    th = hold[["scenario", "total_return", "cagr", "sharpe", "max_dd", "profit_factor", "n_trades"]].copy()
    for c in ("total_return", "cagr", "max_dd"):
        th[c] = th[c].map(pct)
    for c in ("sharpe", "profit_factor"):
        th[c] = th[c].map(num)
    th.columns = ["Scénario", "Rendement", "CAGR", "Sharpe", "Max DD", "PF", "Trades"]
    ti = it2.copy()
    ti["sharpe"] = ti.sharpe.map(num)
    ti["pf"] = ti.pf.map(num)
    ti["total_return"] = ti.total_return.map(pct)
    ti["max_dd"] = ti.max_dd.map(pct)
    ti.columns = ["Période", "Variante", "Coûts", "Sharpe", "Rendement", "Max DD", "PF", "Trades", "Segments +"]
    reg = pd.DataFrame(rob["regimes"])
    reg["rendement_annualisé"] = reg["rendement_annualisé"].map(pct)
    reg["sharpe"] = reg.sharpe.map(num)
    ddt = pd.DataFrame(rob["drawdowns_holdout"])[["start", "trough", "recovery", "depth", "days", "worst_strategy", "worst_symbol"]]
    ddt["depth"] = ddt.depth.map(pct)

    # ---- paper trading ------------------------------------------------------
    paper = "<p class='muted'>Aucune exécution enregistrée. Lancer <code>python -m quantbot.live.runner</code>.</p>"
    db = R / "journal.sqlite"
    if db.exists():
        con = sqlite3.connect(db)
        e = pd.read_sql("select ts, broker_equity, model_equity, n_positions from equity", con).tail(20)
        a = pd.read_sql("select ts, level, message from alerts order by ts desc limit 15", con)
        o = pd.read_sql("select ts, sleeve, side, qty, price, sl, status from orders order by ts desc limit 20", con)
        paper = ("<h3>Capital</h3>" + table(e) + "<h3>Ordres récents</h3>" + table(o) +
                 "<h3>Alertes</h3>" + table(a))

    html = TEMPLATE.replace("/*DATA*/", json.dumps(charts)).replace("{{checks}}", chk) \
        .replace("{{k_ret}}", pct(hb.total_return)).replace("{{k_sh}}", num(hb.sharpe)) \
        .replace("{{k_dd}}", pct(hb.max_dd)).replace("{{k_pf}}", num(hb.profit_factor)) \
        .replace("{{k_dsr}}", num(d["DSR_holdout"], 4)).replace("{{k_ps}}", pct(bs["p_sharpe_le_0"])) \
        .replace("{{t1}}", table(t1)).replace("{{th}}", table(th)).replace("{{ti}}", table(ti)) \
        .replace("{{reg}}", table(reg)).replace("{{ddt}}", table(ddt)).replace("{{paper}}", paper) \
        .replace("{{gen}}", pd.Timestamp.now(tz="UTC").strftime("%Y-%m-%d %H:%M UTC"))
    (R / "dashboard.html").write_text(html)
    print("écrit :", R / "dashboard.html")


TEMPLATE = r"""<!DOCTYPE html><html lang="fr"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>QuantBot — tableau de bord</title>
<meta name="claude:search" content="Tableau de bord de recherche d'un robot de trading crypto simulé : courbes de capital hors échantillon comparées à la détention de BTC, drawdown, critères de validation statistique, scénarios de coûts, walk-forward et étude comparative des stratégies. Rapport de backtest quantitatif en français, avec tableaux et graphiques interactifs.">
<style>
:root{--s1:#257de0;--s2:#f47230;--s3:#00b894;--surface:#fff;--plane:#f9f9f9;--ink:#191919;--ink2:#666;--grid:#e6e6e6;--ok:#0aac23;--ko:#dc3c3d}
@media (prefers-color-scheme:dark){:root:not([data-theme=light]){--s1:#338ced;--s2:#e76624;--s3:#00a888;--surface:#191919;--plane:#0b0b0b;--ink:#efefef;--ink2:#9c9c9c;--grid:#2e2e2e}}
:root[data-theme=dark]{--s1:#338ced;--s2:#e76624;--s3:#00a888;--surface:#191919;--plane:#0b0b0b;--ink:#efefef;--ink2:#9c9c9c;--grid:#2e2e2e}
*{box-sizing:border-box}body{margin:0;background:var(--plane);color:var(--ink);font:14px/1.5 system-ui,-apple-system,Segoe UI,sans-serif}
main{max-width:1120px;margin:0 auto;padding:24px 16px 64px}h1{font-size:24px;margin:0 0 4px}h2{font-size:18px;margin:36px 0 8px}h3{font-size:15px;margin:18px 0 6px}
.muted{color:var(--ink2)}.banner{border-left:4px solid var(--ko);background:var(--surface);padding:12px 16px;border-radius:8px;margin:16px 0}
.card{background:var(--surface);border-radius:12px;padding:16px;margin:12px 0;box-shadow:0 1px 2px rgba(0,0,0,.06)}
.kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:12px}.kpi{background:var(--surface);border-radius:12px;padding:14px}
.kpi b{display:block;font-size:24px;font-variant-numeric:tabular-nums}.kpi span{color:var(--ink2);font-size:12px}
.tw{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}th,td{text-align:left;padding:6px 10px;border-bottom:1px solid var(--grid);white-space:nowrap}
th{color:var(--ink2);font-weight:600;font-size:12px}.st{font-weight:600}.st.ok{color:var(--ok)}.st.ko{color:var(--ko)}
.legend{display:flex;gap:16px;flex-wrap:wrap;color:var(--ink2);font-size:12px;margin:4px 0 8px}.legend i{display:inline-block;width:12px;height:3px;border-radius:2px;margin-right:6px;vertical-align:middle}
svg text{fill:var(--ink2);font-size:11px}.tip{position:fixed;pointer-events:none;background:var(--surface);color:var(--ink);border:1px solid var(--grid);border-radius:8px;padding:8px 10px;font-size:12px;box-shadow:0 4px 12px rgba(0,0,0,.15);display:none;z-index:9}
details summary{cursor:pointer;color:var(--ink2);font-size:12px;margin-top:6px}code{font-size:12px}
</style></head><body><main>
<h1>QuantBot — tableau de bord de recherche et de suivi</h1>
<p class="muted">Généré le {{gen}} · Simulation uniquement · Crypto USDT (6 actifs), bougies 1h Binance, coûts et funding réels</p>
<div class="banner"><b>Verdict : système V1 NON VALIDÉ.</b> Positif hors échantillon mais avantage mince, sensible aux coûts,
non significatif après correction du nombre d'essais (Deflated Sharpe). Aucun passage en réel. Le candidat V2 (Donchian + TSMOM)
doit être évalué en paper trading prospectif.</div>

<h2>Holdout 2023-01 → 2026-11 (système figé, exécuté une fois)</h2>
<div class="kpis">
<div class="kpi"><span>Rendement net</span><b>{{k_ret}}</b></div><div class="kpi"><span>Sharpe</span><b>{{k_sh}}</b></div>
<div class="kpi"><span>Max drawdown</span><b>{{k_dd}}</b></div><div class="kpi"><span>Profit factor</span><b>{{k_pf}}</b></div>
<div class="kpi"><span>Deflated Sharpe</span><b>{{k_dsr}}</b></div><div class="kpi"><span>P(Sharpe réel ≤ 0)</span><b>{{k_ps}}</b></div></div>

<div class="card"><h3>Capital indexé (base 100, échelle log) — robot vs détention de BTC</h3>
<div class="legend" id="lg-holdout"></div><div id="c-holdout"></div>
<details><summary>Voir les données</summary><div id="t-holdout"></div></details></div>
<div class="card"><h3>Drawdown du robot (holdout)</h3><div id="c-dd"></div>
<details><summary>Voir les données</summary><div id="t-dd"></div></details></div>

<h2>Critères de validation (protocole pré-enregistré)</h2>
<div class="card tw"><table><thead><tr><th>Critère</th><th>Valeur</th><th>Statut</th></tr></thead><tbody>{{checks}}</tbody></table></div>
<div class="card"><h3>Scénarios de coûts (holdout)</h3>{{th}}</div>

<h2>Walk-forward 2023-2026 (ré-optimisation semestrielle)</h2>
<div class="card"><h3>Capital indexé (base 100)</h3><div class="legend" id="lg-wfc"></div><div id="c-wfc"></div>
<details><summary>Voir les données</summary><div id="t-wfc"></div></details></div>
<div class="card"><h3>Itération 2 (2023-2026 : données déjà vues → indicatif)</h3>{{ti}}</div>

<h2>Étude comparative (in-sample 2018-2022, coûts ×2)</h2><div class="card">{{t1}}</div>
<h2>Régimes de marché (WF 2020-22 + holdout)</h2><div class="card">{{reg}}</div>
<h2>Périodes de pertes (holdout)</h2><div class="card">{{ddt}}</div>
<h2>Paper trading</h2><div class="card">{{paper}}</div>
</main><div class="tip" id="tip"></div>
<script>
const D=/*DATA*/;const css=v=>getComputedStyle(document.documentElement).getPropertyValue(v).trim();
const tip=document.getElementById('tip');
function chart(id,c){const el=document.getElementById('c-'+id),W=el.clientWidth||900,H=300,m={l:52,r:170,t:10,b:28};
 const all=c.series.flatMap(s=>s.points.map(p=>p[1])),f=c.log?Math.log10:(x=>x);
 let lo=Math.min(...all),hi=Math.max(...all);if(c.area)hi=Math.max(hi,0);
 const y0=f(c.log?lo*0.95:lo-(hi-lo)*0.05),y1=f(c.log?hi*1.05:hi+(hi-lo)*0.05);
 const dates=c.series[0].points.map(p=>new Date(p[0])),t0=+dates[0],t1=+dates[dates.length-1];
 const X=t=>m.l+(t-t0)/(t1-t0)*(W-m.l-m.r),Y=v=>m.t+(1-(f(v)-y0)/(y1-y0))*(H-m.t-m.b);
 let s=`<svg width="${W}" height="${H}" role="img">`;
 const ticks=[];for(let k=0;k<=4;k++){const v=c.log?Math.pow(10,y0+(y1-y0)*k/4):y0+(y1-y0)*k/4;ticks.push(v)}
 ticks.forEach(v=>{s+=`<line x1="${m.l}" x2="${W-m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="${css('--grid')}"/><text x="${m.l-6}" y="${Y(v)+4}" text-anchor="end">${v.toFixed(0)}${c.unit}</text>`});
 for(let y=new Date(t0).getUTCFullYear()+1;y<=new Date(t1).getUTCFullYear();y++){const x=X(Date.UTC(y,0,1));s+=`<text x="${x}" y="${H-8}" text-anchor="middle">${y}</text>`}
 c.series.forEach(se=>{const col=css('--s'+se.slot);const d=se.points.map((p,i)=>(i?'L':'M')+X(+new Date(p[0])).toFixed(1)+','+Y(p[1]).toFixed(1)).join('');
  if(c.area)s+=`<path d="${d}L${X(t1)},${Y(0)}L${X(t0)},${Y(0)}Z" fill="${col}" opacity=".18"/>`;
  s+=`<path d="${d}" fill="none" stroke="${col}" stroke-width="2"/>`;const lp=se.points[se.points.length-1];
  if(c.series.length>1)s+=`<text x="${W-m.r+6}" y="${Y(lp[1])+4}" style="fill:${css('--ink')}">${se.name} ${lp[1].toFixed(0)}</text>`});
 s+=`<line id="x-${id}" y1="${m.t}" y2="${H-m.b}" stroke="${css('--ink2')}" stroke-dasharray="3 3" visibility="hidden"/>`;
 c.series.forEach((se,i)=>s+=`<circle id="d-${id}-${i}" r="4" fill="${css('--s'+se.slot)}" stroke="${css('--surface')}" stroke-width="2" visibility="hidden"/>`);
 s+=`<rect x="${m.l}" y="0" width="${W-m.l-m.r}" height="${H}" fill="transparent" id="h-${id}"/></svg>`;el.innerHTML=s;
 const lg=document.getElementById('lg-'+id);if(lg)lg.innerHTML=c.series.map(se=>`<span><i style="background:${css('--s'+se.slot)}"></i>${se.name}</span>`).join('');
 const hit=document.getElementById('h-'+id),xl=document.getElementById('x-'+id);
 hit.addEventListener('mousemove',ev=>{const r=hit.getBoundingClientRect(),tt=t0+(ev.clientX-r.left)/r.width*(t1-t0);
  let i=dates.findIndex(d=>+d>=tt);if(i<0)i=dates.length-1;const x=X(+dates[i]);xl.setAttribute('x1',x);xl.setAttribute('x2',x);xl.setAttribute('visibility','visible');
  let h=`<b>${c.series[0].points[i][0]}</b>`;c.series.forEach((se,k)=>{const p=se.points[Math.min(i,se.points.length-1)];const dot=document.getElementById(`d-${id}-${k}`);
   dot.setAttribute('cx',X(+new Date(p[0])));dot.setAttribute('cy',Y(p[1]));dot.setAttribute('visibility','visible');
   h+=`<br><span style="color:${css('--s'+se.slot)}">●</span> ${se.name} : ${p[1].toFixed(1)}${c.unit}`});
  tip.innerHTML=h;tip.style.display='block';tip.style.left=(ev.clientX+14)+'px';tip.style.top=(ev.clientY+14)+'px'});
 hit.addEventListener('mouseleave',()=>{tip.style.display='none';xl.setAttribute('visibility','hidden');c.series.forEach((_,k)=>document.getElementById(`d-${id}-${k}`).setAttribute('visibility','hidden'))});
 const tb=document.getElementById('t-'+id);if(tb){const step=Math.max(1,Math.floor(dates.length/40));let r='<div class="tw"><table><thead><tr><th>Date</th>'+c.series.map(s=>`<th>${s.name}</th>`).join('')+'</tr></thead><tbody>';
  for(let i=0;i<dates.length;i+=step)r+='<tr><td>'+c.series[0].points[i][0]+'</td>'+c.series.map(s=>`<td>${(s.points[i]||['',''])[1]}</td>`).join('')+'</tr>';tb.innerHTML=r+'</tbody></table></div>'}}
function draw(){for(const k in D)chart(k,D[k])}draw();addEventListener('resize',draw);
</script></body></html>"""

if __name__ == "__main__":
    main()
