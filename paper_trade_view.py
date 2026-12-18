"""Paper Trade tab renderer (display only, no real orders).

Renders the simulated EUR 100,000 cross-tab confluence paper-trading dashboard for the
owner page. Includes a client-side "Refresh / Re-run Strategy" button that re-evaluates
the embedded candidate pool on the static Cloudflare Pages site with zero backend changes.
"""
from __future__ import annotations

import html
import json
from typing import Any

import paper_trade as PT

e = html.escape

CSS = (
    "<style>"
    ".pt-wrap{margin:6px 0}"
    ".pt-banner{background:#eef5ff;border:1px solid #9cc0ef;border-radius:10px;padding:10px 12px;margin:8px 0;font-size:13px}"
    ".pt-ctl{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:10px 0;padding:8px 10px;background:#fff;border:1px solid #ddd;border-radius:10px}"
    ".pt-ctl button{font:13px system-ui,sans-serif;font-weight:600;padding:6px 12px;border:1px solid #1a73e8;background:#1a73e8;color:#fff;border-radius:6px;cursor:pointer}"
    ".pt-ctl button:hover{background:#1558b0}"
    ".pt-ctl button.sec{background:#fff;color:#333;border-color:#ccc}"
    ".pt-ctl button.sec:hover{background:#f3f3f3}"
    ".pt-ctl label{font-size:13px;color:#444;display:inline-flex;align-items:center;gap:4px}"
    ".pt-ctl select{font:13px system-ui,sans-serif;padding:4px 6px;border:1px solid #ccc;border-radius:6px;background:#fff}"
    ".pt-cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(145px,1fr));gap:8px;margin:10px 0}"
    ".pt-card{background:#fff;border:1px solid #e0e0e0;border-radius:10px;padding:10px 12px}"
    ".pt-card .k{font-size:11px;text-transform:uppercase;letter-spacing:.03em;color:#666}"
    ".pt-card .v{font-size:19px;font-weight:700;margin-top:2px;font-variant-numeric:tabular-nums}"
    ".pt-card .s{font-size:12px;color:#666;margin-top:2px}"
    ".pt-up{color:#137333}.pt-dn{color:#b3261e}.pt-nt{color:#444}"
    ".pt-macro{background:#fff;border:1px solid #e3e3e3;border-radius:10px;padding:10px 12px;margin:10px 0;font-size:13px;line-height:1.55}"
    ".pt-pills{display:flex;flex-wrap:wrap;gap:4px;margin:4px 0}"
    ".pt-pill{display:inline-block;font-size:11px;padding:1px 6px;border-radius:6px;background:#eef5ff;color:#0b57d0;border:1px solid #cfe0fc}"
    ".pt-pill.warn{background:#fff4ce;color:#7a4f01;border-color:#e0c060}"
    ".pt-pill.regime-red{background:#fde2e1;color:#9b1c1c;border-color:#f5b7b1}"
    ".pt-pill.regime-green{background:#d7f5dd;color:#137333;border-color:#a8e6b4}"
    ".pt-pill.regime-yellow{background:#fff4ce;color:#7a4f01;border-color:#e0c060}"
    ".pt-num{font-variant-numeric:tabular-nums;text-align:right}"
    ".pt-rat{white-space:normal;min-width:220px;max-width:340px;font-size:12px}"
    ".pt-rat details{margin-top:3px}.pt-rat summary{cursor:pointer;color:#0b57d0;font-weight:600}"
    ".pt-rat ul{margin:4px 0 2px 16px;padding:0}.pt-rat li{margin:1px 0}"
    ".pt-ts{font-size:12px;color:#555;margin-left:auto}"
    "</style>"
)


def _fmt_eur(v: float, signed: bool = False) -> str:
    if signed:
        return f"€{v:+,.2f}"
    return f"€{v:,.2f}"


def _fmt_usd(v: float | None) -> str:
    if v is None:
        return "–"
    return "$" + f"{v:,.2f}"


def _pnl_cls(v: float) -> str:
    if v > 0.005:
        return "pt-up"
    if v < -0.005:
        return "pt-dn"
    return "pt-nt"


