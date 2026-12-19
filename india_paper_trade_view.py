"""India Dragon Portfolio Paper Trade tab renderer (display only, no real orders).

Renders the simulated EUR 100,000 (converted to INR at the live EUR/INR rate) multi-asset,
sector-diversified India Dragon Portfolio paper-trading dashboard for the owner page.
Uses distinct DOM IDs (pi-pt-*) and global guard (window.__piPtInit) so it never collides
with the US Paper Trade tab when both are visited in the same session.
"""
from __future__ import annotations

import html
import json
from typing import Any

import india_paper_trade as IPT
import paper_trade_view as PTV

e = html.escape


def _fmt_eur(v: float, signed: bool = False) -> str:
    return PTV._fmt_eur(v, signed=signed)


def _fmt_inr(v: float | None, signed: bool = False, compact: bool = False) -> str:
    if v is None:
        return "–"
    sgn = "+" if (signed and v >= 0) else ("-" if v < 0 else "")
    av = abs(v)
    if compact:
        if av >= 1e7:
            return f"{sgn}₹{av / 1e7:.2f} Cr"
        if av >= 1e5:
            return f"{sgn}₹{av / 1e5:.2f} L"
    return f"{sgn}₹{av:,.2f}"


def _fmt_qty(qty: float, whole: bool) -> str:
    if whole:
        return f"{int(round(qty)):,}"
    return f"{qty:.3f}"


def _render_cards(summary: dict[str, Any]) -> str:
    pnl_c = PTV._pnl_cls(summary["open_pnl_eur"])
    ret_c = PTV._pnl_cls(summary["total_return_pct"])
    return (
        "<div class=pt-cards id=pi-pt-cards>"
        f"<div class=pt-card><div class=k>Starting Budget</div><div class=v>{_fmt_eur(summary['starting_budget_eur'])}</div>"
        f"<div class=s>{_fmt_inr(summary['starting_budget_inr'], compact=True)} @ €1 = ₹{summary['eur_inr']:.2f}</div></div>"
        f"<div class=pt-card><div class=k>Invested Capital</div><div class=v>{_fmt_eur(summary['invested_eur'])}</div>"
        f"<div class=s>{_fmt_inr(summary['invested_inr'], compact=True)} · {summary['invested_pct']:.1f}% ({summary['open_positions']}/{summary['max_positions']} pos)</div></div>"
        f"<div class=pt-card><div class=k>Available Cash</div><div class=v>{_fmt_eur(summary['cash_eur'])}</div>"
        f"<div class=s>{_fmt_inr(summary['cash_inr'], compact=True)} · {100.0 - summary['invested_pct']:.1f}% reserve</div></div>"
        f"<div class=pt-card><div class=k>Open P&amp;L</div><div class='v {pnl_c}'>{_fmt_eur(summary['open_pnl_eur'], True)}</div>"
        f"<div class='s {pnl_c}'>{_fmt_inr(summary['open_pnl_inr'], signed=True, compact=True)} ({summary['open_pnl_pct']:+.2f}%)</div></div>"
        f"<div class=pt-card><div class=k>Total Equity</div><div class='v {ret_c}'>{_fmt_eur(summary['total_equity_eur'])}</div>"
        f"<div class='s {ret_c}'>{_fmt_inr(summary['total_equity_inr'], compact=True)} ({summary['total_return_pct']:+.2f}%)</div></div>"
        f"<div class=pt-card><div class=k>Diversification</div><div class=v>{summary['distinct_sectors']} sectors</div>"
        f"<div class=s>{summary['metals_positions']} Metals · {summary['crypto_positions']} Crypto · ≤{summary['max_sector_pct']:g}% cap</div></div>"
        "</div>"
    )


