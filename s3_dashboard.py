import json, html, os
from common import log, ROOT, label, name
R=json.load(open(f"{ROOT}/results.json")); A=json.load(open(f"{ROOT}/alerts.json")); N=json.load(open(f"{ROOT}/news.json")) if os.path.exists(f"{ROOT}/news.json") else {'items':{}}
NE=json.load(open(f"{ROOT}/data/edgar.json")) if os.path.exists(f"{ROOT}/data/edgar.json") else {}
DL=json.load(open(f"{ROOT}/data/download.json")); hb=json.load(open(f"{ROOT}/data/heartbeat.json"))
e=html.escape; L=R['light']; col={'GREEN':'#1a7f37','YELLOW':'#b8860b','RED':'#c62828'}[L['today']]
def table(rows,cols,hdr=None):
    h="".join(f"<th>{e(c if not hdr else hdr[i])}</th>" for i,c in enumerate(cols))
    fmt=lambda c,v: label(v) if c in ('ticker','index') else v
    b="".join("<tr>"+"".join(f"<td>{e(str(fmt(c,r.get(c)))) if r.get(c) is not None else '–'}</td>" for c in cols)+"</tr>" for r in rows)
    return f"<div class=tw><table><tr>{h}</tr>{b}</table></div>"
fx=R['fx']; bt=R['backtest']
btrows=[{'strategy':k,**v} for k,v in bt.items() if isinstance(v,dict)]
hold=[{**{x:v.get(x) for x in ['ticker','shares','cost_usd','close','pnl_pct','pnl_usd','value_usd','value_eur','value_inr','stop','to_stop_pct','target','to_target_pct','stop_mode','status','earnings']},'phase':(v.get('cycle') or {}).get('phase')} for k,v in R['holdings'].items()]
PT=R['portfolio_total']; fxn=" ".join(v['fx_note'] for v in R['holdings'].values() if v.get('fx_note'))
watch=list(R.get('watchlist',{}).values())
edg="".join(f"<li><a href='{e(i['url'])}'>{e(label(t))} {e(i['form'])}: {e(i['title'])}</a> <span class=src>SEC EDGAR · {e(i['date'])}</span> <span class='tag ok'>verified</span></li>" for t,lst in NE.get('items',{}).items() for i in lst)
cyc=[{'ticker':k,**v} for k,v in R['cycles'].items()]
reg=[]
for k in ['SPY','QQQ']:
    for b in R['regimes'][k]['bears']: reg.append({'index':k,**b})
news=""
for t,v in N['items'].items():
    li="".join(f"<li><a href='{e(n['url'])}'>{e(n['title'])}</a> <span class=src>{e(n['source'])} · {e(n['date'])}</span> <span class='tag {'ok' if n['tag']=='verified' else 'no'}'>{e(n['tag'])}</span></li>" for n in v['news'])
    news+=f"<h3>{e(label(t))}</h3><p><b>Bull:</b> {e(v['bull'])}<br><b>Bear:</b> {e(v['bear'])}</p><ul>{li}</ul>"
mo={int(k):v for k,v in R['seasonality']['SPY'].items()}; dec=mo[12]
alerts_html="".join(f"<li>{e(a['msg'])} <span class=src>({e(a['priority'])})</span></li>" for a in A['items'])
acct_note=f"<div class=note>Account $20,000 · risk $200/trade · max $4,000/position · ECB {e(str(fx['ecb_date']))}: $1 = €{fx['USD_EUR']} = ₹{fx['USD_INR']}</div>"
hold_html=f"<h2>Your holdings</h2>{table(hold,list(hold[0].keys()))}<div class=note>Total value ${PT['value_usd']:,} (€{PT['value_eur']:,}, ₹{PT['value_inr']:,}); P&L ${PT['pnl_usd']:,}; {PT['invested_pct_of_account']}% of the $20k account. {e(fxn)}. Rules from portfolio.yml: swing holdings stop −7.5%, target +15%, break-even after +7%, trailing 10% below high once past target; long-term holdings alert on a 200-day cross.</div>"
alerts_block=f"<h2>Alerts this run</h2><div class=note>Merged message: {e(A.get('merged_message') or 'nothing to send')} · quiet hours: {A['quiet_hours_now']} · sent only by CI when NTFY_TOPIC is set</div><ul>{alerts_html}</ul>"
_H=set(R['holdings'])
edg_g="".join(f"<li><a href='{e(i['url'])}'>{e(label(t))} {e(i['form'])}: {e(i['title'])}</a> <span class=src>SEC EDGAR · {e(i['date'])}</span> <span class='tag ok'>verified</span></li>" for t,lst in NE.get('items',{}).items() if t not in _H for i in lst)
news_g=""
for t,v in N['items'].items():
    if t in _H: continue
    li="".join(f"<li><a href='{e(n['url'])}'>{e(n['title'])}</a> <span class=src>{e(n['source'])} · {e(n['date'])}</span> <span class='tag {'ok' if n['tag']=='verified' else 'no'}'>{e(n['tag'])}</span></li>" for n in v['news'])
    news_g+=f"<h3>{e(label(t))}</h3><p><b>Bull:</b> {e(v['bull'])}<br><b>Bear:</b> {e(v['bear'])}</p><ul>{li}</ul>"