def _render_cards(summary: dict[str, Any]) -> str:
    pnl_c = _pnl_cls(summary["open_pnl_eur"])
    fx_val = "$" + f"{summary['eur_usd']:.4f}"
    return (
        "<div class=pt-cards id=pt-cards>"
        f"<div class=pt-card><div class=k>Starting Budget</div><div class=v>{_fmt_eur(summary['starting_budget_eur'])}</div>"
        f"<div class=s>Max {summary['max_position_pct']:g}% ({_fmt_eur(summary['max_position_eur'])}) / pos</div></div>"
        f"<div class=pt-card><div class=k>Cash Balance</div><div class=v>{_fmt_eur(summary['cash_eur'])}</div>"
        f"<div class=s>{100.0 - summary['invested_pct']:.1f}% cash buffer</div></div>"
        f"<div class=pt-card><div class=k>Invested</div><div class=v>{_fmt_eur(summary['invested_eur'])}</div>"
        f"<div class=s>{summary['invested_pct']:.1f}% of budget</div></div>"
        f"<div class=pt-card><div class=k>Total Equity</div><div class=v>{_fmt_eur(summary['total_equity_eur'])}</div>"
        f"<div class=s>Return {summary['total_return_pct']:+.2f}%</div></div>"
        f"<div class=pt-card><div class=k>Open P&amp;L</div><div class='v {pnl_c}'>{_fmt_eur(summary['open_pnl_eur'], True)}</div>"
        f"<div class='s {pnl_c}'>{summary['open_pnl_pct']:+.2f}% on invested</div></div>"
        f"<div class=pt-card><div class=k>Open Positions</div><div class=v>{summary['open_positions']} / {summary['max_positions']}</div>"
        f"<div class=s>FX €1 = {fx_val} ({e(summary['fx_source'])})</div></div>"
        "</div>"
    )


def _render_macro(macro: dict[str, Any]) -> str:
    light = macro.get("market_light") or "UNKNOWN"
    rc = "regime-green" if light == "GREEN" else ("regime-red" if light == "RED" else "regime-yellow")
    parts = [
        f"<span class='pt-pill {rc}'>Market: {e(light)} ({e(macro.get('regime', ''))})</span>",
    ]
    if macro.get("vix") is not None:
        parts.append(f"<span class=pt-pill>VIX {macro['vix']:.2f}</span>")
    if macro.get("spy") is not None and macro.get("spy_sma50") is not None:
        rel = "above" if macro["spy"] >= macro["spy_sma50"] else "below"
        parts.append(f"<span class=pt-pill>SPY {rel} 50d ({_fmt_usd(macro['spy'])} vs {_fmt_usd(macro['spy_sma50'])})</span>")
    if macro.get("qqq") is not None and macro.get("qqq_sma50") is not None:
        rel = "above" if macro["qqq"] >= macro["qqq_sma50"] else "below"
        parts.append(f"<span class=pt-pill>QQQ {rel} 50d</span>")
    if macro.get("gold_price") is not None:
        g1m = f" ({macro['gold_1m_pct']:+.1f}% 1m)" if macro.get("gold_1m_pct") is not None else ""
        gpx = "$" + f"{macro['gold_price']:,.0f}"
        parts.append(f"<span class=pt-pill>Metals &amp; FX: Gold {gpx}{g1m}</span>")
    if macro.get("world_total"):
        parts.append(
            f"<span class=pt-pill>World markets: {macro['world_positive_1m']}/{macro['world_total']} positive 1m</span>"
        )
    parts.append(
        f"<span class=pt-pill>Global trending: {macro.get('global_trending_total', 0)} tracked ({macro.get('global_trending_us', 0)} US)</span>"
    )
    parts.append(
        f"<span class=pt-pill>IPO 2027: {macro.get('ipo_listed_count', 0)} listed / {macro.get('ipo_pipeline_count', 0)} pre-IPO (unlisted never traded)</span>"
    )
    parts.append(
        f"<span class=pt-pill>Catalyst radar: {macro.get('catalyst_us_count', 0)} US events</span>"
    )
    if macro.get("backtest_cagr") is not None:
        parts.append(
            f"<span class=pt-pill>Backtest (live rules): CAGR {macro['backtest_cagr']:.1f}%, Max DD {macro.get('backtest_max_dd', 0):.1f}%, Win {macro.get('backtest_win_rate', 0):.1f}%</span>"
        )
    tabs_str = " · ".join(macro.get("tabs_loaded") or PT.ALL_13_TABS)
    return (
        "<div class=pt-macro>"
        "<b>Cross-Tab Regime &amp; Signal Coverage (All 13 Tabs):</b>"
        f"<div class=pt-pills>{''.join(parts)}</div>"
        f"<div class=note>Sources read: {e(tabs_str)} · Data snapshot: {e(macro.get('data_date') or 'latest')}</div>"
        "</div>"
    )