def _render_macro(macro: dict[str, Any]) -> str:
    lt = str(macro.get("market_light") or "UNKNOWN").upper()
    rc = "regime-green" if lt == "GREEN" else ("regime-red" if lt == "RED" else "regime-yellow")
    parts = [f"<span class='pt-pill {rc}'>India Light: {e(lt)}</span>"]
    if macro.get("nifty") is not None:
        s50 = f" vs 50d {macro['nifty_sma50']:,.0f}" if macro.get("nifty_sma50") else ""
        parts.append(f"<b>Nifty 50:</b> {macro['nifty']:,.1f}{s50}")
    if macro.get("india_vix") is not None:
        parts.append(f"<b>India VIX:</b> {macro['india_vix']:.2f}")
    parts.append(f"<b>FX:</b> €1 = ₹{macro['eur_inr']:.2f} ({e(macro.get('fx_source') or '')}) · $1 = ₹{macro['usd_inr']:.2f}")
    if macro.get("gold_inr") is not None:
        gd = f" ({macro['gold_d1']:+.2f}%)" if macro.get("gold_d1") is not None else ""
        parts.append(f"<b>Gold:</b> {_fmt_inr(macro['gold_inr'], compact=True)}/oz{gd}")
    if macro.get("btc_inr") is not None:
        bd = f" ({macro['btc_d1']:+.2f}%)" if macro.get("btc_d1") is not None else ""
        parts.append(f"<b>BTC:</b> {_fmt_inr(macro['btc_inr'], compact=True)}{bd}")
    if macro.get("world_total"):
        parts.append(f"<b>World breadth:</b> {macro['world_up']}↑ / {macro['world_dn']}↓ of {macro['world_total']}")
    if macro.get("bt_cagr") is not None:
        parts.append(f"<b>India backtest:</b> CAGR {macro['bt_cagr']:.1f}% · MaxDD {macro.get('bt_max_dd', 0):.1f}%")
    return "<div class=pt-macro>" + " &nbsp;·&nbsp; ".join(parts) + "</div>"


def _render_sector_breakdown(breakdown: list[dict[str, Any]]) -> str:
    if not breakdown:
        return "<p class=note>No active sectors.</p>"
    rows_html = []
    for b in breakdown:
        pct = b["pct_of_budget"]
        cap = b["cap_pct"]
        fill = min(100.0, (pct / cap) * 100.0) if cap > 0 else 0.0
        over = " over" if b.get("over_cap") else ""
        rows_html.append(
            "<tr>"
            f"<td><b>{e(b['sector'])}</b></td>"
            f"<td class=pt-num>{b['positions']}</td>"
            f"<td class=pt-num>{_fmt_eur(b['invested_eur'])}<br><span class=note>{_fmt_inr(b['invested_inr'], compact=True)}</span></td>"
            f"<td class=pt-num><b>{pct:.1f}%</b> <span class=pt-bar-bg><span class='pt-bar-fg{over}' style='width:{fill:.1f}%'></span></span></td>"
            f"<td class=pt-num>≤{cap:g}% ({_fmt_eur(b['cap_eur'])} / {_fmt_inr(b['cap_inr'], compact=True)})</td>"
            "</tr>"
        )
    return (
        "<div class=tw><table class=dt>"
        "<tr><th>Sector</th><th>Positions</th><th>Invested (€ / ₹)</th><th>% of Budget (≤25% Cap)</th><th>Sector Cap</th></tr>"
        + "".join(rows_html)
        + "</table></div>"
    )