import yaml as _y
_P=_y.safe_load(open(f"{ROOT}/portfolio.yml")); RU_stop=_P['rules']['stop_pct']; RU_tgt=_P['rules']['target_pct']
TAGC={'supports':'ok','against':'no','neutral':'nt'}
def news_for(t):
    li=[]
    for n in N.get('items',{}).get(t,{}).get('news',[]):
        if n.get('tag')=='verified': li.append(f"<li><a href='{e(n['url'])}'>{e(n['title'])}</a> <span class=src>{e(n['source'])} · {e(n['date'])}</span></li>")
    for i in NE.get('items',{}).get(t,[]):
        li.append(f"<li><a href='{e(i['url'])}'>{e(i['form'])}: {e(i['title'])}</a> <span class=src>SEC EDGAR · {e(i['date'])}</span></li>")
    return "<ul>"+"".join(li)+"</ul>" if li else "<p class=note>No verified news found.</p>"
def trk(s_,what):
    if not s_: return ''
    if not s_.get('enough'): return f"<li>{e(what)}: not enough history ({s_.get('n',0)} past signals since {e(str(s_.get('since')))})</li>"
    return f"<li>{e(what)} (since {e(str(s_['since']))}): {s_['n']} signals, win rate {s_['win_rate_pct']}%, avg return {s_['avg_return_pct']:+.1f}%, worst drawdown in a trade {s_['worst_drawdown_pct']}%, median hold {s_['median_hold_days']} trading days</li>"