def _render_positions_table(positions: list[dict[str, Any]]) -> str:
    if not positions:
        return "<p class=note>No candidates met all confluence and risk filters.</p>"
    rows_html = []
    for p in positions:
        pnl_c = _pnl_cls(p["pnl_eur"])
        pills = "".join(f"<span class=pt-pill>{e(t)}</span>" for t in p["tabs"])
        sig_items = "".join(f"<li>{e(s)}</li>" for s in p.get("signals") or [])
        warn_items = "".join(f"<li class=pt-dn>{e(w)}</li>" for w in p.get("warnings") or [])
        details = (
            f"<details><summary>Signal breakdown ({len(p.get('signals') or [])})</summary>"
            f"<ul>{sig_items}{warn_items}</ul></details>"
        )
        rows_html.append(
            "<tr>"
            f"<td class=pt-num>{p['rank']}</td>"
            f"<td class=stk><a class=tk href=\"{e(p['tv_url'])}\" target=_blank rel=noopener>{e(p['ticker'])}</a>"
            f"<br><span class=note>{e(p['name'])}</span></td>"
            f"<td class=pt-num><b>{p['score']:.1f}</b><br><span class=note>{p['confluence_count']} tabs</span></td>"
            f"<td class=pt-num>{_fmt_usd(p['entry'])}</td>"
            f"<td class=pt-num>{_fmt_usd(p['current_price'])}</td>"
            f"<td class=pt-num>{p['qty']:.3f}</td>"
            f"<td class=pt-num>{_fmt_eur(p['invested_eur'])}</td>"
            f"<td class='pt-num {pnl_c}'><b>{_fmt_eur(p['pnl_eur'], True)}</b><br>{p['pnl_pct']:+.2f}%</td>"
            f"<td class=pt-num>{_fmt_usd(p['stop'])}<br><span class=note>{p['to_stop_pct']:+.1f}% · {e(p.get('stop_source') or '')}</span></td>"
            f"<td class=pt-num>{_fmt_usd(p['target'])}<br><span class=note>{p['to_target_pct']:+.1f}% · {e(p.get('target_source') or '')}</span></td>"
            f"<td class=pt-num>{_fmt_usd(p['dont_chase_above'])}</td>"
            f"<td class=pt-rat><div class=pt-pills>{pills}</div>{details}</td>"
            "</tr>"
        )
    return (
        "<div class=tw><table class=dt id=pt-pos-table>"
        "<tr><th>#</th><th class=stk>Ticker</th><th>Score</th><th>Entry $</th><th>Current $</th>"
        "<th>Qty</th><th>Invested €</th><th>Open P&amp;L</th><th>Stop $</th><th>Target $</th>"
        "<th>Don't chase $</th><th>Rationale (Triggering Tabs)</th></tr>"
        + "".join(rows_html)
        + "</table></div>"
    )


