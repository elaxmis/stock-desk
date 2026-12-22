"""India Dragon Portfolio Paper Trade tab renderer (display only, no real orders).

Renders the persisted EUR 100,000 (converted to INR at the live EUR/INR rate) multi-asset,
sector-diversified India Dragon Portfolio paper-trading dashboard for the owner page, with
locked entry dates/prices, live mark-to-market Open P&L (EUR, INR, %), Realized P&L,
Closed Trades history, and a local browser-side What-If preview that never alters the
persisted ledger. Uses distinct DOM IDs (pi-pt-*) and global guard (window.__piPtInit)
so it never collides with the US Paper Trade tab when both are visited in the same session.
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
    day_eur = float(summary.get("day_pnl_eur", 0.0))
    day_inr = float(summary.get("day_pnl_inr", 0.0))
    day_pct = float(summary.get("day_pnl_pct", 0.0))
    day_cov = int(summary.get("day_pnl_covered", 0))
    day_c = PTV._pnl_cls(day_eur) if day_cov > 0 else "pt-nt"
    day_val_html = _fmt_eur(day_eur, True) if (day_cov > 0 or summary["open_positions"] == 0) else "–"
    day_sub_html = (
        f"{_fmt_inr(day_inr, signed=True, compact=True)} ({day_pct:+.2f}% vs prev close)"
        if (day_cov > 0 or summary["open_positions"] == 0)
        else "Prev close unavailable"
    )
    real_eur = float(summary.get("realized_pnl_eur", 0.0))
    real_inr = float(summary.get("realized_pnl_inr", 0.0))
    real_c = PTV._pnl_cls(real_eur)
    ret_c = PTV._pnl_cls(summary["total_return_pct"])
    closed_cnt = int(summary.get("closed_trades_count", 0))
    inc = summary.get("inception_date") or summary.get("as_of_date") or ""
    runs = int(summary.get("run_count", 1))
    inc_note = f"Since {e(inc)} · {runs} run{'s' if runs != 1 else ''}" if inc else f"≤{summary['max_sector_pct']:g}% cap"
    return (
        "<div class=pt-cards id=pi-pt-cards>"
        f"<div class=pt-card><div class=k>Total Equity</div><div class='v {ret_c}'>{_fmt_eur(summary['total_equity_eur'])}</div>"
        f"<div class='s {ret_c}'>{_fmt_inr(summary['total_equity_inr'], compact=True)} ({summary['total_return_pct']:+.2f}%) · {inc_note}</div></div>"
        f"<div class=pt-card><div class=k>Today's P&amp;L</div><div class='v {day_c}'>{day_val_html}</div>"
        f"<div class='s {day_c}'>{day_sub_html}</div></div>"
        f"<div class=pt-card><div class=k>Open P&amp;L</div><div class='v {pnl_c}'>{_fmt_eur(summary['open_pnl_eur'], True)}</div>"
        f"<div class='s {pnl_c}'>{_fmt_inr(summary['open_pnl_inr'], signed=True, compact=True)} ({summary['open_pnl_pct']:+.2f}%)</div></div>"
        f"<div class=pt-card><div class=k>Realized P&amp;L</div><div class='v {real_c}'>{_fmt_eur(real_eur, True)}</div>"
        f"<div class='s {real_c}'>{_fmt_inr(real_inr, signed=True, compact=True)} · {closed_cnt} closed trade{'s' if closed_cnt != 1 else ''}</div></div>"
        f"<div class=pt-card><div class=k>Invested Capital</div><div class=v>{_fmt_eur(summary['invested_eur'])}</div>"
        f"<div class=s>{_fmt_inr(summary['invested_inr'], compact=True)} · {summary['invested_pct']:.1f}% ({summary['open_positions']}/{summary['max_positions']} pos)</div></div>"
        f"<div class=pt-card><div class=k>Available Cash</div><div class=v>{_fmt_eur(summary['cash_eur'])}</div>"
        f"<div class=s>{_fmt_inr(summary['cash_inr'], compact=True)} · Start {_fmt_eur(summary['starting_budget_eur'])} ({_fmt_inr(summary['starting_budget_inr'], compact=True)}) @ €1 = ₹{summary['eur_inr']:.2f}</div></div>"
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
        edate = p.get("entry_date") or "–"
        dheld = int(p.get("days_held", 0))
        mv_eur = float(p.get("market_value_eur", p["invested_eur"]))
        d_chg = p.get("day_chg_per_share")
        d_pct = p.get("day_chg_pct")
        d_eur = p.get("day_pnl_eur")
        d_inr = p.get("day_pnl_inr")
        if d_chg is not None and d_pct is not None:
            dc_c = PTV._pnl_cls(d_chg)
            day_chg_cell = f"<td class='pt-num {dc_c}'><b>{_fmt_inr(d_chg, signed=True)}</b><br>({d_pct:+.2f}%)</td>"
        else:
            day_chg_cell = "<td class='pt-num pt-nt'>–</td>"
        if d_eur is not None and d_inr is not None:
            dp_c = PTV._pnl_cls(d_eur)
            day_pnl_cell = f"<td class='pt-num {dp_c}'><b>{_fmt_eur(d_eur, True)}</b><br>{_fmt_inr(d_inr, signed=True, compact=True)}</td>"
        else:
            day_pnl_cell = "<td class='pt-num pt-nt'>–</td>"
        rows_html.append(
            "<tr>"
            f"<td class='stk pt-tk'><a class=tk href=\"{e(p['tv_url'])}\" target=_blank rel=noopener>{e(p['ticker'])}</a>"
            f"<br><span class=note>{e(p['name'])}</span></td>"
            f"<td class=pt-num><b>{p['rank']}</b></td>"
            f"<td><b>{e(p['sector'])}</b><br>{PTV._asset_pill(p.get('asset_class', 'Equity'))}</td>"
            f"<td class=pt-num>{e(edate)}<br><span class=note>{dheld}d held</span></td>"
            f"<td class=pt-num>{p['base_score']:.1f}<br><span class=note>{p['confluence_count']} tabs</span></td>"
            f"<td class='pt-num {pen_cls}'>{pen_str}</td>"
            f"<td class=pt-num><b>{p['effective_score']:.1f}</b></td>"
            f"<td class=pt-num>{_fmt_inr(p['entry'])}</td>"
            f"<td class=pt-num>{_fmt_inr(p['current_price'])}</td>"
            + day_chg_cell
            + day_pnl_cell
            + f"<td class=pt-num>{_fmt_qty(p['qty'], bool(p.get('whole_shares')))}</td>"
            f"<td class=pt-num>{_fmt_eur(p['invested_eur'])}<br><span class=note>MV {_fmt_eur(mv_eur)} · {_fmt_inr(p['invested_inr'], compact=True)}</span></td>"
            f"<td class='pt-num {pnl_c}'><b>{_fmt_eur(p['pnl_eur'], True)}</b><br>{_fmt_inr(p['pnl_inr'], signed=True, compact=True)} ({p['pnl_pct']:+.2f}%)</td>"
            f"<td class=pt-num>{_fmt_inr(p['stop'])}<br><span class=note>{p['to_stop_pct']:+.1f}% · {e(p.get('stop_source') or '')}</span></td>"
            f"<td class=pt-num>{_fmt_inr(p['target'])}<br><span class=note>{p['to_target_pct']:+.1f}% · {e(p.get('target_source') or '')}</span></td>"
            f"<td class=pt-rat><div class=pt-pills>{pills}</div>{details}</td>"
            "</tr>"
        )
    return (
        "<div class=tw><table class=dt id=pi-pt-pos-table>"
        "<tr><th class=stk>Ticker</th><th>#</th><th>Sector / Asset</th><th>Entry Date</th><th>Base Score</th><th>Div Penalty</th>"
        "<th>Eff Score</th><th>Locked Entry ₹</th><th>Current ₹</th><th>Day Chg / sh</th><th>Today's P&amp;L</th><th>Qty</th><th>Cost / MV (€ / ₹)</th>"
        "<th>Open P&amp;L</th><th>Stop ₹</th><th>Target ₹</th><th>Confirming Tabs &amp; Rationale</th></tr>"
        + "".join(rows_html)
        + "</table></div>"
    )


def _render_closed_trades_table(closed_trades: list[dict[str, Any]]) -> str:
    if not closed_trades:
        return (
            "<p class=note>No closed trades yet — open positions lock their entry date, INR entry price, "
            "and EUR/INR FX, track mark-to-market Open P&amp;L on every run, and exit automatically on "
            "stop-loss, target hit, or Avoid / Bad-news rules.</p>"
        )
    rows_html = []
    for t in closed_trades:
        pnl_c = PTV._pnl_cls(t["realized_pnl_eur"])
        rows_html.append(
            "<tr>"
            f"<td class='stk pt-tk'><a class=tk href=\"{e(t.get('tv_url') or '')}\" target=_blank rel=noopener>{e(t['ticker'])}</a>"
            f"<br><span class=note>{e(t.get('name') or t['ticker'])}</span></td>"
            f"<td><b>{e(t.get('sector') or '–')}</b><br>{PTV._asset_pill(t.get('asset_class', 'Equity'))}</td>"
            f"<td class=pt-num>{e(t['entry_date'])} → {e(t['exit_date'])}<br><span class=note>{int(t.get('days_held', 0))}d held</span></td>"
            f"<td class=pt-num>{_fmt_inr(t['entry_price'])} → {_fmt_inr(t['exit_price'])}</td>"
            f"<td class=pt-num>{_fmt_qty(float(t['shares']), bool(t.get('whole_shares', True)))}</td>"
            f"<td class=pt-num>{_fmt_eur(t['cost_eur'])} → {_fmt_eur(t['proceeds_eur'])}</td>"
            f"<td class='pt-num {pnl_c}'><b>{_fmt_eur(t['realized_pnl_eur'], True)}</b><br>{_fmt_inr(t.get('realized_pnl_inr', 0.0), signed=True, compact=True)} ({t['realized_pnl_pct']:+.2f}%)</td>"
            f"<td class=pt-why>{e(t.get('exit_reason') or '')}</td>"
            "</tr>"
        )
    return (
        "<div class=tw><table class=dt id=pi-pt-hist-table>"
        "<tr><th class=stk>Ticker</th><th>Sector / Asset</th><th>Entry → Exit</th>"
        "<th>Entry → Exit ₹</th><th>Qty</th><th>Cost → Proceeds €</th>"
        "<th>Realized P&amp;L</th><th>Exit Reason</th></tr>"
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
    "var snap={};['pi-pt-cards','pi-pt-sec-wrap','pi-pt-pos-wrap','pi-pt-skip-wrap','pi-pt-ts'].forEach(function(id){var n=document.getElementById(id);if(n)snap[id]=n.innerHTML;});"
    "function esc(s){return String(s==null?'':s).replace(/&/g,'&amp;').replace(/</g,'&lt;').replace(/>/g,'&gt;').replace(/\"/g,'&quot;');}"
    "function eur(v,sgn){var n=Number(v||0);return '€'+(sgn&&n>=0?'+':'')+n.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});}"
    "function inr(v,sgn,cmp){if(v==null)return '–';var n=Number(v),s=sgn&&n>=0?'+':(n<0?'-':''),a=Math.abs(n);"
    "if(cmp){if(a>=1e7)return s+'₹'+(a/1e7).toFixed(2)+' Cr';if(a>=1e5)return s+'₹'+(a/1e5).toFixed(2)+' L';}"
    "return s+'₹'+a.toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});}"
    "function pcls(v){return v>0.005?'pt-up':(v<-0.005?'pt-dn':'pt-nt');}"
    "function apill(a){return a==='Metals'?'<span class=\"pt-pill metals\">Metals</span>':(a==='Crypto'?'<span class=\"pt-pill crypto\">Crypto</span>':'<span class=pt-pill>Equity</span>');}"
    "function nowHel(){try{return new Date().toLocaleString('en-GB',{timeZone:'Europe/Helsinki',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',second:'2-digit'})+' Helsinki';}catch(x){return new Date().toISOString();}}"
    "function restorePersisted(){"
    "Object.keys(snap).forEach(function(id){var n=document.getElementById(id);if(n)n.innerHTML=snap[id];});"
    "var wi=document.getElementById('pi-pt-whatif');if(wi)wi.style.display='none';"
    "if(window.StockDeskTables&&window.StockDeskTables.enhance)window.StockDeskTables.enhance(document.getElementById('pi_pt')||document);"
    "}"
    "function runWhatIf(minConf,maxPos,penStep){"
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
    "var hasM=rem.some(function(x){return x.asset_class==='Metals';}),hasC=rem.some(function(x){return x.asset_class==='Crypto';});"
    "var needM=(mPick===0)&&hasM,needC=(cPick===0)&&hasC,resSlots=(needM?1:0)+(needC?1:0);"
    "var nextRem=[],elig=[];"
    "for(var i=0;i<rem.length;i++){"
    "var c=rem[i],sec=c.sector||'Other',sUsed=secInv[sec]||0,sRoom=Math.round((maxSecEur-sUsed)*100)/100,cRoom=Math.round((budget-invTot)*100)/100;"
    "var alloc=Math.min(maxPosEur,sRoom,cRoom);"
    "if(alloc<50){skip.push({ticker:c.ticker,name:c.name,sector:sec,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:sRoom<50?'Sector cap reached ('+sec+')':'Budget fully deployed'});continue;}"
    "var aInr=alloc*eurInr;"
    "if(c.asset_class==='Equity'&&Math.floor(aInr/c.entry)<1){skip.push({ticker:c.ticker,name:c.name,sector:sec,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:'Share price exceeds 5% cap'});continue;}"
    "nextRem.push(c);"
    "if(resSlots>=slotsLeft&&!((needM&&c.asset_class==='Metals')||(needC&&c.asset_class==='Crypto')))continue;"
    "var pen=-penStep*(secCnt[sec]||0),eff=Math.round((c.score+pen)*100)/100;"
    "elig.push({eff:eff,base:c.score,pen:pen,c:c});"
    "}"
    "if(!elig.length){rem=nextRem;break;}"
    "elig.sort(function(a,b){return (b.eff-a.eff)||(b.base-a.base)||(a.c.ticker<b.c.ticker?-1:1);});"
    "var pk=elig[0],c=pk.c,sec=c.sector||'Other';"
    "rem=nextRem.filter(function(x){return x.ticker!==c.ticker;});"
    "var sRoom=Math.round((maxSecEur-(secInv[sec]||0))*100)/100,cRoom=Math.round((budget-invTot)*100)/100,alloc=Math.min(maxPosEur,sRoom,cRoom),aInr=alloc*eurInr;"
    "var qty=c.asset_class==='Equity'?Math.floor(aInr/c.entry):Math.floor((aInr/c.entry)*1000)/1000;"
    "var invI=Math.round(qty*c.entry*100)/100,invE=Math.round((invI/eurInr)*100)/100;"
    "var mvI=Math.round(qty*c.current_price*100)/100,mvE=Math.round((mvI/eurInr)*100)/100;"
    "var pnlI=Math.round((mvI-invI)*100)/100,pnlE=Math.round((mvE-invE)*100)/100;"
    "var pnlP=c.entry>0?Math.round(((c.current_price-c.entry)/c.entry)*10000)/100:0;"
    "var tsP=(c.stop&&c.current_price>0)?Math.round(((c.stop-c.current_price)/c.current_price)*1000)/10:0;"
    "var ttP=(c.target&&c.current_price>0)?Math.round(((c.target-c.current_price)/c.current_price)*1000)/10:0;"
    "secCnt[sec]=(secCnt[sec]||0)+1;secInv[sec]=Math.round(((secInv[sec]||0)+invE)*100)/100;secInvInr[sec]=Math.round(((secInvInr[sec]||0)+invI)*100)/100;"
    "invTot=Math.round((invTot+invE)*100)/100;invInrTot=Math.round((invInrTot+invI)*100)/100;"
    "valTot=Math.round((valTot+mvE)*100)/100;valInrTot=Math.round((valInrTot+mvI)*100)/100;"
    "if(c.asset_class==='Metals')mPick++;else if(c.asset_class==='Crypto')cPick++;"
    "pos.push({rank:pos.length+1,ticker:c.ticker,name:c.name,asset_class:c.asset_class,sector:sec,tv_url:c.tv_url,base_score:c.score,div_penalty:pk.pen,effective_score:pk.eff,confluence_count:c.confluence_count,tabs:c.tabs,signals:c.signals,warnings:c.warnings,entry:c.entry,current_price:c.current_price,qty:qty,whole:c.asset_class==='Equity',invested_eur:invE,invested_inr:invI,pnl_eur:pnlE,pnl_inr:pnlI,pnl_pct:pnlP,stop:c.stop,stop_source:c.stop_source,to_stop_pct:tsP,target:c.target,target_source:c.target_source,to_target_pct:ttP});"
    "}"
    "for(var i=0;i<rem.length;i++){var c=rem[i];skip.push({ticker:c.ticker,name:c.name,sector:c.sector,tv_url:c.tv_url,score:c.score,confluence_count:c.confluence_count,tabs:c.tabs,current_price:c.current_price,dont_chase_above:c.dont_chase_above,reason:'Outside top '+maxPos+' after diversification re-ranking'});}"
    "var cashE=Math.round((budget-invTot)*100)/100,cashI=Math.round((budgetInr-invInrTot)*100)/100;"
    "var opE=Math.round((valTot-invTot)*100)/100,opI=Math.round((valInrTot-invInrTot)*100)/100;"
    "var opP=invTot>0?Math.round((opE/invTot)*10000)/100:0;"
    "var eqE=Math.round((cashE+valTot)*100)/100,eqI=Math.round((cashI+valInrTot)*100)/100;"
    "var invP=budget>0?Math.round((invTot/budget)*1000)/10:0;"
    "var secs=Object.keys(secCnt).sort(function(a,b){return (secInv[b]-secInv[a])||(a<b?-1:1);});"
    "var wi=document.getElementById('pi-pt-whatif');if(wi)wi.style.display='block';"
    "var cards=document.getElementById('pi-pt-cards');"
    "if(cards){cards.innerHTML="
    "'<div class=pt-card><div class=k>What-If Equity</div><div class=v>'+eur(eqE)+'</div><div class=s>'+inr(eqI,false,true)+' · local preview</div></div>'"
    "+'<div class=pt-card><div class=k>Open P&amp;L</div><div class=\"v '+pcls(opE)+'\">'+eur(opE,true)+'</div><div class=\"s '+pcls(opE)+'\">'+inr(opI,true,true)+' ('+(opP>=0?'+':'')+opP.toFixed(2)+'%)</div></div>'"
    "+'<div class=pt-card><div class=k>Invested Capital</div><div class=v>'+eur(invTot)+'</div><div class=s>'+inr(invInrTot,false,true)+' · '+invP.toFixed(1)+'% ('+pos.length+'/'+maxPos+' pos)</div></div>'"
    "+'<div class=pt-card><div class=k>Available Cash</div><div class=v>'+eur(cashE)+'</div><div class=s>'+inr(cashI,false,true)+' @ €1 = ₹'+eurInr.toFixed(2)+'</div></div>'"
    "+'<div class=pt-card><div class=k>Diversification</div><div class=v>'+secs.length+' sectors</div><div class=s>'+mPick+' Metals · '+cPick+' Crypto · ≤'+cfg.max_sector_pct+'% cap</div></div>';}"
    "var sw=document.getElementById('pi-pt-sec-wrap');"
    "if(sw){var sr='';for(var j=0;j<secs.length;j++){var sc=secs[j],sp=budget>0?Math.round((secInv[sc]/budget)*1000)/10:0,fl=Math.min(100,(sp/cfg.max_sector_pct)*100);"
    "sr+='<tr><td><b>'+esc(sc)+'</b></td><td class=pt-num>'+secCnt[sc]+'</td><td class=pt-num>'+eur(secInv[sc])+'<br><span class=note>'+inr(secInvInr[sc],false,true)+'</span></td><td class=pt-num><b>'+sp.toFixed(1)+'%</b> <span class=pt-bar-bg><span class=\"pt-bar-fg'+(sp>cfg.max_sector_pct+0.01?' over':'')+'\" style=\"width:'+fl.toFixed(1)+'%\"></span></span></td><td class=pt-num>≤'+cfg.max_sector_pct+'% ('+eur(maxSecEur)+' / '+inr(maxSecInr,false,true)+')</td></tr>';}"
    "sw.innerHTML=sr?'<div class=tw><table class=dt><tr><th>Sector</th><th>Positions</th><th>Invested (€ / ₹)</th><th>% of Budget (≤25% Cap)</th><th>Sector Cap</th></tr>'+sr+'</table></div>':'<p class=note>No active sectors.</p>';}"
    "var pw=document.getElementById('pi-pt-pos-wrap');"
    "if(pw){var pr='';for(var j=0;j<pos.length;j++){var p=pos[j],pl='',sg='',wr='';"
    "for(var k=0;k<p.tabs.length;k++)pl+='<span class=pt-pill>'+esc(p.tabs[k])+'</span>';"
    "for(var k=0;k<p.signals.length;k++)sg+='<li>'+esc(p.signals[k])+'</li>';"
    "for(var k=0;k<p.warnings.length;k++)wr+='<li class=pt-dn>'+esc(p.warnings[k])+'</li>';"
    "var qs=p.whole?Math.round(p.qty).toLocaleString('en-US'):p.qty.toFixed(3);"
    "pr+='<tr><td class=\"stk pt-tk\"><a class=tk href=\"'+esc(p.tv_url)+'\" target=_blank rel=noopener>'+esc(p.ticker)+'</a><br><span class=note>'+esc(p.name)+'</span></td><td class=pt-num><b>'+p.rank+'</b></td><td><b>'+esc(p.sector)+'</b><br>'+apill(p.asset_class)+'</td><td class=pt-num>What-If<br><span class=note>preview</span></td><td class=pt-num>'+p.base_score.toFixed(1)+'<br><span class=note>'+p.confluence_count+' tabs</span></td><td class=\"pt-num '+(p.div_penalty<0?'pt-dn':'pt-nt')+'\">'+(p.div_penalty?(p.div_penalty>0?'+':'')+p.div_penalty.toFixed(0):'0')+'</td><td class=pt-num><b>'+p.effective_score.toFixed(1)+'</b></td><td class=pt-num>'+inr(p.entry)+'</td><td class=pt-num>'+inr(p.current_price)+'</td><td class=pt-num>'+qs+'</td><td class=pt-num>'+eur(p.invested_eur)+'<br><span class=note>'+inr(p.invested_inr,false,true)+'</span></td><td class=\"pt-num '+pcls(p.pnl_eur)+'\"><b>'+eur(p.pnl_eur,true)+'</b><br>'+inr(p.pnl_inr,true,true)+' ('+(p.pnl_pct>=0?'+':'')+p.pnl_pct.toFixed(2)+'%)</td><td class=pt-num>'+inr(p.stop)+'<br><span class=note>'+(p.to_stop_pct>=0?'+':'')+p.to_stop_pct.toFixed(1)+'% · '+esc(p.stop_source)+'</span></td><td class=pt-num>'+inr(p.target)+'<br><span class=note>'+(p.to_target_pct>=0?'+':'')+p.to_target_pct.toFixed(1)+'% · '+esc(p.target_source)+'</span></td><td class=pt-rat><div class=pt-pills>'+pl+'</div><details><summary>Why ('+p.signals.length+' signals)</summary><ul>'+sg+wr+'</ul></details></td></tr>';}"
    "pw.innerHTML=pr?'<div class=tw><table class=dt id=pi-pt-pos-table><tr><th class=stk>Ticker</th><th>#</th><th>Sector / Asset</th><th>Entry Date</th><th>Base Score</th><th>Div Penalty</th><th>Eff Score</th><th>Entry ₹</th><th>Current ₹</th><th>Qty</th><th>Invested € / ₹</th><th>Open P&amp;L</th><th>Stop ₹</th><th>Target ₹</th><th>Confirming Tabs &amp; Rationale</th></tr>'+pr+'</table></div>':'<p class=note>No simulated positions qualify under the current filters.</p>';}"
    "var kw=document.getElementById('pi-pt-skip-wrap');"
    "if(kw){var sh='';for(var j=0;j<Math.min(25,skip.length);j++){var s=skip[j],pl='';for(var k=0;k<s.tabs.length;k++)pl+='<span class=pt-pill>'+esc(s.tabs[k])+'</span>';"
    "sh+='<tr><td class=\"stk pt-tk\"><a class=tk href=\"'+esc(s.tv_url)+'\" target=_blank rel=noopener>'+esc(s.ticker)+'</a><br><span class=note>'+esc(s.name)+'</span></td><td class=pt-sec-col>'+esc(s.sector||'–')+'</td><td class=pt-num>'+s.score.toFixed(1)+'</td><td class=pt-num>'+s.confluence_count+'</td><td class=pt-num>'+inr(s.current_price)+'</td><td class=pt-num>'+inr(s.dont_chase_above)+'</td><td class=pt-tabs-col><div class=pt-pills>'+pl+'</div></td><td class=pt-why>'+esc(s.reason)+'</td></tr>';}"
    "kw.innerHTML=sh?'<div class=tw><table class=dt id=pi-pt-skip-table><tr><th class=stk>Ticker</th><th>Sector</th><th>Base Score</th><th>Tabs</th><th>Current ₹</th><th>Don\\'t chase ₹</th><th>Triggering Tabs</th><th>Why Skipped / Watchlist</th></tr>'+sh+'</table></div>':'<p class=note>None.</p>';}"
    "var ts=document.getElementById('pi-pt-ts');if(ts)ts.textContent='What-If preview: '+nowHel()+' (local only · persisted ledger unchanged)';"
    "if(window.StockDeskTables&&window.StockDeskTables.enhance)window.StockDeskTables.enhance(document.getElementById('pi_pt')||document);"
    "}"
    "var mcEl=document.getElementById('pi-pt-min-conf'),mpEl=document.getElementById('pi-pt-max-pos'),spEl=document.getElementById('pi-pt-sec-pen'),rfEl=document.getElementById('pi-pt-run'),rsEl=document.getElementById('pi-pt-reset');"
    "function go(){runWhatIf(parseInt(mcEl?mcEl.value:'2',10)||2,parseInt(mpEl?mpEl.value:'14',10)||14,parseFloat(spEl?spEl.value:'10')||10);}"
    "if(rfEl)rfEl.addEventListener('click',go);"
    "if(rsEl)rsEl.addEventListener('click',function(){if(mcEl)mcEl.value='2';if(mpEl)mpEl.value='14';if(spEl)spEl.value='10';restorePersisted();});"
    "if(mcEl)mcEl.addEventListener('change',go);"
    "if(mpEl)mpEl.addEventListener('change',go);"
    "if(spEl)spEl.addEventListener('change',go);"
    "var lv=document.getElementById('pi-pt-live-rf');if(lv){if(!document.getElementById('rf'))lv.style.display='none';else lv.addEventListener('click',function(){var b=document.getElementById('rf');if(b)b.click();});}"
    "})();</" + "script>"
)


def render(result: dict[str, Any] | None) -> str:
    """Render the complete India Dragon Portfolio Paper Trade tab HTML (display only, owner dashboard)."""
    if not result:
        return "<p class=note>No India paper-trading data available yet.</p>"
    summary = result["summary"]
    macro = result["macro"]
    sector_breakdown = result.get("sector_breakdown") or []
    positions = result["positions"]
    closed_trades = result.get("closed_trades") or []
    skipped = result["skipped"]
    candidates = result.get("candidates") or []

    payload = {
        "config": {
            "starting_budget_eur": summary["starting_budget_eur"],
            "max_position_pct": summary["max_position_pct"],
            "max_sector_pct": summary["max_sector_pct"],
            "max_positions": summary["max_positions"],
            "sector_penalty_step": summary["sector_penalty_step"],
            "min_confluence": summary["min_confluence"],
            "eur_inr": summary["eur_inr"],
            "usd_inr": summary["usd_inr"],
            "fx_source": summary["fx_source"],
        },
        "candidates": [
            {
                "ticker": c["ticker"],
                "name": c["name"],
                "sector": c["sector"],
                "asset_class": c["asset_class"],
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
        PTV.CSS
        + "<div class=pt-wrap>"
        + "<h2>India Paper Trade — Dragon Portfolio (NSE + Metals + Crypto, €100k in ₹)</h2>"
        + "<div class=pt-banner><b>Display-only simulated India paper portfolio (persisted ledger) · no real orders.</b> "
        + f"Runs the Dragon Portfolio rules on the same <b>€100,000</b> budget (<b>{_fmt_inr(summary['starting_budget_inr'], compact=True)}</b> at live €1 = ₹{summary['eur_inr']:.2f}), "
        + "with locked entry dates, INR entry prices, and EUR/INR FX across runs. Open P&amp;L marks to live NSE/Metals/Crypto prices &amp; FX on every run; "
        + "stop-loss, target hit, and Fundamentals Avoid / Bad-news rules close positions automatically, record Realized P&amp;L, and redeploy cash. "
        + "Whole NSE shares for equities, hard <b>≤5% (€5,000) position</b> and <b>≤25% (€25,000) sector</b> caps. "
        + "Does not alter live trading rules, portfolio.yml, or trades.yml.</div>"
        + "<div class=pt-whatif id=pi-pt-whatif><b>Local What-If Preview:</b> Showing a fresh browser-side parameter simulation. Your persisted India paper ledger and P&amp;L are unchanged — click <b>Reset to Persisted</b> to return to the live persisted portfolio.</div>"
        + "<div class=pt-ctl>"
        + "<button type=button id=pi-pt-run>Preview What-If</button>"
        + "<label>Positions: <select id=pi-pt-max-pos>"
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
        + "<button type=button class=sec id=pi-pt-reset>Reset to Persisted</button>"
        + "<button type=button class=sec id=pi-pt-live-rf title='Trigger live Stock Desk workflow refresh'>Refresh live desk data</button>"
        + f"<span class=pt-ts id=pi-pt-ts>Persisted ledger updated: {e(summary['evaluated_at'])}</span>"
        + "</div>"
        + _render_cards(summary)
        + _render_macro(macro)
        + "<h3>Sector Breakdown (Hard ≤25% Cap per Sector)</h3>"
        + f"<div id=pi-pt-sec-wrap>{_render_sector_breakdown(sector_breakdown)}</div>"
        + "<h3>Persisted Open Positions (Mark-to-Market)</h3>"
        + f"<div id=pi-pt-pos-wrap>{_render_positions_table(positions)}</div>"
        + "<h3>Closed Trades / Trade History</h3>"
        + f"<div id=pi-pt-hist-wrap>{_render_closed_trades_table(closed_trades)}</div>"
        + "<h3>Top Skipped / Watchlist Candidates</h3>"
        + "<div class=note>Candidates excluded by the don't-chase-above cap, 25% sector cap, Fundamentals Avoid, Bad news, share-price cap, or target position count.</div>"
        + f"<div id=pi-pt-skip-wrap>{_render_skipped_table(skipped)}</div>"
        + "<div class='note pt-foot'>Simulated India paper-trading portfolio (display only — no real orders placed; live trading rules, portfolio.yml, and trades.yml are unchanged). General guidance only, not personalised investment advice.</div>"
        + f"<script type=application/json id=pi-pt-data>{json_blob}</" + "script>"
        + JS
        + "</div>"
    )