def _render_positions_table(positions: list[dict[str, Any]]) -> str:
    if not positions:
        return "<p class=note>No simulated positions qualify under the current filters.</p>"
    rows_html = []
    for p in positions:
        pnl_c = PTV._pnl_cls(p["pnl_eur"])
        pen = p["div_penalty"]
        pen_str = f"{pen:+.0f}" if pen else "0"
        pen_cls = "pt-dn" if pen < 0 else "pt-nt"
        pills = "".join(f"<span class=pt-pill>{e(t)}</span>" for t in p.get("tabs") or [])
        sigs = "".join(f"<li>{e(s)}</li>" for s in p.get("signals") or [])
        warns = "".join(f"<li class=pt-dn>{e(w)}</li>" for w in p.get("warnings") or [])
        details = f"<details><summary>Why ({len(p.get('signals') or [])} signals)</summary><ul>{sigs}{warns}</ul></details>"
        rows_html.append(
            "<tr>"
            f"<td class='stk pt-tk'><a class=tk href=\"{e(p['tv_url'])}\" target=_blank rel=noopener>{e(p['ticker'])}</a>"
            f"<br><span class=note>{e(p['name'])}</span></td>"
            f"<td class=pt-num><b>{p['rank']}</b></td>"
            f"<td><b>{e(p['sector'])}</b><br>{PTV._asset_pill(p.get('asset_class', 'Equity'))}</td>"
            f"<td class=pt-num>{p['base_score']:.1f}<br><span class=note>{p['confluence_count']} tabs</span></td>"
            f"<td class='pt-num {pen_cls}'>{pen_str}</td>"
            f"<td class=pt-num><b>{p['effective_score']:.1f}</b></td>"
            f"<td class=pt-num>{_fmt_inr(p['entry'])}</td>"
            f"<td class=pt-num>{_fmt_inr(p['current_price'])}</td>"
            f"<td class=pt-num>{_fmt_qty(p['qty'], bool(p.get('whole_shares')))}</td>"
            f"<td class=pt-num>{_fmt_eur(p['invested_eur'])}<br><span class=note>{_fmt_inr(p['invested_inr'], compact=True)}</span></td>"
            f"<td class='pt-num {pnl_c}'><b>{_fmt_eur(p['pnl_eur'], True)}</b><br>{_fmt_inr(p['pnl_inr'], signed=True, compact=True)} ({p['pnl_pct']:+.2f}%)</td>"
            f"<td class=pt-num>{_fmt_inr(p['stop'])}<br><span class=note>{p['to_stop_pct']:+.1f}% · {e(p.get('stop_source') or '')}</span></td>"
            f"<td class=pt-num>{_fmt_inr(p['target'])}<br><span class=note>{p['to_target_pct']:+.1f}% · {e(p.get('target_source') or '')}</span></td>"
            f"<td class=pt-rat><div class=pt-pills>{pills}</div>{details}</td>"
            "</tr>"
        )
    return (
        "<div class=tw><table class=dt id=pi-pt-pos-table>"
        "<tr><th class=stk>Ticker</th><th>#</th><th>Sector / Asset</th><th>Base Score</th><th>Div Penalty</th>"
        "<th>Eff Score</th><th>Entry ₹</th><th>Current ₹</th><th>Qty</th><th>Invested € / ₹</th>"
        "<th>Open P&amp;L</th><th>Stop ₹</th><th>Target ₹</th><th>Confirming Tabs &amp; Rationale</th></tr>"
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
            f"<td class='stk pt-tk'><a class=tk href=\"{e(s['tv_url'])}\" target=_blank rel=noopener>{e(s['ticker'])}</a>"
            f"<br><span class=note>{e(s['name'])}</span></td>"
            f"<td class=pt-sec-col>{e(s.get('sector') or '–')}</td>"
            f"<td class=pt-num>{s['score']:.1f}</td>"
            f"<td class=pt-num>{s['confluence_count']}</td>"
            f"<td class=pt-num>{_fmt_inr(s['current_price'])}</td>"
            f"<td class=pt-num>{_fmt_inr(s['dont_chase_above'])}</td>"
            f"<td class=pt-tabs-col><div class=pt-pills>{pills}</div></td>"
            f"<td class=pt-why>{e(s['reason'])}</td>"
            "</tr>"
        )
    return (
        "<div class=tw><table class=dt id=pi-pt-skip-table>"
        "<tr><th class=stk>Ticker</th><th>Sector</th><th>Base Score</th><th>Tabs</th><th>Current ₹</th>"
        "<th>Don't chase ₹</th><th>Triggering Tabs</th><th>Why Skipped / Watchlist</th></tr>"
        + "".join(rows_html)
        + "</table></div>"
    )