def _render_skipped_table(skipped: list[dict[str, Any]]) -> str:
    if not skipped:
        return "<p class=note>None.</p>"
    rows_html = []
    for s in skipped:
        pills = "".join(f"<span class=pt-pill>{e(t)}</span>" for t in s.get("tabs") or [])
        rows_html.append(
            "<tr>"
            f"<td class=stk><a class=tk href=\"{e(s['tv_url'])}\" target=_blank rel=noopener>{e(s['ticker'])}</a>"
            f" <span class=note>{e(s['name'])}</span></td>"
            f"<td class=pt-num>{s['score']:.1f}</td>"
            f"<td class=pt-num>{s['confluence_count']}</td>"
            f"<td class=pt-num>{_fmt_usd(s['current_price'])}</td>"
            f"<td class=pt-num>{_fmt_usd(s['dont_chase_above'])}</td>"
            f"<td class=pt-rat><div class=pt-pills>{pills}</div></td>"
            f"<td class=pt-rat>{e(s['reason'])}</td>"
            "</tr>"
        )
    return (
        "<div class=tw><table class=dt id=pt-skip-table>"
        "<tr><th class=stk>Ticker</th><th>Score</th><th>Tabs</th><th>Current $</th>"
        "<th>Don't chase $</th><th>Triggering Tabs</th><th>Why Skipped / Watchlist</th></tr>"
        + "".join(rows_html)
        + "</table></div>"
    )