def card(t):
    w=R.get('why',{}).get(t)
    if not w: return ''
    rows=""
    cd=w.get('conditions')
    if cd:
        for sec,title in (('trend','Trend template'),('pullback','Pullback entry (v3)')):
            rows+=f"<tr><th colspan=3>{title}</th></tr>"+"".join(f"<tr><td>{e(x['name'])}</td><td>{e(str(x['value'])) if x['value'] is not None else 'n/a'}</td><td class={'ok' if x['pass'] else ('no' if x['pass'] is False else 'nt')}>{'pass' if x['pass'] else ('fail' if x['pass'] is False else 'n/a')}</td></tr>" for x in cd[sec])
        rows+="".join(f"<tr><td>{e(x['name'])}</td><td colspan=2>{e(str(x['value'])) if x['value'] is not None else 'n/a'}</td></tr>" for x in cd['info'])
    hold=""
    if w.get('holding'):
        h=w['holding']
        if h['rule']=='long_term_200dma': hold=f"<p><b>Rule:</b> long-term, alert only when the close crosses the 200-day MA. Close {h['close']}, 200-day {h['stop']:.2f} ({h['to_stop_pct']:+.1f}%). {e(h['status'])}.</p>"
        else: hold=f"<p><b>Rule:</b> swing. Cost {h['cost_usd']}, close {h['close']} ({h['pnl_pct']:+.1f}%), stop {h['stop']} ({h['to_stop_pct']:+.1f}%, {e(h['stop_mode'])}), target {h['target']}. Status: {e(h['status'])}.</p>"
    tr="<ul>"+trk(w['track_ticker'],f"v3 setup on {label(t)}")+trk(w['track_universe'],"v3 setup across the universe")
    if w.get('track_rule'):
        r=w['track_rule']
        tr+=(f"<li>Closes below the 200-day on {e(label(t))} (since {r['since']}): {r['n']} crosses, median {r['median_days_below']} trading days below, 60 days later avg {r['avg_60d_return_pct']:+.1f}% and positive {r['pct_60d_positive']:.0f}% of the time</li>" if r.get('enough') else f"<li>200-day crosses: not enough history ({r['n']})</li>")
    tr+="</ul>"
    ctx="<ul>"+"".join(f"<li>{e(x['factor'])} <span class='tag {TAGC[x['tag']]}'>{x['tag']}</span></li>" for x in w['context'])+"</ul>"
    return f"""<details class=why><summary>Why: {e(label(t))}</summary>
<h4>1. Rule</h4>{hold}{('<div class=tw><table>'+rows+'</table></div>') if rows else ''}
<h4>2. Track record</h4>{tr}<p class=note>Simulated from daily closes with the v3 exits (stop {e(str(RU_stop))}%, target +{e(str(RU_tgt))}%, break-even, time stop); current index members only, so results are flattered.</p>
<h4>3. Context</h4>{ctx}
<h4>4. News</h4>{news_for(t)}
<p><b>{e(w['summary'])}</b> Guidance only, not advice.</p></details>"""
def build(guest):
    HOLD=set(R["holdings"]) if guest else set()
    setups_=[r for r in R["setups"] if r["ticker"] not in HOLD]
    watch_=[w for w in watch if w["ticker"] not in HOLD]
    sig_cards="".join(card(r["ticker"]) for r in setups_)
    watch_cards="".join(card(w["ticker"]) for w in watch_)
    hold_cards="" if guest else "".join(card(t) for t in R["holdings"])
    cyc_=[c for c in cyc if c["ticker"] not in HOLD]
    news_=news_g if guest else news
    edg_=edg_g if guest else edg
    setup_cols=["ticker","sector","entry","stop","target","factor","earnings","status"] if guest else ["ticker","sector","entry","stop","target","shares","usd","eur","inr","risk_usd","factor","earnings","status"]
    watch_cols=["ticker","close","valid_entry","blocked_by","entry","stop","target","factor","rsi","earnings","phase"] if guest else ["ticker","close","valid_entry","blocked_by","entry","stop","target","shares","usd","factor","rsi","earnings","phase"]
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<meta name=apple-mobile-web-app-capable content=yes><title>Stock desk{" (guest)" if guest else ""}</title><style>
body{{font:15px/1.45 -apple-system,system-ui,sans-serif;margin:0;padding:12px;max-width:900px;margin:auto;color:#222;background:#fafafa}}
.light{{background:{col};color:#fff;border-radius:12px;padding:14px;margin:8px 0}} .light b{{font-size:26px}}
h2{{margin:22px 0 6px;font-size:18px;border-bottom:1px solid #ddd}} img{{width:100%;height:auto;border:1px solid #eee;border-radius:8px;background:#fff}}
.tw{{overflow-x:auto}} table{{border-collapse:collapse;font-size:13px;width:100%;background:#fff}} td,th{{border:1px solid #e3e3e3;padding:4px 6px;white-space:nowrap;text-align:left}} th{{background:#f0f0f0}}
.src{{color:#777;font-size:12px}} .tag{{font-size:11px;padding:1px 5px;border-radius:6px}} .ok{{background:#d7f5dd}} .no{{background:#fde2e1}} .note{{color:#555;font-size:13px}} details.why{{background:#fff;border:1px solid #e3e3e3;border-radius:10px;margin:6px 0;padding:6px 10px}} details.why summary{{cursor:pointer;font-weight:600;padding:4px 0}} details.why h4{{margin:10px 0 4px;font-size:14px}} td.ok{{background:#d7f5dd}} td.no{{background:#fde2e1}} td.nt,.nt{{background:#eee}} details.why ul{{padding-left:18px;margin:4px 0}}
</style></head><body>
<h1 style="font-size:20px">Stock desk{" · guest view" if guest else ""}</h1>
<div class=note>Run {e(R['run_at'])} · price data to US close {e(R['data_date'])} (≈ {e(R['data_date'])} 23:00 Helsinki) · last heartbeat {e(hb['last_run'])} · general guidance only, no orders</div>
<div class=light><b>{L['today']}</b> — {e(label('QQQ'))} {L['QQQ']} vs 50-day {L['QQQ_sma50']} (20-day {L['QQQ_sma20']}); {e(label('SPY'))} {L['SPY']} vs 50-day {L['SPY_sma50']}; VIX {L['VIX']}.<br>
Verdict: {'<b>No new trades.</b> RED allows the dip slot only; setups below are watchlist only.' if L['today']=='RED' else ('<b>Up to 3 positions at half size.</b>' if L['today']=='YELLOW' else '<b>Up to 5 positions.</b>')}</div>
<img src=market.png alt="QQQ and SPY charts">
<h2>Setups that passed trend + pullback (watchlist under RED)</h2>
{'' if guest else acct_note}
{table(setups_,setup_cols)}{sig_cards}
{'' if guest else hold_html+hold_cards}
<h2>Watchlist</h2>{table(watch_,watch_cols)}{watch_cards}
{'' if guest else '<img src=holdings.png alt=holdings>'}
<h2>Verified news</h2>{news_}{('<h3>Latest SEC filings (8-K/10-Q/10-K)</h3><ul>'+edg_+'</ul>') if edg_ else ''}<div class=note>Kept only allow-listed sources (Reuters wires, SEC, company IR). Excluded: {e(', '.join(N.get('excluded_not_allowlisted',[])))}.</div>
<h2>Backtest, last 5 years ({e(bt['period'])})</h2><img src=backtest.png alt=backtest>
{table(btrows,['strategy','total_return_pct','cagr_pct','max_dd_pct','trades','win_rate_pct','avg_win_pct','avg_loss_pct'])}<div class=note>{e(bt['caveats'])}</div>
<h2>Cycles</h2><div class=note>{e(label('SPY'))} now {R['regimes']['SPY']['current']['from_peak_pct']}% from its peak, {e(label('QQQ'))} {R['regimes']['QQQ']['current']['from_peak_pct']}%. Average bear (≥20% drop) took {R['regimes']['SPY']['avg_bear_days']} days on SPY and {R['regimes']['QQQ']['avg_bear_days']} on QQQ. December: {e(label('SPY'))} average {dec['avg_pct']}%, up in {int(dec['pos_pct'])}% of years. 2026 is a midterm year (SPY average {R['election_cycle_SPY']['midterm']['avg_pct']}%), and pre-election years average {R['election_cycle_SPY']['pre-election']['avg_pct']}%.</div>
{table(reg,['index','peak','trough','depth_pct','down_days','recovered','recovery_days'])}
<h3>Seasonality: {e(label('SPY'))} vs {e(label('QQQ'))}</h3><img src=seasonality.png alt=seasonality>
{table(cyc_,['ticker','phase','days','median_regime_days','fft_days','history_since'],['ticker','phase','days in phase','median phase length','FFT cycle (trading days)','history since'])}
<div class=note>Phase is based on the 50/200-day cross. FFT peaks bunch near the 500-day band limit, which means a weak or no regular cycle. Treat it as one vote only.</div>
{'' if guest else alerts_block}
<h2>Run stats</h2><div class=note>Slot {e(A.get('slot',''))}. Prices updated for {DL['ok']} tickers ({DL.get('new_full_history',0)} full-history downloads), failed: {e(', '.join(DL['fail'])) or 'none'}. Shortlist {len(R.get('shortlist',[]))} (2+ signals agree). Analysis {R['runtime_s']}s.</div>
</body></html>"""
import shutil
open(f"{ROOT}/dashboard/index.html","w").write(build(False))
G=f"{ROOT}/dashboard/guest"; shutil.rmtree(G,ignore_errors=True); os.makedirs(G)
for f in ("market.png","backtest.png","seasonality.png"): shutil.copy(f"{ROOT}/dashboard/{f}",f"{G}/{f}")
gp=build(True)
import re as _re
leaks=[t for t in R['holdings'] if _re.search(rf'(?<![A-Za-z0-9]){_re.escape(t)}(?![A-Za-z0-9])',gp)]+[n for n in (name(t) for t in R['holdings']) if n and n.lower() in gp.lower()]
if leaks or 'your holdings' in gp.lower() or 'holdings.png' in gp.lower(): raise SystemExit(f"guest page leak check failed: {leaks}")
open(f"{G}/index.html","w").write(gp); log("dashboard written (full + guest), guest leak check passed")