JS = (
    "<script>(function(){"
    "if(window.__piPtInit)return;window.__piPtInit=1;"
    "var el=document.getElementById('pi-pt-data');if(!el)return;"
    "var DATA;try{DATA=JSON.parse(el.textContent)}catch(x){return;}"
    "var SK='stockdesk-in-pt-dragon-cfg';"
    "function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\"/g,'&quot;');}"
    "function eur(v,sgn){var n=Number(v||0);return '€'+(sgn&&n>=0?'+':'')+n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});}"
    "function inr(v,sgn,cmp){if(v==null)return '–';var n=Number(v),s=sgn&&n>=0?'+':(n<0?'-':''),a=Math.abs(n);"
    "if(cmp){if(a>=1e7)return s+'₹'+(a/1e7).toFixed(2)+' Cr';if(a>=1e5)return s+'₹'+(a/1e5).toFixed(2)+' L';}"
    "return s+'₹'+a.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});}"
    "function pcls(v){return v>0.005?'pt-up':(v<-0.005?'pt-dn':'pt-nt');}"
    "function apill(a){return a==='Metals'?'<span class=\"pt-pill metals\">Metals</span>':(a==='Crypto'?'<span class=\"pt-pill crypto\">Crypto</span>':'<span class=pt-pill>Equity</span>');}"
    "function nowHel(){try{return new Date().toLocaleString('en-GB',{timeZone:'Europe/Helsinki',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'})+' Helsinki';}catch(x){return new Date().toISOString();}}"
    "function run(minConf,maxPos,penStep){"
    "var cfg=DATA.config,eurInr=cfg.eur_inr,budget=cfg.starting_budget_eur,budgetInr=Math.round(budget*eurInr*100)/100;"
    "var maxPosEur=Math.round(budget*(cfg.max_position_pct/100)*100)/100;"
    "var maxSecEur=Math.round(budget*(cfg.max_sector_pct/100)*100)/100;"
    "var maxSecInr=Math.round(maxSecEur*eurInr*100)/100;"
    "var rem=[],skip=[];"
    "for(var i=0;i<DATA.candidates.length;i++){"
    "var c=DATA.candidates[i],rs=(c.reject_reasons||[]).slice();"
    "if(c.confluence_count<minConf&&!rs.length)rs.push('Below min confluence ('+c.confluence_count+' < '+minConf+' tabs)');"
    "if(rs.length){skip.push({ticker:c.ticker,name:c.name,sector:c.sector,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:rs.join('; ')});}else{rem.push(c);}"
    "}"
    "var pos=[],secCnt={},secInv={},secInvInr={},invTot=0,invInrTot=0,valTot=0,valInrTot=0,mPick=0,cPick=0;"
    "while(pos.length<maxPos&&rem.length){"
    "var slotsLeft=maxPos-pos.length;"
    "var hasM=rem.some(function(x){return x.asset_class==='Metals';});"
    "var hasC=rem.some(function(x){return x.asset_class==='Crypto';});"
    "var needM=(mPick===0)&&hasM,needC=(cPick===0)&&hasC,resSlots=(needM?1:0)+(needC?1:0);"
    "var nextRem=[],elig=[];"
    "for(var i=0;i<rem.length;i++){"
    "var c=rem[i],sec=c.sector||'Other',su=secInv[sec]||0,sr=Math.round((maxSecEur-su)*100)/100,cr=Math.round((budget-invTot)*100)/100,ae=Math.min(maxPosEur,sr,cr);"
    "if(ae<50){skip.push({ticker:c.ticker,name:c.name,sector:sec,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:sr<50?'Sector cap reached ('+sec+')':'Budget fully deployed'});continue;}"
    "var ai=ae*eurInr;"
    "if(c.asset_class==='Equity'&&Math.floor(ai/c.entry)<1){skip.push({ticker:c.ticker,name:c.name,sector:sec,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:'Share price exceeds 5% cap'});continue;}"
    "nextRem.push(c);"
    "if(resSlots>=slotsLeft&&!((needM&&c.asset_class==='Metals')||(needC&&c.asset_class==='Crypto')))continue;"
    "var ex=secCnt[sec]||0,pen=-penStep*ex,eff=Math.round((c.score+pen)*100)/100;"
    "elig.push({eff:eff,base:c.score,pen:pen,c:c});"
    "}"
    "if(!elig.length){rem=nextRem;break;}"
    "elig.sort(function(a,b){return (b.eff-a.eff)||(b.base-a.base)||(a.c.ticker<b.c.ticker?-1:1);});"
    "var pk=elig[0],c=pk.c,sec=c.sector||'Other';"
    "rem=nextRem.filter(function(x){return x.ticker!==c.ticker;});"
    "var sr=Math.round((maxSecEur-(secInv[sec]||0))*100)/100,cr=Math.round((budget-invTot)*100)/100,ae=Math.min(maxPosEur,sr,cr),ai=ae*eurInr;"
    "var qty=c.asset_class==='Equity'?Math.floor(ai/c.entry):Math.floor((ai/c.entry)*1000)/1000;"
    "var invI=Math.round(qty*c.entry*100)/100,invE=Math.round((invI/eurInr)*100)/100;"
    "var mvI=Math.round(qty*c.current_price*100)/100,mvE=Math.round((mvI/eurInr)*100)/100;"
    "var pnlI=Math.round((mvI-invI)*100)/100,pnlE=Math.round((mvE-invE)*100)/100;"
    "var pnlP=c.entry>0?Math.round(((c.current_price-c.entry)/c.entry)*10000)/100:0;"
    "var tsP=c.stop&&c.current_price?Math.round(((c.stop-c.current_price)/c.current_price)*1000)/10:0;"
    "var ttP=c.target&&c.current_price?Math.round(((c.target-c.current_price)/c.current_price)*1000)/10:0;"
    "secCnt[sec]=(secCnt[sec]||0)+1;secInv[sec]=Math.round(((secInv[sec]||0)+invE)*100)/100;secInvInr[sec]=Math.round(((secInvInr[sec]||0)+invI)*100)/100;"
    "invTot=Math.round((invTot+invE)*100)/100;invInrTot=Math.round((invInrTot+invI)*100)/100;"
    "valTot=Math.round((valTot+mvE)*100)/100;valInrTot=Math.round((valInrTot+mvI)*100)/100;"
    "if(c.asset_class==='Metals')mPick++;if(c.asset_class==='Crypto')cPick++;"
    "pos.push({rank:pos.length+1,ticker:c.ticker,name:c.name,asset_class:c.asset_class,sector:sec,tv_url:c.tv_url,base_score:c.score,div_penalty:pk.pen,effective_score:pk.eff,confluence_count:c.confluence_count,tabs:c.tabs,signals:c.signals,warnings:c.warnings,entry:c.entry,current_price:c.current_price,qty:qty,whole:c.asset_class==='Equity',invested_eur:invE,invested_inr:invI,pnl_eur:pnlE,pnl_inr:pnlI,pnl_pct:pnlP,stop:c.stop,stop_source:c.stop_source,to_stop_pct:tsP,target:c.target,target_source:c.target_source,to_target_pct:ttP});"
    "}"
    "for(var i=0;i<rem.length;i++){var c=rem[i];skip.push({ticker:c.ticker,name:c.name,sector:c.sector,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:'Outside top '+maxPos+' after diversification re-ranking'});}"
    "var cashE=Math.round((budget-invTot)*100)/100,cashI=Math.round((budgetInr-invInrTot)*100)/100;"
    "var opE=Math.round((valTot-invTot)*100)/100,opI=Math.round((valInrTot-invInrTot)*100)/100;"
    "var opP=invTot>0?Math.round((opE/invTot)*10000)/100:0;"
    "var eqE=Math.round((cashE+valTot)*100)/100,eqI=Math.round((cashI+valInrTot)*100)/100;"
    "var retP=budget>0?Math.round(((eqE-budget)/budget)*10000)/100:0;"
    "var invP=budget>0?Math.round((invTot/budget)*1000)/10:0;"
    "var secs=Object.keys(secCnt).sort(function(a,b){return (secInv[b]-secInv[a])||(a<b?-1:1);});"
    "var cards=document.getElementById('pi-pt-cards');"
    "if(cards){cards.innerHTML="
    "'<div class=pt-card><div class=k>Starting Budget</div><div class=v>'+eur(budget)+'</div><div class=s>'+inr(budgetInr,false,true)+' @ €1 = ₹'+eurInr.toFixed(2)+'</div></div>'"
    "+'<div class=pt-card><div class=k>Invested Capital</div><div class=v>'+eur(invTot)+'</div><div class=s>'+inr(invInrTot,false,true)+' · '+invP.toFixed(1)+'% ('+pos.length+'/'+maxPos+' pos)</div></div>'"
    "+'<div class=pt-card><div class=k>Available Cash</div><div class=v>'+eur(cashE)+'</div><div class=s>'+inr(cashI,false,true)+' · '+(100-invP).toFixed(1)+'% reserve</div></div>'"
    "+'<div class=pt-card><div class=k>Open P&amp;L</div><div class=\"v '+pcls(opE)+'\">'+eur(opE,true)+'</div><div class=\"s '+pcls(opE)+'\">'+inr(opI,true,true)+' ('+(opP>=0?'+':'')+opP.toFixed(2)+'%)</div></div>'"
    "+'<div class=pt-card><div class=k>Total Equity</div><div class=\"v '+pcls(retP)+'\">'+eur(eqE)+'</div><div class=\"s '+pcls(retP)+'\">'+inr(eqI,false,true)+' ('+(retP>=0?'+':'')+retP.toFixed(2)+'%)</div></div>'"
    "+'<div class=pt-card><div class=k>Diversification</div><div class=v>'+secs.length+' sectors</div><div class=s>'+mPick+' Metals · '+cPick+' Crypto · ≤'+cfg.max_sector_pct+'% cap</div></div>';}"
    "var sw=document.getElementById('pi-pt-sec-wrap');"
    "if(sw){var sh='';for(var i=0;i<secs.length;i++){var k=secs[i],p=Math.round((secInv[k]/budget)*1000)/10,fl=Math.min(100,(p/cfg.max_sector_pct)*100),ov=p>cfg.max_sector_pct+0.01?' over':'';"
    "sh+='<tr><td><b>'+esc(k)+'</b></td><td class=pt-num>'+secCnt[k]+'</td><td class=pt-num>'+eur(secInv[k])+'<br><span class=note>'+inr(secInvInr[k],false,true)+'</span></td><td class=pt-num><b>'+p.toFixed(1)+'%</b> <span class=pt-bar-bg><span class=\"pt-bar-fg'+ov+'\" style=\"width:'+fl.toFixed(1)+'%\"></span></span></td><td class=pt-num>≤'+cfg.max_sector_pct+'% ('+eur(maxSecEur)+' / '+inr(maxSecInr,false,true)+')</td></tr>';}"
    "sw.innerHTML=sh?'<div class=tw><table class=dt><tr><th>Sector</th><th>Positions</th><th>Invested (€ / ₹)</th><th>% of Budget (≤25% Cap)</th><th>Sector Cap</th></tr>'+sh+'</table></div>':'<p class=note>No active sectors.</p>';}"
    "var pw=document.getElementById('pi-pt-pos-wrap');"
    "if(pw){var ph='';for(var i=0;i<pos.length;i++){var p=pos[i],pc=pcls(p.pnl_eur),ps=p.div_penalty?(p.div_penalty>0?'+':'')+p.div_penalty:'0',pnc=p.div_penalty<0?'pt-dn':'pt-nt';"
    "var pl=(p.tabs||[]).map(function(t){return '<span class=pt-pill>'+esc(t)+'</span>';}).join('');"
    "var sg=(p.signals||[]).map(function(x){return '<li>'+esc(x)+'</li>';}).join('');"
    "var wn=(p.warnings||[]).map(function(x){return '<li class=pt-dn>'+esc(x)+'</li>';}).join('');"
    "var qstr=p.whole?Math.round(p.qty).toLocaleString('en-US'):p.qty.toFixed(3);"
    "ph+='<tr><td class=\"stk pt-tk\"><a class=tk href=\"'+esc(p.tv_url)+'\" target=_blank rel=noopener>'+esc(p.ticker)+'</a><br><span class=note>'+esc(p.name)+'</span></td>'"
    "+'<td class=pt-num><b>'+p.rank+'</b></td><td><b>'+esc(p.sector)+'</b><br>'+apill(p.asset_class)+'</td>'"
    "+'<td class=pt-num>'+p.base_score.toFixed(1)+'<br><span class=note>'+p.confluence_count+' tabs</span></td>'"
    "+'<td class=\"pt-num '+pnc+'\">'+ps+'</td><td class=pt-num><b>'+p.effective_score.toFixed(1)+'</b></td>'"
    "+'<td class=pt-num>'+inr(p.entry)+'</td><td class=pt-num>'+inr(p.current_price)+'</td>'"
    "+'<td class=pt-num>'+qstr+'</td><td class=pt-num>'+eur(p.invested_eur)+'<br><span class=note>'+inr(p.invested_inr,false,true)+'</span></td>'"
    "+'<td class=\"pt-num '+pc+'\"><b>'+eur(p.pnl_eur,true)+'</b><br>'+inr(p.pnl_inr,true,true)+' ('+(p.pnl_pct>=0?'+':'')+p.pnl_pct.toFixed(2)+'%)</td>'"
    "+'<td class=pt-num>'+inr(p.stop)+'<br><span class=note>'+(p.to_stop_pct>=0?'+':'')+p.to_stop_pct.toFixed(1)+'% · '+esc(p.stop_source||'')+'</span></td>'"
    "+'<td class=pt-num>'+inr(p.target)+'<br><span class=note>'+(p.to_target_pct>=0?'+':'')+p.to_target_pct.toFixed(1)+'% · '+esc(p.target_source||'')+'</span></td>'"
    "+'<td class=pt-rat><div class=pt-pills>'+pl+'</div><details><summary>Why ('+(p.signals||[]).length+' signals)</summary><ul>'+sg+wn+'</ul></details></td></tr>';}"
    "pw.innerHTML=ph?'<div class=tw><table class=dt id=pi-pt-pos-table><tr><th class=stk>Ticker</th><th>#</th><th>Sector / Asset</th><th>Base Score</th><th>Div Penalty</th><th>Eff Score</th><th>Entry ₹</th><th>Current ₹</th><th>Qty</th><th>Invested € / ₹</th><th>Open P&amp;L</th><th>Stop ₹</th><th>Target ₹</th><th>Confirming Tabs &amp; Rationale</th></tr>'+ph+'</table></div>':'<p class=note>No simulated positions qualify under the current filters.</p>';}"
    "var kw=document.getElementById('pi-pt-skip-wrap');"
    "if(kw){var kh='',lim=Math.min(skip.length,25);for(var i=0;i<lim;i++){var s=skip[i],pl=(s.tabs||[]).map(function(t){return '<span class=pt-pill>'+esc(t)+'</span>';}).join('');"
    "kh+='<tr><td class=\"stk pt-tk\"><a class=tk href=\"'+esc(s.tv_url)+'\" target=_blank rel=noopener>'+esc(s.ticker)+'</a><br><span class=note>'+esc(s.name)+'</span></td><td class=pt-sec-col>'+esc(s.sector||'–')+'</td><td class=pt-num>'+s.score.toFixed(1)+'</td><td class=pt-num>'+s.confluence_count+'</td><td class=pt-num>'+inr(s.current_price)+'</td><td class=pt-num>'+inr(s.dont_chase_above)+'</td><td class=pt-tabs-col><div class=pt-pills>'+pl+'</div></td><td class=pt-why>'+esc(s.reason)+'</td></tr>';}"
    "kw.innerHTML=kh?'<div class=tw><table class=dt id=pi-pt-skip-table><tr><th class=stk>Ticker</th><th>Sector</th><th>Base Score</th><th>Tabs</th><th>Current ₹</th><th>Don\\'t chase ₹</th><th>Triggering Tabs</th><th>Why Skipped / Watchlist</th></tr>'+kh+'</table></div>':'<p class=note>None.</p>';}"
    "var ts=document.getElementById('pi-pt-ts');if(ts)ts.textContent='Strategy evaluated: '+nowHel();"
    "if(window.StockDeskTables&&window.StockDeskTables.enhance){window.StockDeskTables.enhance(document);if(window.StockDeskTables.syncScrollbars)window.StockDeskTables.syncScrollbars();}"
    "}"
    "var btn=document.getElementById('pi-pt-run'),rst=document.getElementById('pi-pt-reset'),lrf=document.getElementById('pi-pt-live-rf');"
    "var sConf=document.getElementById('pi-pt-min-conf'),sPos=document.getElementById('pi-pt-max-pos'),sPen=document.getElementById('pi-pt-sec-pen');"
    "function go(){var mc=parseInt(sConf.value,10)||2,mp=parseInt(sPos.value,10)||14,ps=parseFloat(sPen.value)||10;"
    "try{localStorage.setItem(SK,JSON.stringify({mc:mc,mp:mp,ps:ps}));}catch(x){}"
    "run(mc,mp,ps);}"
    "if(btn)btn.addEventListener('click',go);"
    "if(sConf)sConf.addEventListener('change',go);"
    "if(sPos)sPos.addEventListener('change',go);"
    "if(sPen)sPen.addEventListener('change',go);"
    "if(rst)rst.addEventListener('click',function(){sConf.value='2';sPos.value='14';sPen.value='10';try{localStorage.removeItem(SK);}catch(x){}run(2,14,10);});"
    "if(lrf)lrf.addEventListener('click',function(){var mainRf=document.getElementById('rf');if(mainRf){mainRf.click();}else{location.reload();}});"
    "try{var saved=JSON.parse(localStorage.getItem(SK)||'null');if(saved&&saved.mc&&saved.mp&&saved.ps){sConf.value=String(saved.mc);sPos.value=String(saved.mp);sPen.value=String(saved.ps);run(saved.mc,saved.mp,saved.ps);}}catch(x){}"
    "})();</script>"
)