JS = (
    "<script>(function(){"
    "if(window.__ptInit)return;window.__ptInit=1;"
    "var el=document.getElementById('pt-data');if(!el)return;"
    "var DATA;try{DATA=JSON.parse(el.textContent)}catch(x){return;}"
    "var DUAL={'GOOG':'ALPHABET','GOOGL':'ALPHABET','BRK-A':'BERKSHIRE','BRK-B':'BERKSHIRE','BRK.A':'BERKSHIRE','BRK.B':'BERKSHIRE','FOX':'FOXCORP','FOXA':'FOXCORP','NWS':'NEWSCORP','NWSA':'NEWSCORP','BF-A':'BROWNFORMAN','BF-B':'BROWNFORMAN','HEI':'HEICO','HEI-A':'HEICO'};"
    "var SK='stockdesk-pt-cfg';"
    "function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\"/g,'&quot;');}"
    "function eur(v,sgn){var n=Number(v||0);return '€'+(sgn&&n>=0?'+':'')+n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});}"
    "function usd(v){return v==null?'–':'$'+Number(v).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});}"
    "function pcls(v){return v>0.005?'pt-up':(v<-0.005?'pt-dn':'pt-nt');}"
    "function nowHel(){try{return new Date().toLocaleString('en-GB',{timeZone:'Europe/Helsinki',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'})+' Helsinki';}catch(x){return new Date().toISOString();}}"
    "function run(minConf,maxPos){"
    "var cfg=DATA.config,eurUsd=cfg.eur_usd,budget=cfg.starting_budget_eur,maxPosEur=Math.round(budget*(cfg.max_position_pct/100)*100)/100;"
    "var pos=[],skip=[],seen={},invTot=0,valTot=0;"
    "for(var i=0;i<DATA.candidates.length;i++){"
    "var c=DATA.candidates[i],rs=(c.reject_reasons||[]).slice();"
    "if(c.confluence_count<minConf&&!rs.length)rs.push('Below min confluence ('+c.confluence_count+' < '+minConf+' tabs)');"
    "var grp=DUAL[c.ticker]||c.ticker;"
    "if(seen[grp]&&!rs.length)rs.push('Duplicate share class already held ('+grp+')');"
    "if(pos.length>=maxPos&&!rs.length)rs.push('Max open positions cap ('+maxPos+') reached');"
    "if(rs.length){skip.push({ticker:c.ticker,name:c.name,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:rs.join('; ')});continue;}"
    "var qty=Math.floor(((maxPosEur*eurUsd)/c.entry)*1000)/1000;"
    "if(qty<=0){skip.push({ticker:c.ticker,name:c.name,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:'Share quantity rounds to 0'});continue;}"
    "var inv=Math.round(((qty*c.entry)/eurUsd)*100)/100,val=Math.round(((qty*c.current_price)/eurUsd)*100)/100;"
    "var pnl=Math.round((val-inv)*100)/100,pnlPct=c.entry?Math.round(((c.current_price-c.entry)/c.entry)*10000)/100:0;"
    "var toStop=Math.round(((c.stop-c.current_price)/c.current_price)*1000)/10,toTgt=Math.round(((c.target-c.current_price)/c.current_price)*1000)/10;"
    "seen[grp]=1;invTot=Math.round((invTot+inv)*100)/100;valTot=Math.round((valTot+val)*100)/100;"
    "pos.push({rank:pos.length+1,ticker:c.ticker,name:c.name,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,signals:c.signals||[],warnings:c.warnings||[],entry:c.entry,current_price:c.current_price,qty:qty,invested_eur:inv,value_eur:val,pnl_eur:pnl,pnl_pct:pnlPct,stop:c.stop,stop_source:c.stop_source||'',to_stop_pct:toStop,target:c.target,target_source:c.target_source||'',to_target_pct:toTgt,dont_chase_above:c.dont_chase_above});"
    "}"
    "var cash=Math.round((budget-invTot)*100)/100,openPnl=Math.round((valTot-invTot)*100)/100,eq=Math.round((cash+valTot)*100)/100;"
    "var openPnlPct=invTot>0?Math.round((openPnl/invTot)*10000)/100:0,totRetPct=budget>0?Math.round(((eq-budget)/budget)*10000)/100:0,invPct=budget>0?Math.round((invTot/budget)*1000)/10:0;"
    "var cards=document.getElementById('pt-cards');"
    "if(cards){var pc=pcls(openPnl);cards.innerHTML="
    "'<div class=pt-card><div class=k>Starting Budget</div><div class=v>'+eur(budget)+'</div><div class=s>Max '+cfg.max_position_pct+'% ('+eur(maxPosEur)+') / pos</div></div>'+"
    "'<div class=pt-card><div class=k>Cash Balance</div><div class=v>'+eur(cash)+'</div><div class=s>'+(100-invPct).toFixed(1)+'% cash buffer</div></div>'+"
    "'<div class=pt-card><div class=k>Invested</div><div class=v>'+eur(invTot)+'</div><div class=s>'+invPct.toFixed(1)+'% of budget</div></div>'+"
    "'<div class=pt-card><div class=k>Total Equity</div><div class=v>'+eur(eq)+'</div><div class=s>Return '+(totRetPct>=0?'+':'')+totRetPct.toFixed(2)+'%</div></div>'+"
    "'<div class=pt-card><div class=k>Open P&amp;L</div><div class=\"v '+pc+'\">'+eur(openPnl,true)+'</div><div class=\"s '+pc+'\">'+(openPnlPct>=0?'+':'')+openPnlPct.toFixed(2)+'% on invested</div></div>'+"
    "'<div class=pt-card><div class=k>Open Positions</div><div class=v>'+pos.length+' / '+maxPos+'</div><div class=s>FX €1 = $'+eurUsd.toFixed(4)+' ('+esc(cfg.fx_source)+')</div></div>';}"
    "var pt=document.getElementById('pt-pos-wrap');"
    "if(pt){if(!pos.length){pt.innerHTML='<p class=note>No candidates met all confluence and risk filters.</p>';}else{"
    "var rh='';for(var j=0;j<pos.length;j++){var p=pos[j],pc2=pcls(p.pnl_eur),pl='';"
    "for(var k=0;k<p.tabs.length;k++)pl+='<span class=pt-pill>'+esc(p.tabs[k])+'</span>';"
    "var si='';for(var k=0;k<p.signals.length;k++)si+='<li>'+esc(p.signals[k])+'</li>';"
    "for(var k=0;k<p.warnings.length;k++)si+='<li class=pt-dn>'+esc(p.warnings[k])+'</li>';"
    "rh+='<tr><td class=pt-num>'+p.rank+'</td><td class=stk><a class=tk href=\"'+esc(p.tv_url)+'\" target=_blank rel=noopener>'+esc(p.ticker)+'</a><br><span class=note>'+esc(p.name)+'</span></td>'+"
    "'<td class=pt-num><b>'+p.score.toFixed(1)+'</b><br><span class=note>'+p.confluence_count+' tabs</span></td>'+"
    "'<td class=pt-num>'+usd(p.entry)+'</td><td class=pt-num>'+usd(p.current_price)+'</td><td class=pt-num>'+p.qty.toFixed(3)+'</td><td class=pt-num>'+eur(p.invested_eur)+'</td>'+"
    "'<td class=\"pt-num '+pc2+'\"><b>'+eur(p.pnl_eur,true)+'</b><br>'+(p.pnl_pct>=0?'+':'')+p.pnl_pct.toFixed(2)+'%</td>'+"
    "'<td class=pt-num>'+usd(p.stop)+'<br><span class=note>'+(p.to_stop_pct>=0?'+':'')+p.to_stop_pct.toFixed(1)+'% · '+esc(p.stop_source)+'</span></td>'+"
    "'<td class=pt-num>'+usd(p.target)+'<br><span class=note>'+(p.to_target_pct>=0?'+':'')+p.to_target_pct.toFixed(1)+'% · '+esc(p.target_source)+'</span></td>'+"
    "'<td class=pt-num>'+usd(p.dont_chase_above)+'</td>'+"
    "'<td class=pt-rat><div class=pt-pills>'+pl+'</div><details><summary>Signal breakdown ('+p.signals.length+')</summary><ul>'+si+'</ul></details></td></tr>';}"
    "pt.innerHTML='<div class=tw><table class=dt id=pt-pos-table><tr><th>#</th><th class=stk>Ticker</th><th>Score</th><th>Entry $</th><th>Current $</th><th>Qty</th><th>Invested €</th><th>Open P&amp;L</th><th>Stop $</th><th>Target $</th><th>Don\\'t chase $</th><th>Rationale (Triggering Tabs)</th></tr>'+rh+'</table></div>';}}"
    "var sw=document.getElementById('pt-skip-wrap');"
    "if(sw){var topSkip=skip.slice(0,25);if(!topSkip.length){sw.innerHTML='<p class=note>None.</p>';}else{"
    "var sh='';for(var j=0;j<topSkip.length;j++){var s=topSkip[j],pl2='';for(var k=0;k<(s.tabs||[]).length;k++)pl2+='<span class=pt-pill>'+esc(s.tabs[k])+'</span>';"
    "sh+='<tr><td class=stk><a class=tk href=\"'+esc(s.tv_url)+'\" target=_blank rel=noopener>'+esc(s.ticker)+'</a> <span class=note>'+esc(s.name)+'</span></td>'+"
    "'<td class=pt-num>'+Number(s.score).toFixed(1)+'</td><td class=pt-num>'+s.confluence_count+'</td><td class=pt-num>'+usd(s.current_price)+'</td><td class=pt-num>'+usd(s.dont_chase_above)+'</td>'+"
    "'<td class=pt-rat><div class=pt-pills>'+pl2+'</div></td><td class=pt-rat>'+esc(s.reason)+'</td></tr>';}"
    "sw.innerHTML='<div class=tw><table class=dt id=pt-skip-table><tr><th class=stk>Ticker</th><th>Score</th><th>Tabs</th><th>Current $</th><th>Don\\'t chase $</th><th>Triggering Tabs</th><th>Why Skipped / Watchlist</th></tr>'+sh+'</table></div>';}}"
    "var ts=document.getElementById('pt-ts');if(ts)ts.textContent='Strategy evaluated: '+nowHel();"
    "try{localStorage.setItem(SK,JSON.stringify({minConf:minConf,maxPos:maxPos}));}catch(x){}"
    "}"
    "var mcEl=document.getElementById('pt-min-conf'),mpEl=document.getElementById('pt-max-pos'),rfEl=document.getElementById('pt-refresh'),rsEl=document.getElementById('pt-reset');"
    "if(rfEl)rfEl.addEventListener('click',function(){run(parseInt(mcEl?mcEl.value:'2',10)||2,parseInt(mpEl?mpEl.value:'10',10)||10);});"
    "if(rsEl)rsEl.addEventListener('click',function(){if(mcEl)mcEl.value='2';if(mpEl)mpEl.value='10';run(2,10);});"
    "if(mcEl)mcEl.addEventListener('change',function(){run(parseInt(mcEl.value,10)||2,parseInt(mpEl?mpEl.value:'10',10)||10);});"
    "if(mpEl)mpEl.addEventListener('change',function(){run(parseInt(mcEl?mcEl.value:'2',10)||2,parseInt(mpEl.value,10)||10);});"
    "var lv=document.getElementById('pt-live-rf');if(lv){if(!document.getElementById('rf'))lv.style.display='none';else lv.addEventListener('click',function(){var b=document.getElementById('rf');if(b)b.click();});}"
    "})();</script>"
)