def render(result: dict[str, Any] | None) -> str:
    """Render the owner-only India Dragon Portfolio Paper Trade tab HTML fragment."""
    if not result:
        return (
            "<h2>India Paper Trade (Dragon Portfolio)</h2>"
            "<p class=note>No India paper-trading snapshot available yet. Run the Stock Desk pipeline to populate data/in/results.json.</p>"
        )

    summary = result["summary"]
    macro = result["macro"]
    sector_breakdown = result.get("sector_breakdown") or []
    positions = result.get("positions") or []
    skipped = result.get("skipped") or []

    payload = {
        "config": {
            "starting_budget_eur": summary["starting_budget_eur"],
            "max_position_pct": summary["max_position_pct"],
            "max_sector_pct": summary["max_sector_pct"],
            "eur_inr": summary["eur_inr"],
            "usd_inr": summary["usd_inr"],
        },
        "candidates": [
            {
                "ticker": c["ticker"],
                "name": c["name"],
                "asset_class": c["asset_class"],
                "sector": c["sector"],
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
            for c in (result.get("candidates") or [])
        ],
    }
    json_blob = json.dumps(payload, separators=(",", ":")).replace("</", "<\\/")

    return (
        PTV.CSS
        + "<div class=pt-wrap>"
        + "<h2>India Paper Trade — Dragon Portfolio (NSE + Metals + Crypto · Simulated)</h2>"
        + "<div class=pt-banner>"
        + f"<b>Display-only simulated India paper portfolio ({_fmt_eur(summary['starting_budget_eur'])} = {_fmt_inr(summary['starting_budget_inr'], compact=True)} at €1 = ₹{summary['eur_inr']:.2f}).</b> "
        + "Multi-asset, sector-diversified engine aggregating all India Stock Desk tabs (Swing, Recovery, Most traded, Analyst upside, "
        + "Breakout watch, Dividends, Fundamentals, IPOs, Catalyst radar) plus global <b>Metals</b> and <b>Crypto</b> sleeves in ₹. "
        + f"Hard caps: <b>≤{summary['max_position_pct']:g}% ({_fmt_eur(summary['max_position_eur'])})</b> per position (whole NSE shares), "
        + f"<b>≤{summary['max_sector_pct']:g}% ({_fmt_eur(summary['max_sector_eur'])})</b> per sector, "
        + f"iterative diversification penalty (<b>-{summary['sector_penalty_step']:g} pts</b> per existing position in the same sector), "
        + "and guaranteed Metals + Crypto sleeves. No real orders are placed; live trading rules, portfolio.yml, and trades.yml are completely untouched."
        + "</div>"
        + "<div class=pt-ctl>"
        + "<button type=button id=pi-pt-run>Refresh / Re-run Strategy</button>"
        + "<label>Target positions: <select id=pi-pt-max-pos>"
        + "<option value=12>12</option>"
        + "<option value=14 selected>14</option>"
        + "<option value=15>15</option>"
        + "</select></label>"
        + "<label>Min confluence: <select id=pi-pt-min-conf>"
        + "<option value=1>1+ tab</option>"
        + "<option value=2 selected>2+ tabs</option>"
        + "<option value=3>3+ tabs</option>"
        + "</select></label>"
        + "<label>Sector penalty: <select id=pi-pt-sec-pen>"
        + "<option value=8>-8 / pos</option>"
        + "<option value=10 selected>-10 / pos</option>"
        + "<option value=12>-12 / pos</option>"
        + "</select></label>"
        + "<button type=button class=sec id=pi-pt-reset>Reset</button>"
        + "<button type=button class=sec id=pi-pt-live-rf title='Trigger live Stock Desk workflow refresh'>Refresh live desk data</button>"
        + f"<span class=pt-ts id=pi-pt-ts>Strategy evaluated: {e(summary['evaluated_at'])}</span>"
        + "</div>"
        + _render_cards(summary)
        + _render_macro(macro)
        + "<h3>Sector Breakdown (Hard ≤25% Cap per Sector)</h3>"
        + f"<div id=pi-pt-sec-wrap>{_render_sector_breakdown(sector_breakdown)}</div>"
        + "<h3>Simulated Open Positions (Iterative Diversification Re-Ranked)</h3>"
        + f"<div id=pi-pt-pos-wrap>{_render_positions_table(positions)}</div>"
        + "<h3>Top Skipped / Watchlist Candidates</h3>"
        + "<div class=note>Candidates excluded by the don't-chase-above cap, 25% sector cap, Fundamentals Avoid, Bad news, share-price cap, or target position count.</div>"
        + f"<div id=pi-pt-skip-wrap>{_render_skipped_table(skipped)}</div>"
        + "<div class='note pt-foot'>Simulated India paper-trading portfolio (display only — no real orders placed; live trading rules, portfolio.yml, and trades.yml are unchanged). General guidance only, not personalised investment advice.</div>"
        + f"<script type=application/json id=pi-pt-data>{json_blob}</" + "script>"
        + JS
        + "</div>"
    )