def render(result: dict[str, Any] | None) -> str:
    """Render the complete Paper Trade tab HTML (display only, owner dashboard)."""
    if not result:
        return "<p class=note>No paper-trading data available yet.</p>"
    summary = result["summary"]
    macro = result["macro"]
    positions = result["positions"]
    skipped = result["skipped"]
    candidates = result.get("candidates") or []

    payload = {
        "config": {
            "starting_budget_eur": summary["starting_budget_eur"],
            "max_position_pct": summary["max_position_pct"],
            "max_positions": summary["max_positions"],
            "min_confluence": summary["min_confluence"],
            "eur_usd": summary["eur_usd"],
            "fx_source": summary["fx_source"],
        },
        "candidates": [
            {
                "ticker": c["ticker"],
                "name": c["name"],
                "tv_url": c["tv_url"],
                "score": c["score"],
                "confluence_count": c["confluence_count"],
                "tabs": c["tabs"],
                "signals": c["signals"],
                "warnings": c["warnings"],
                "entry": c["entry"],
                "current_price": c["current_price"],
                "stop": c["stop"],
                "stop_source": c["stop_source"],
                "target": c["target"],
                "target_source": c["target_source"],
                "dont_chase_above": c["dont_chase_above"],
                "reject_reasons": c["reject_reasons"],
            }
            for c in candidates
        ],
    }
    json_blob = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")

    return (
        CSS
        + "<div class=pt-wrap>"
        + "<h2>Paper Trade — Cross-Tab Confluence Engine</h2>"
        + "<div class=pt-banner><b>Simulated paper trading · display only · no real orders.</b> "
        + "Ranks US buyable candidates by combining signals from all 13 Stock Desk tabs "
        + "(Swing, Recovery, Most traded, Analyst upside, Breakout watch, Dividends, Fundamentals, "
        + "Metals &amp; FX, World markets, Global trending, IPO calendar 2027, Catalyst radar, Backtest &amp; Market). "
        + "Risk rules: €100,000 budget · max 5% (€5,000) per position · max 10 open positions · "
        + "respects don't-chase-above caps, Swing stops/targets, and Fundamentals/News vetoes. "
        + "Does not alter live trading rules, portfolio.yml, or trades.yml.</div>"
        + "<div class=pt-ctl>"
        + "<button type=button id=pt-refresh>Refresh / Re-run Strategy</button>"
        + "<label>Min confluence: <select id=pt-min-conf>"
        + "<option value=1>1+ tab</option>"
        + "<option value=2 selected>2+ tabs</option>"
        + "<option value=3>3+ tabs</option>"
        + "</select></label>"
        + "<label>Max positions: <select id=pt-max-pos>"
        + "<option value=5>5</option>"
        + "<option value=8>8</option>"
        + "<option value=10 selected>10</option>"
        + "</select></label>"
        + "<button type=button class=sec id=pt-reset>Reset</button>"
        + "<button type=button class=sec id=pt-live-rf title='Trigger live Stock Desk workflow refresh'>Refresh live desk data</button>"
        + f"<span class=pt-ts id=pt-ts>Strategy evaluated: {e(summary['evaluated_at'])}</span>"
        + "</div>"
        + _render_cards(summary)
        + _render_macro(macro)
        + "<h3>Simulated Paper Positions</h3>"
        + f"<div id=pt-pos-wrap>{_render_positions_table(positions)}</div>"
        + "<h3>Top Skipped / Watchlist Candidates</h3>"
        + "<div class=note>Candidates excluded by the don't-chase-above cap, Fundamentals Avoid, Bad news, duplicate share class, or the 10-position limit.</div>"
        + f"<div id=pt-skip-wrap>{_render_skipped_table(skipped)}</div>"
        + f"<script type=application/json id=pt-data>{json_blob}</script>"
        + JS
        + "</div>"
    )
