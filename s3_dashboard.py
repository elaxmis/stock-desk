"""Static mobile dashboard: dashboard/index.html (owner) and dashboard/guest/index.html (no holdings, share counts,
cost basis, P&L or sizes). Tabs: Swing, Long-term (owner only; the guest page shows no holding at all), Recovery (watch only, recovery.py; guest without held names), Most traded / Analyst upside / Breakout watch (screens_view.py, guest without held names), Backtest, Market. Guest page is leak-checked before writing."""
import json, html, os, shutil, yaml
import rules as RL
from common import log, ROOT, label, name, tlink, to_end, after, sector_code, sector_legend
import guest_view as GV
import recovery as RC
import india_view as IV
import analysts as AN
import screens_view as SV
import markets_view as MV
import dividends_view as DV
import fundamentals_view as FV, fundamentals as FN
import world_view as WV
import trending_view as TV
import screens as SC
import macro_view as MCV
import ipo_view as IPV
import catalyst_view as CRV
import paper_trade as PT, paper_trade_view as PTV
import india_paper_trade as IPT, india_paper_trade_view as IPTV
import paper_trade_public as PTP
import stock_funnel_paper as SFP, stock_funnel_view as SFV
import global_etfs as GE, global_etfs_view as GEV
import india_etfs as IE, india_etfs_view as IEV
import india as INM
import autoreload as AR
BUILD=AR.build_id()   # page build id; version.json beside each page lets an open tab reload itself (autoreload.py)
R=json.load(open(f"{ROOT}/results.json")); A=json.load(open(f"{ROOT}/alerts.json"))
NE=json.load(open(f"{ROOT}/data/edgar.json")) if os.path.exists(f"{ROOT}/data/edgar.json") else {}
DL=json.load(open(f"{ROOT}/data/download.json")) if os.path.exists(f"{ROOT}/data/download.json") else {'ok':0,'fail':[]}
RCV=json.load(open(f"{ROOT}/data/recovery.json")) if os.path.exists(f"{ROOT}/data/recovery.json") else None   # recovery.py (watch only)
AV=AN.load(ROOT)   # analyst consensus, display only (analysts.py)
FUN=FN.load(ROOT)   # fundamentals.py (weekly per name, display only)
DIV=json.load(open(f"{ROOT}/data/dividends.json")) if os.path.exists(f"{ROOT}/data/dividends.json") else {}   # dividends.py (weekly, display only)
if DIV:
    import exdiv as XD; DIV['_exdiv']=XD.load(ROOT)   # exdiv.py: upcoming ex-dates (daily)
try: UNI_US,UNI_IN=SC.us_universe(),SC.in_universe()
except Exception: UNI_US,UNI_IN=[],[]
WLD=json.load(open(f"{ROOT}/data/world.json")) if os.path.exists(f"{ROOT}/data/world.json") else {}   # world.py (daily, display only)
IPO=IPV.load()   # 2027 IPO calendar tab (static snapshot, display only)
CAT=CRV.load_merged()   # Catalyst radar tab (auto-refreshed earnings/indexes + curated snapshot, display only)
PAPER=PT.run_paper_strategy(PT.load_desk_data(ROOT), ledger_path=PT.default_ledger_path(ROOT))   # Paper Trade tab (persisted EUR 100k, display only)
FNL=SFV.load(ROOT); FNP=SFP.load(ROOT)   # Stock Funnel (committed snapshot) and Paper Trade (2) tabs, display only
PAPER_IN=IPT.run_india_paper_strategy(IPT.load_india_desk_data(ROOT), ledger_path=IPT.default_ledger_path(ROOT))   # India Paper Trade tab (persisted EUR 100k in INR, display only)
MAC=json.load(open(f"{ROOT}/data/macro_dates.json")) if os.path.exists(f"{ROOT}/data/macro_dates.json") else {}   # macro_dates.py (weekly, display only)
TRD=json.load(open(f"{ROOT}/data/trending.json")) if os.path.exists(f"{ROOT}/data/trending.json") else {}   # trending.py (daily, display only)
MKT=json.load(open(f"{ROOT}/data/markets.json")) if os.path.exists(f"{ROOT}/data/markets.json") else {}   # markets.py (display only)
GETF=GE.load_data(ROOT)   # Global ETFs tab (30 EUR Xetra UCITS Acc ETFs, display only)
IETF=IE.load_data(ROOT)   # India ETFs & NPS tab (NSE INR ETFs + PFRDA Tier I NPS, display only)
SCR=json.load(open(f"{ROOT}/data/screens.json")) if os.path.exists(f"{ROOT}/data/screens.json") else {}   # screens.py (display only)
RI,RCI,BTI=IV.load(ROOT)   # India (RULES.md 10): in_analyze.py, recovery.py --market IN, backtest/india_bt.py
hb=R.get('heartbeat') or json.load(open(f"{ROOT}/data/heartbeat.json"))
e=html.escape; L=R['light']; col={'GREEN':'#1a7f37','YELLOW':'#b8860b','RED':'#c62828'}[L['today']]; FINAL=R.get('bar_final',True)
SZ=R['sizing']; fx=R['fx']
CFG=RL.Cfg.from_yaml(yaml.safe_load(open(f"{ROOT}/portfolio.yml")))   # display labels only (review fixes 4 and 6)
def fmt(v):
    if v is None: return '–'
    if isinstance(v,bool): return 'yes' if v else 'no'
    if isinstance(v,float): return f"{v:,.2f}"
    if isinstance(v,int): return f"{v:,}"
    if isinstance(v,list): return ', '.join(map(str,v))
    if isinstance(v,dict): return v.get('name','') and f"{v['name']} @ {v['price']}"
    return str(v)
def table(rows,cols,hdr=None,cellstyle=None,market=None,minf=None,nolink=False,raw=()):
    """HTML table (class dt: sortable headers and a filter bar from dashboard_js/tables.js). minf=(column, label) adds a numeric minimum box."""
    if not rows: return "<p class=note>None.</p>"
    h="".join(f"<th{' class=stk' if c=='ticker' else ''}>{e(hdr[i] if hdr else c)}</th>" for i,c in enumerate(cols))   # stk: sticky ticker column
    def td(c,r):
        v=r.get(c); st=cellstyle(c,v) if cellstyle else ''
        txt='–' if v is None else (label(v) if c=='ticker' and not nolink else (f"{v:g}" if c=='shares' and isinstance(v,(int,float)) else fmt(v)))
        if c=='sector' and v: return f"<td{st} title='{e(str(v))}'>{e(sector_code(v))}</td>"   # 2-letter code, full name on hover
        if c=='ticker' and nolink: return f"<td class=stk{st}>{e(txt)}</td>"   # plain sticky name (Metals & FX)
        if c=='ticker': return f"<td class=stk{st}>{tlink(v,txt,market) if v is not None else e(txt)}</td>"
        if c in raw: return f"<td{st}>{v if v is not None else '–'}</td>"   # pre-escaped HTML built by the view (e.g. score details)
        return f"<td{st}>{e(txt)}</td>"
    b="".join("<tr>"+"".join(td(c,r) for c in cols)+"</tr>" for r in rows)
    lg=f"<div class=note>Sectors: {e(sector_legend(r.get('sector') for r in rows))}</div>" if 'sector' in cols else ''
    mn=f" data-min={cols.index(minf[0])} data-min-label='{e(minf[1])}'" if minf and minf[0] in cols else ''
    return f"<div class=tw><table class=dt{mn}><tr>{h}</tr>{b}</table></div>{lg}"
def heat(c,v):
    if c not in ('w1_pct','m1_pct','above_50d_pct','in_uptrend_pct') or v is None: return ''
    x=(v-50)/50 if c in ('above_50d_pct','in_uptrend_pct') else v/(4 if c=='w1_pct' else 10)
    x=max(-1,min(1,x)); return f" style='background:{'rgba(26,127,55,%.2f)'%(abs(x)*.55) if x>0 else 'rgba(198,40,40,%.2f)'%(abs(x)*.55)}'"
TAGC={'supports':'ok','against':'no','neutral':'nt'}
def news_for(t):
    li=[f"<li><a href='{e(i['url'])}'>{e(i['form'])}: {e(i['title'])}</a> <span class=src>SEC EDGAR · {e(i['date'])}</span></li>" for i in NE.get('items',{}).get(t,[])]
    return "<ul>"+"".join(li)+"</ul>" if li else "<p class=note>No recent SEC filings found (headlines for ranked setups are in the news list above).</p>"
def trk(s_,what):
    if not s_: return ''
    if not s_.get('enough'): return f"<li>{e(what)}: not enough history ({s_.get('n',0)} trades)</li>"
    return f"<li>{e(what)}: {s_['n']} trades, win rate {s_['win_rate_pct']}%, avg {s_['avg_return_pct']:+.1f}% per trade</li>"
SETUP={r['ticker']:r for r in R['setups']}
RED_TAG_TEXT={'actionable':'RED: actionable','watch':'RED: watch'}
def setup_plan(s):
    """Review fixes 1, 3, 4 and 6 on the setup card (display only; uses only public setup facts, so it is guest-safe)."""
    pl=s.get('plan')
    if not pl: return ''
    tg=AN.target_below(AV,s['ticker'],s.get('first_profit'))
    tag=s.get('red_tag')
    return (f"<div class=plan><b>Order plan</b> (entry {s['entry']} is the signal day's close; orders go in at the next open): "
            f"<b>don't chase above {s.get('chase_max')}</b> (entry +{CFG.chase_max_pct:g}%) · <b>skip if it opens below the stop {pl['stop']}</b>.<br>"
            f"Stop {pl['stop']} · break-even trigger +{pl['breakeven_pct']:g}% at {pl['breakeven_trigger']} · "
            +(f"half-sell {pl['half_name']} at {pl['half_sell']}" if pl.get('half_sell') else 'no fixed profit level')+f" · trail: {e(pl['trail_text'])}.<br>"
            f"<b>Next action:</b> {e(pl['next_action'])}."
            +(f"<br><span class='tag {'ok' if tag=='actionable' else 'nt'}'>{RED_TAG_TEXT[tag]}</span> under RED only the top {CFG.red_actionable_top} are actionable (sector cap {CFG.sector_cap} applies); the rest are watch only. Display label, the rules are unchanged." if tag else '')
            +(f"<br><span class='tag no'>Analyst target below first profit</span> mean target {tg:.2f} is under the first profit {s.get('first_profit'):.2f} (display only)." if tg else '')
            +"</div>")
def card(t,guest):
    w=R.get('why',{}).get(t)
    if not w: return ''
    rows=""; cd=w.get('conditions')
    if cd:
        for sec,title in (('trend','Trend filter'),('entry','Entry: dip and bounce')):
            rows+=f"<tr><th colspan=3>{title}</th></tr>"+"".join(f"<tr><td>{e(x['name'])}</td><td>{e(str(x['value'])) if x['value'] is not None else 'n/a'}</td><td class={'ok' if x['pass'] else ('no' if x['pass'] is False else 'nt')}>{'pass' if x['pass'] else ('fail' if x['pass'] is False else 'n/a')}</td></tr>" for x in cd[sec])
        rows+="".join(f"<tr><td>{e(x['name'])}</td><td colspan=2>{e(str(x['value'])) if x['value'] is not None else 'n/a'}</td></tr>" for x in cd['info'])
    hold=""
    if w.get('holding') and not guest:
        h=w['holding']
        if h['rule']=='long_term_200dma': hold=f"<p><b>Rule:</b> long-term, alert only when the close crosses below the 200-day. Close {h['close']}, 200-day {h['sma200']} ({h['vs_200d_pct']:+.1f}%). {e(h['status'])}.</p>"
        else: hold=f"<p><b>Rule:</b> swing. Cost {h['cost_usd']}, close {h['close']} ({h['pnl_pct']:+.1f}%), stop {h['stop']} ({e(h['stop_mode'])}), next profit level {e(fmt(h.get('next_profit')) or '–')}, day {h.get('days_held') if h.get('days_held') is not None else '?'} of the time stop. Status: {e(h['status'])}.</p>"+(f"<p><b>Exit plan:</b> {e(RL.plan_text(h['plan']))}</p>" if h.get('plan') else '')
    bb=""
    s=SETUP.get(t)
    if s: bb=setup_plan(s)+f"<p><b>Bull:</b> {e('; '.join(s['bull']))}<br><b>Bear:</b> {e('; '.join(s['bear']))}<br><b>Rules that agree:</b> {e((s['agree'] if isinstance(s['agree'],str) else ', '.join(s['agree'])) or 'only the entry rule')}</p>"
    tr="<ul>"+trk(w.get('track_ticker'),f"The rules on {label(t)} in the 10-year backtest")+("".join([f"<li>The live rules across the universe (10 years): {w['track_universe']['trades']} trades, win rate {w['track_universe']['win_rate']:.1f}%, expectancy {w['track_universe']['expectancy']:+.2f}% per trade</li>"]) if w.get('track_universe') else '')
    if w.get('track_rule') and not guest:
        r=w['track_rule']
        tr+=(f"<li>Closes below the 200-day on {e(label(t))} (since {r['since']}): {r['n']} crosses, median {r['median_days_below']} trading days below, 60 days later avg {r['avg_60d_return_pct']:+.1f}% and positive {r['pct_60d_positive']:.0f}% of the time</li>" if r.get('enough') else f"<li>200-day crosses: not enough history ({r['n']})</li>")
    tr+="</ul>"
    ctx="<ul>"+"".join(f"<li>{e(x['factor'])} <span class='tag {TAGC[x['tag']]}'>{x['tag']}</span></li>" for x in w['context'])+"</ul>"
    return f"""<details class=why><summary>Why: {e(label(t))}</summary>
<h4>1. Rule</h4>{hold}{bb}{('<div class=tw><table>'+rows+'</table></div>') if rows else ''}
<h4>2. Track record</h4>{tr}<p class=note>From the backtest (results/backtest.md): daily closes, next-day open fills, costs included; survivorship caveats apply.</p>
<h4>3. Context</h4>{ctx}
<h4>4. News</h4>{news_for(t)}
<p><b>{e(w['summary'])}</b> Guidance only, not advice.</p></details>"""
GUEST_STATUS=lambda s: s if s.startswith(('PENDING','BLOCKED: earnings','BLOCKED: RED light','BLOCKED: repeat filter','BLOCKED: within','BLOCKED: bad news','BLOCKED: news-driven')) else 'signal'   # caps and limits depend on holdings: hidden
# Owner page only: "Refresh now" starts a stock-desk run through functions/api/refresh.js and reloads when it is deployed.
LOGOUT="""<a class=lo href=/logout onclick="try{var x=new XMLHttpRequest();x.open('GET','/logout',true,'logout','logout');x.onloadend=function(){location.href='/logout'};x.send();return false}catch(_){return true}">Log out</a>"""
GUEST_LOGIN="""<a class=lo href=/login rel=nofollow>Owner login</a>"""   # public guest page (no login); /login asks for the owner password
REFRESH="""<button id=rf class=lo style="margin-right:6px;cursor:pointer">Refresh now</button><div class=note id=rfs style="display:none;float:right;clear:right;margin:4px 0"></div>
<script>(function(){var b=document.getElementById('rf'),s=document.getElementById('rfs'),t0=0,id=null,tm=null;
function say(m,err){s.style.display='block';s.style.color=err?'#c62828':'#555';s.innerHTML=m}
function el(){var x=Math.max(0,Math.round((Date.now()-t0)/1000));return Math.floor(x/60)+'m '+('0'+x%60).slice(-2)+'s'}
function done(m,err){clearInterval(tm);b.disabled=false;b.textContent='Refresh now';say(m,err)}
function poll(){fetch('/api/refresh'+(id?'?id='+id:''),{cache:'no-store'}).then(function(r){return r.json()}).then(function(j){var r=j.run;
 if(!r){say('Waiting for GitHub to start the run... '+el());return}
 if(!id){if(Date.parse(r.created_at)<t0-60000){say('Waiting for GitHub to start the run... '+el());return}id=r.id}
 if(r.status!=='completed'){say('Running ('+r.status.replace('_',' ')+')... '+el());return}
 if(r.conclusion==='success'){done('Done in '+el()+'. Reloading...');setTimeout(function(){location.href='/?r='+Date.now()},8000)}
 else done('Run '+r.conclusion+'. <a href="'+r.html_url+'" target=_blank rel=noopener>Open the log</a>',true)}).catch(function(){say('Running... '+el()+' (status check failed, retrying)')})}
function track(i,t){t0=t||Date.now();id=i||null;b.disabled=true;b.textContent='Running...';say('Starting...');poll();tm=setInterval(poll,15000)}
b.onclick=function(){b.disabled=true;fetch('/api/refresh',{method:'POST',headers:{'X-Refresh':'1'}}).then(function(r){return r.json().then(function(j){return[r.status,j]})}).then(function(a){var c=a[0],j=a[1];
 if(c===202)track(j.id);else if(c===409&&j.run)track(j.run.id,Date.parse(j.run.created_at));
 else{b.disabled=false;say(j.message||('Error '+c),true)}}).catch(function(){b.disabled=false;say('Could not reach the refresh service.',true)})};})();</script>"""

GUEST_REFRESH="""<button id=rf class=lo style="margin-right:6px;cursor:pointer">Refresh now</button><div class=note id=rfs style="display:none;float:right;clear:right;margin:4px 0"></div>
<script>(function(){var b=document.getElementById('rf'),s=document.getElementById('rfs');
function say(m,err){s.style.display='block';s.style.color=err?'#c62828':'#555';s.textContent=m}
b.onclick=function(){b.disabled=true;say('Starting...');fetch('/api/refresh',{method:'POST',headers:{'X-Refresh':'1'},credentials:'same-origin'}).then(function(r){return r.json().then(function(j){return[r.status,j]})}).then(function(a){var c=a[0],j=a[1];
 if(c===202){b.textContent='Started';say(j.message||'Started, the page updates in about 4 minutes.');setTimeout(function(){location.href='/guest/?r='+Date.now()},270000)}
 else{b.disabled=false;say(j.message||('Error '+c),c!==409)}}).catch(function(){b.disabled=false;say('Could not reach the refresh service.',true)})};})();</script>"""   # public page: POST only, 15-minute shared cooldown (functions/api/refresh.js)
TABIN_CSS=("input[name=tabin]{display:none} ")
MOBILE_CSS=(
    "*,*::before,*::after{box-sizing:border-box} html,body{max-width:100%;overflow-x:clip} "
    ".topbar{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:8px;margin:0 0 8px} "
    ".topbar h1{margin:0;font-size:20px;line-height:1.25} "
    ".topbar-act{display:flex;flex-wrap:wrap;align-items:center;gap:6px;justify-content:flex-end} "
    ".topbar-act .lo{float:none;margin:0 !important} "
    ".topbar-act #rfs{float:none !important;clear:none !important;flex-basis:100%;text-align:right;margin:2px 0 0 !important} "
    ".mob-tab-jump{display:none} "
    ".tabbar-wrap{position:relative} "
    ".tabbar{display:flex;flex-wrap:wrap;gap:4px;align-items:flex-end;margin-top:6px} "
    ".tabbar label{display:inline-flex;align-items:center;padding:8px 14px;border:1px solid #ccc;border-bottom:none;border-radius:10px 10px 0 0;background:#eee;cursor:pointer;font-weight:600;user-select:none;-webkit-user-select:none} "
    ".tw-top-scroll{display:none;overflow-x:auto;overflow-y:hidden;height:14px;margin:4px 0 2px;border-radius:6px;background:#eef0f2;overscroll-behavior-x:contain} "
    ".tw-top-scroll-inner{height:1px} "
    ".tab-loading{padding:18px 8px;font-size:14px} "
    ".note,.light,.strong,.plan,.pend,.miss,details.why,li{overflow-wrap:anywhere;word-wrap:break-word} "
    "@media (max-width:768px){"
    "body{padding:10px calc(10px + env(safe-area-inset-right,0px)) calc(32px + env(safe-area-inset-bottom,0px)) calc(10px + env(safe-area-inset-left,0px));font-size:14px;-webkit-text-size-adjust:100%}"
    ".topbar{align-items:flex-start;gap:8px}"
    ".topbar h1{font-size:19px}"
    ".topbar-act{width:100%;justify-content:flex-start;gap:8px}"
    ".topbar-act .lo{min-height:40px;padding:8px 14px;display:inline-flex;align-items:center;justify-content:center;font-size:14px;touch-action:manipulation}"
    ".topbar-act #rfs{text-align:left}"
    "input[name=mkt]+label{min-height:40px;padding:8px 18px;display:inline-flex;align-items:center;justify-content:center;font-size:14px;touch-action:manipulation}"
    ".mob-tab-jump{display:flex;align-items:center;gap:8px;margin:8px 0 4px}"
    ".mob-tab-lbl{font-size:13px;font-weight:700;color:#444;flex:0 0 auto}"
    ".mob-tab-sel{flex:1 1 auto;min-width:0;font:600 16px/1.2 -apple-system,system-ui,sans-serif;min-height:42px;padding:8px 10px;border:1px solid #bbb;border-radius:10px;background:#fff;color:#111}"
    ".tabbar-wrap::after{content:'';position:absolute;top:0;right:0;bottom:2px;width:28px;pointer-events:none;background:linear-gradient(to right,rgba(250,250,250,0),rgba(250,250,250,0.96))}"
    ".tabbar{flex-wrap:nowrap;overflow-x:auto;-webkit-overflow-scrolling:touch;scrollbar-width:none;white-space:nowrap;gap:6px;padding:4px 28px 6px 2px;margin:4px 0 0;border-bottom:1px solid #ccc}"
    ".tabbar::-webkit-scrollbar{display:none}"
    ".tabbar label{flex:0 0 auto;min-height:40px;padding:8px 14px;border:1px solid #ccc;border-radius:10px;font-size:14px;line-height:1.2;touch-action:manipulation}"
    ".pane{border-top:none;padding-top:8px;padding-bottom:calc(20px + env(safe-area-inset-bottom,0px))}"
    ".tw-top-scroll{display:none !important}"
    ".tw{max-height:none;overflow-y:visible;overflow-x:auto;-webkit-overflow-scrolling:touch;overscroll-behavior-x:contain;max-width:100%;margin-bottom:12px}"
    "th{position:static;top:auto;z-index:auto}"
    "td.stk,th.stk{position:sticky;left:0;z-index:3;background:#fff;min-width:72px;max-width:92px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;box-shadow:2px 0 6px rgba(0,0,0,0.22)}"
    "th.stk{z-index:4;background:#f0f0f0}"
    "tr:hover td.stk{background:#f5f8ff}"
    "td.stk.pt-tk{min-width:74px;max-width:92px;white-space:normal}"
    "td.stk.pt-tk a.tk,td.stk.pt-tk .note{display:block;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}"
    "td.stk.pt-tk .note{font-size:11px}"
    "table{font-size:12.5px} td,th{padding:6px 7px}"
    ".fb{gap:8px;margin:8px 0}"
    ".fb select,.fb input,.pt-ctl select,.pt-ctl input{font-size:16px;min-height:40px;padding:8px 10px;max-width:100%}"
    ".fb select,.fb input[type=search],.fb input[type=text]{flex:1 1 150px}"
    ".light,.strong,.plan,.pend,.miss{padding:12px;font-size:14px}"
    ".light b{font-size:19px} .strong>b{font-size:17px}"
    "h2{font-size:17px;margin:18px 0 6px}"
    "details.why{min-width:0;width:100%;padding:8px 10px}"
    "details.why summary,details.fund summary{min-height:36px;display:flex;align-items:center}"
    ".cr-ctl button,.pt-ctl button{min-height:40px;padding:8px 12px;font-size:14px;touch-action:manipulation}"
    "button.lo{min-height:38px;padding:6px 12px;font-size:13px;touch-action:manipulation}"
    "} "
)
MOBILE_JS=(
    "(function(){"
    "function syncBars(){if(window.StockDeskTables&&window.StockDeskTables.syncScrollbars)window.StockDeskTables.syncScrollbars();}"
    "function paneForRadio(inp){if(!inp||!inp.id)return null;"
    "if(inp.id.indexOf('ti_')===0)return document.getElementById('pi_'+inp.id.slice(3));"
    "if(inp.id.indexOf('t_')===0)return document.getElementById('p_'+inp.id.slice(2));return null;}"
    "function runScripts(root){"
    "root.querySelectorAll('script').forEach(function(old){"
    "var tp=(old.getAttribute('type')||'').toLowerCase();"
    "if(tp&&tp!=='text/javascript'&&tp!=='application/javascript')return;"
    "var s=document.createElement('script');s.textContent=old.textContent;old.parentNode.replaceChild(s,old);});}"
    "function loadPane(pane){"
    "if(!pane||!pane.dataset||!pane.dataset.src||pane.dataset.loaded==='1'||pane.dataset.loading==='1'){setTimeout(syncBars,20);return;}"
    "pane.dataset.loading='1';"
    "fetch(pane.dataset.src,{credentials:'same-origin'}).then(function(r){if(!r.ok)throw new Error('HTTP '+r.status);return r.text();}).then(function(html){"
    "pane.innerHTML=html;pane.dataset.loaded='1';delete pane.dataset.loading;runScripts(pane);"
    "if(window.StockDeskTables&&window.StockDeskTables.enhance){"
    "window.StockDeskTables.enhance({querySelectorAll:function(s){return pane.querySelectorAll(s);},createElement:function(t){return document.createElement(t);}});}"
    "setTimeout(syncBars,30);"
    "}).catch(function(err){delete pane.dataset.loading;"
    r'''pane.innerHTML='<div class=pend>Could not load tab ('+String(err)+'). <button class=lo style="float:none;margin-left:6px" onclick="window.__sdRetryTab&&window.__sdRetryTab(\''+pane.id+'\')">Retry</button></div>';});}'''
    "window.__sdRetryTab=function(id){var p=document.getElementById(id);if(p){delete p.dataset.loading;delete p.dataset.loaded;loadPane(p);}};"
    "function centerTab(inp){if(!inp||!inp.id)return;"
    r'''var lbl=document.querySelector('.tabbar label[for="'+inp.id+'"]');'''
    "if(lbl&&lbl.scrollIntoView)lbl.scrollIntoView({behavior:'smooth',inline:'center',block:'nearest'});}"
    "function syncSelect(inp){if(!inp||!inp.id)return;"
    r'''var sel=document.querySelector('.mob-tab-sel[data-group="'+inp.name+'"]');'''
    "if(sel&&sel.value!==inp.id)sel.value=inp.id;}"
    "function activate(inp,doScroll){if(!inp)return;if(doScroll)centerTab(inp);syncSelect(inp);loadPane(paneForRadio(inp));setTimeout(syncBars,30);}"
    "document.querySelectorAll('input[name=tab],input[name=tabin]').forEach(function(inp){"
    "inp.addEventListener('change',function(){if(inp.checked)activate(inp,true);});});"
    "document.querySelectorAll('.mob-tab-sel').forEach(function(sel){"
    "sel.addEventListener('change',function(){var inp=document.getElementById(sel.value);"
    "if(inp){inp.checked=true;inp.dispatchEvent(new Event('change'));}});});"
    "document.querySelectorAll('input[name=mkt]').forEach(function(inp){"
    "inp.addEventListener('change',function(){"
    "var active=document.querySelector(inp.id==='m_in'?'#mk_in input[name=tabin]:checked':'#mk_us input[name=tab]:checked');"
    "if(active)setTimeout(function(){activate(active,true);},30);});});"
    "var initMkt=document.getElementById('m_in');"
    "var initTab=document.querySelector(initMkt&&initMkt.checked?'#mk_in input[name=tabin]:checked':'#mk_us input[name=tab]:checked');"
    "if(initTab)activate(initTab,false);"
    "})();"
)
TABLES_JS=open(f"{ROOT}/dashboard_js/tables.js").read()
FILTER_CSS=(".fb{display:flex;flex-wrap:wrap;gap:6px;align-items:center;margin:4px 0} .fb select,.fb input{font:13px system-ui,sans-serif;padding:3px 6px;border:1px solid #ccc;border-radius:6px;background:#fff} "
            "th .sa{color:#888;font-size:11px} ")
def held_all():
    """Every owner holding (US swing, long-term, India) as tickers and company names, for the global tabs' guest filter."""
    t=list(R['holdings'])+list(R.get('long_term',{}))+[INM.nse(x) for x in ((RI or {}).get('holdings') or {})]
    return t,[n for n in (name(x) for x in t) if n]
def build(guest,fragments=None):
    """The page with the US | India switch at the top: US (default) = every existing tab unchanged; India = india_view.py."""
    p=_build(guest,fragments=fragments); i,j=p.index('<!--US-START-->'),p.index('<!--US-END-->')
    in_held={INM.yahoo(t) for t in ((RI or {}).get('holdings') or {})}
    india=IV.render(RI,RCI,BTI,guest,table,os.path.exists(f"{ROOT}/dashboard/market_in.png"),an=AV,fund=lambda tks:FV.toggle(FUN,[INM.yahoo(t) for t in tks],'IN',guest,in_held,table,disp=INM.nse),
                    screens=SV.tabs(SCR.get('IN'),AV,'IN',guest,in_held,table,disp=INM.nse)+[('dv','Dividends',DV.tab(DIV,UNI_IN,'IN',guest,in_held,table,disp=INM.nse)),('fu','Fundamentals',FV.tab(FUN,'IN',guest,in_held,table,disp=INM.nse)),('mf','Metals & FX',MV.render(MKT,table)),('ie','India ETFs, MFs & NPS',IEV.render(IETF,panel_id='in')),('ge','Global ETFs',GEV.render(GETF,panel_id='in')),('wm','World markets',WV.render(WLD,table)),('gt','Global trending',TV.render(TRD,table,guest,*held_all())),('ip','IPO calendar 2027',IPV.render(IPO,table,guest,*held_all())),('cr','Catalyst radar',CRV.render(CAT,table,guest,*held_all()))]+([] if guest else [('pt','Paper Trade',IPTV.render(PAPER_IN))]),
                    fragments=fragments,build_id=BUILD)
    p=p[:i]+IV.market_switch(p[i+len('<!--US-START-->'):j],india)+p[j+len('<!--US-END-->'):]
    p=p.replace('</body>',"<script>"+TABLES_JS+"</script><script>"+MOBILE_JS+"</script></body>",1)   # sort + filter + mobile tab scroll
    return p.replace('</style></head>',IV.SWITCH_CSS+TABIN_CSS+FILTER_CSS+MOBILE_CSS+'</style></head>',1)
def _build(guest,fragments=None):
    HOLD=set(R['holdings'])|set(R.get('long_term',{})) if guest else set()
    setups=GV.ranked([dict(r,agree=', '.join(r['agree'])) for r in R['setups'] if r['ticker'] not in HOLD])   # guest: renumbered after removing held names
    if guest: setups=[dict(r,status=GUEST_STATUS(r['status'])) for r in setups]
    setups=[dict(r,news=GV.news_cell(r),analysts=AN.cell(AV,r['ticker'])) for r in setups]
    tags=RL.red_actionable(setups,L['today'],CFG,eligible=('signal','PENDING close') if guest else ('OK','PENDING close'))   # review fix 6 (display only)
    setups=[dict(r,red_tag=tags.get(r['ticker']),red_label=RED_TAG_TEXT.get(tags.get(r['ticker']))) for r in setups]
    SETUP.update({r['ticker']:r for r in setups})   # cards show the viewer's own labels
    scol=["ticker","sector","rule","entry","stop","stop_pct","first_profit","agree","earnings","status"] if guest else ["ticker","sector","rule","entry","stop","stop_pct","eur","shares","risk_eur","first_profit","agree","earnings","status"]
    shdr=["ticker","sector","rule","entry","stop","stop %","first profit","rules agreeing","earnings","status"] if guest else ["ticker","sector","rule","entry","stop","stop %","size €","shares","risk €","first profit","rules agreeing","earnings","status"]
    scol=['rank_label','flag']+scol[:3]+['repeats']+scol[3:-1]+['news','status']; shdr=['rank','']+shdr[:3]+['repeats worked/counted (6 months)']+shdr[3:-1]+['news (last %d trading days)'%R.get('news',{}).get('lookback_tdays',3),'status']
    i=scol.index('first_profit')+1; scol[i:i]=['hi52','lo52','below_hi_pct','above_lo_pct','analysts']; shdr[i:i]=['52-wk high','52-wk low','% below high','% above low','analysts']   # 52-week range beside the first profit target
    scol+=['chase_max']; shdr+=["don't chase above"]
    if L['today']=='RED': scol+=['red_label']; shdr+=[f"RED top {CFG.red_actionable_top}"]
    scol,shdr=to_end(scol,shdr)   # rule, then repeats, last (owner, 9 Dec 2026)
    scol,shdr=after(scol,shdr,'stop_pct',('chase_max',))   # review fix 4
    scol,shdr=after(scol,shdr,'flag',('red_label',))   # review fix 6
    scol,shdr=after(scol,shdr,'sector',('analysts','news'))   # analysts and news next to the sector (owner, 9 Dec 2026)
    NWS=R.get('news',{}); HOLDS=(R['holdings'],R.get('long_term',{}))
    news_html=(f"<h3>News on the ranked setups</h3><div class=note>Sources: {e(NWS.get('sources',''))}; opinion and promo headlines ignored. "
               f"Bad news (guidance cut, downgrade, probe, restatement, CEO/CFO exit, share offering, FDA rejection, recall, bankruptcy, customer loss, hack, delisting) blocks the setup and the capital goes to the next rank; "
               f"negative news -{NWS.get('penalty',30):g} points, positive +{NWS.get('bonus',10):g}. Window since {e(str(NWS.get('since_utc')))}. Keyword rules, so read the headline yourself.</div>"
               +GV.news_list(setups,guest,*HOLDS,name,label,link=lambda t:tlink(t,label(t)))) if NWS.get('enabled') else ''
    mkt_banner=GV.market_banner(NWS.get('market'),guest,*HOLDS,name)
    red_note=(f"<div class=pend><b>RED: only the top {CFG.red_actionable_top} setups are actionable</b> (at most {CFG.sector_cap} per sector); the rest are marked watch. Display label only: statuses, sizes and alerts follow the rules unchanged.</div>" if L['today']=='RED' else '')
    rank_note=red_note+f"<div class=note><b>Don't chase above</b> = entry +{CFG.chase_max_pct:g}% (the entry is the signal day's close, orders go in at the next open); skip it if it opens below the stop.</div>"+f"<div class=note><b>Ranked best first</b> (#1 = best buy; capital goes in this order). {e(R.get('ranking',{}).get('formula',''))} {e(R.get('ranking',{}).get('repeat_text',''))}</div>"
    watch=[dict(w,analysts=AN.cell(AV,w['ticker'])) for w in R.get('watchlist',{}).values() if w['ticker'] not in HOLD]
    wcol=["ticker","close","hi52","lo52","below_hi_pct","above_lo_pct","analysts","in_uptrend","valid_entry","blocked_by","stop","factor","rsi","earnings","phase"]+([] if guest else ["eur","shares"])
    secw=[{'sector':s,**x,'analysts':AN.cell(AV,x['ticker'])} for s,lst in R.get('sector_watch',{}).items() for x in lst if x['ticker'] not in HOLD]
    rc=[{'rule':k,**v} for k,v in R.get('rule_counts',{}).items()]
    sw_cards="".join(card(r['ticker'],guest) for r in setups)+"".join(card(w['ticker'],guest) for w in watch)
    banner="" if FINAL else f"<div class=pend><b>Intraday run.</b> {e(R['bar_note'])} Entries and exits below are marked PENDING and are confirmed by the next run after the US close.</div>"
    verdict={'RED':f"<b>{e(SZ.get('red_rule_text','RED: only STRONG setups, half size, up to 50% of the fund invested'))}</b> (€{SZ.get('invest_cap_eur',5000):,}, holdings count).",'YELLOW':f"<b>Up to {SZ.get('max_positions')} positions at half size.</b>",'GREEN':f"<b>Up to {SZ.get('max_positions')} positions.</b>"}[L['today']]
    acct=f"<div class=note>Swing account €{SZ['account_eur']:,.0f} · risk €{SZ['risk_per_trade_eur']}/trade · max €{SZ['max_position_eur']:,}/position · max €{SZ['max_invested_eur']:,} invested · max €{SZ['max_open_risk_eur']} open risk · ECB {e(str(fx['ecb_date']))}: €1 = ${fx.get('EUR_USD')} · rules (RULES.md): entry {e(SZ['entry_rule'])}, RED mode {e(SZ.get('red_mode','strong'))}, exits {e(SZ['exit_style'])}. {e(SZ.get('exits_text',''))}</div>"
    book=""
    if not guest:
        b=R['swing_book']
        book=f"<div class=note>Swing book now: {b['positions']}{'/'+str(b['max_positions']) if b.get('max_positions') else ''} positions (cap now {b.get('invest_cap_pct',70):g}% invested), €{b['invested_eur']:,} invested ({b['invested_pct']}%), €{b['open_risk_eur']} open risk ({b['open_risk_pct']}%); room €{b['cash_room_eur']:,} and €{b['risk_room_eur']} risk. Caps count these holdings.</div>"
    hold_html=""
    if not guest:
        hr=[{**h,'next_profit':fmt(h.get('next_profit')) if h.get('next_profit') else None,'time':f"{h['days_held']}/{h['time_stop_day']}" if h.get('days_held') is not None else '?','analysts':AN.cell(AV,h['ticker'])} for h in R['holdings'].values()]
        hold_html=f"""<h2>Your swing holdings</h2>{table(hr,['ticker','shares','cost_usd','close','pnl_pct','pnl_eur','value_eur','stop','to_stop_pct','be_trigger','half_sell','trail','next_action','next_profit','to_target_pct','hi52','lo52','below_hi_pct','above_lo_pct','analysts','time','earnings','status'],
          ['ticker','shares','cost $','close','P&L %','P&L €','value €','stop','to stop %','break-even trigger','half-sell','trail','next action','next profit booking','to it %','52-wk high','52-wk low','% below high','% above low','analysts','days / time stop','earnings','status'])}
<div class=note>{e(SZ.get('exits_text',''))} {e(' '.join(h['fx_note'] for h in R['holdings'].values() if h.get('fx_note')))}</div>
{"".join(card(t,False) for t in R['holdings'])}<img src=holdings.png alt="holdings chart">"""
        T=R.get('tracker',{})
        hold_html+=f"""<h2>Trade tracker {e(T.get('year',''))}</h2><div class=note>Realised €{T.get('realised_eur',0):,.2f} · loss carry-forward €{T.get('loss_carry_forward_eur',0):,.0f} · <b>set aside for tax €{T.get('tax_set_aside_eur',0):,.2f}</b> (30%, 34% above €30k). Edit trades.yml.</div>
{table(T.get('closed_trades',[]),['ticker','buy_date','sell_date','buy_eur','sell_eur','fees_eur','pnl_eur','rule','note'])}<h3>Mistakes log</h3>{table(T.get('mistakes',[]),['date','ticker','what','lesson'])}"""
    ali="".join(f"<li>{e(a['msg'])} <span class=src>({e(a['priority'])})</span></li>" for a in A['items'])
    alerts_html="" if guest else f"<h2>Alerts this run</h2><div class=note>Merged message: {e(A.get('merged_message') or 'nothing to send')} · quiet hours: {A['quiet_hours_now']} · sent only by CI when NTFY_TOPIC is set</div><ul>{ali}</ul>"
    swing=f"""{banner}<div class=light><b>{L['today']}</b>{' (pending close)' if not FINAL else ''} — {e(label('QQQ'))} {L['QQQ']} vs 50-day {L['QQQ_sma50']} (20-day {L['QQQ_sma20']}); {e(label('SPY'))} {L['SPY']} vs 50-day {L['SPY_sma50']}; VIX {L['VIX']}.<br>Verdict: {verdict}</div>
{mkt_banner}{GV.strong_banner(setups,L['today'],guest,label,SZ.get('red_rule_text'),link=lambda t:tlink(t,label(t)))}{MCV.box(MAC)}<h2>Setups today, ranked</h2>{rank_note}{acct}{book}{table(setups,scol,shdr)}{FV.toggle(FUN,[r['ticker'] for r in setups],'US',guest,set(R['holdings'])|set(R.get('long_term',{})),table)}<div class=note>{e(AN.NOTE)}</div>{news_html}{'' if guest else '<div class=note>Shares are fractional (IBKR), rounded down to %d decimals.</div>'%SZ.get('share_decimals',3)}{sw_cards}
<h2>Sector heat map</h2>{table(R.get('sectors',[]),['sector','names','w1_pct','m1_pct','above_50d_pct','in_uptrend_pct','setups_today','setups_5d'],['sector','liquid names','1-week median %','1-month median %','% above 50-day','% in uptrend','setups today','setups last 5 days'],heat)}
<h2>Top names per sector (in uptrend, by factor score)</h2>{table(secw,['sector','ticker','analysts','close','factor','rsi','m6_pct','w1_pct','setup'],['sector','ticker','analysts','close','factor','RSI','6-month %','1-week %','setup today'])}<div class=note>{e(AN.NOTE)}</div>
<h2>Candidates per rule</h2>{table(rc,['rule','today','last_5_sessions','per_week_last_20'],['rule','today','last 5 sessions','per week (last 20 sessions)'])}<div class=note>A = baseline strict rules; B mild dip; C medium dip; D = B or C; _rsi2 / _rsi14 = with the oversold filter. Live: {e(SZ['entry_rule'])}.</div>
{hold_html}
<h2>Watchlist</h2>{table(watch,wcol,[{'hi52':'52-wk high','lo52':'52-wk low','below_hi_pct':'% below high','above_lo_pct':'% above low'}.get(c,c) for c in wcol])}{alerts_html}"""
    swing+=SV.summary(SCR,AV,guest,{'US':HOLD,'IN':{INM.yahoo(t) for t in ((RI or {}).get('holdings') or {})}},table,{'IN':INM.nse})+MV.summary_line(MKT,SV._go_tab('m_us','t_mf','Open Metals & FX tab'))+WV.summary_line(WLD,SV._go_tab('m_us','t_wm','Open World markets tab'))+TV.summary_line(TRD,SV._go_tab('m_us','t_gt','Open Global trending tab'),guest,*held_all())+DV.summary_line(DIV,UNI_US,UNI_IN,guest,HOLD,{INM.yahoo(t) for t in ((RI or {}).get('holdings') or {})},SV._go_tab('m_us','t_dv','Open Dividends tab'))   # top 5 per screen + metals/FX line, near the bottom
    lt=""   # guest: no Long-term tab at all (owner, 9 Dec 2026)
    if not guest:
        lr=[dict(h,analysts=AN.cell(AV,h['ticker'])) for h in R.get('long_term',{}).values()]
        lt=f"""<h2>Long-term holdings</h2><div class=note>Separate from swing: no stops, targets or caps. Alert once on a close below the 200-day average (info once when back above). Judged on finished closes only.</div>
{table(lr,['ticker','shares','cost_usd','close','sma200','vs_200d_pct','analysts','value_eur','pnl_pct','pnl_eur_pct','earnings','status'],['ticker','shares','cost $','close','200-day','vs 200-day %','analysts','value €','P&L % (USD)','P&L % (EUR)','earnings','status'])}
{"".join(card(t,False) for t in R.get('long_term',{}))}<img src=longterm.png alt="long-term chart"><div class=note>{e(' '.join(h['fx_note'] for h in lr if h.get('fx_note')))}</div>"""
    bt=R.get('backtest') or {}
    if bt:
        ch=bt['chosen']; cm=bt['chosen_metrics']; bm=bt['benchmarks']
        gp=bt.get('grid_pick') or {}; gm=gp.get('metrics') or {}; MK=('cagr','max_dd','ret_dd','expectancy','win_rate','trades_per_month')
        rows=[{'what':f"live rules {p}",**{k:cm[p].get(k) for k in MK}} for p in ('in_sample','out_of_sample','full')]
        rows+=[{'what':f"grid pick {gp.get('entry')}/{gp.get('exit')}, old RED rule {p}",**{k:gm[p].get(k) for k in MK}} for p in ('in_sample','out_of_sample','full') if p in gm]
        rows+=[{'what':f"{k} {p}",**{x:bm[p][k].get(x) for x in ('cagr','max_dd','ret_dd')}} for p in ('in_sample','out_of_sample','full') for k in ('SPY','QQQ','VWCE')]
        rows=[{k:(round(v,2) if isinstance(v,float) else v) for k,v in r.items()} for r in rows]
        btab=f"""<h2>Backtest of the rules</h2><div class=note>Live rules: entry {e(ch['entry'])}, exits {e(ch['exit'])}, break-even +{ch['be']}%, time stop {ch['tstop']} days, ranking order{', repeat filter' if ch.get('repeat_filter') else ''}{', 52-week-high exclusion' if ch.get('near_high_exclude') else ''}{', news proxy' if ch.get('news_proxy_filter') else ''}; {e(SZ.get('red_rule_text','RED: only STRONG setups'))}; {e(bt.get('sizing') or 'fixed EUR 10,000 sizing')}. Passes all checks: <b>{'yes' if bt.get('passes') else 'no'}</b>. In-sample {e(' to '.join(bt['periods']['in_sample']))}, out-of-sample {e(' to '.join(bt['periods']['out_of_sample']))}. All in EUR.</div>
<div class=note>"Live rules" = what runs now; the equity chart shows them. "Grid pick, old RED rule" = the walk-forward grid winner with factor order and the old 2-dip-trade RED rule, for comparison.</div>
<img src=backtest.png alt="backtest equity">{table(rows,['what','cagr','max_dd','ret_dd','expectancy','win_rate','trades_per_month'],['','CAGR %','max DD %','CAGR / DD','expectancy %/trade','win %','trades/month'])}<div class=note>{e(bt.get('caveats',''))} Full table: results/backtest.md in the repo.</div>"""
    else: btab="<p class=note>No backtest results yet.</p>"
    _H=HOLD
    reg=[{'index':k,**b} for k in ['SPY','QQQ'] for b in R['regimes'][k]['bears']]
    cyc=[{'ticker':k,**v} for k,v in R['cycles'].items() if k not in _H]
    edg="".join(f"<li><a href='{e(i['url'])}'>{e(label(t))} {e(i['form'])}: {e(i['title'])}</a> <span class=src>SEC EDGAR · {e(i['date'])}</span></li>" for t,lst in NE.get('items',{}).items() if t not in _H for i in lst)
    mo={int(k):v for k,v in R['seasonality']['SPY'].items()}; dec=mo[12]
    market=f"""<img src=market.png alt="QQQ and SPY charts">{('<h2>Latest SEC filings</h2><ul>'+edg+'</ul>') if edg else ''}
<h2>Cycles</h2><div class=note>{e(label('SPY'))} now {R['regimes']['SPY']['current']['from_peak_pct']}% from its peak, {e(label('QQQ'))} {R['regimes']['QQQ']['current']['from_peak_pct']}%. Average bear (≥20% drop) took {R['regimes']['SPY']['avg_bear_days']} days on SPY and {R['regimes']['QQQ']['avg_bear_days']} on QQQ. December: SPY average {dec['avg_pct']}%, up in {int(dec['pos_pct'])}% of years. Midterm years average {R['election_cycle_SPY']['midterm']['avg_pct']}%, pre-election years {R['election_cycle_SPY']['pre-election']['avg_pct']}%. Cycles are used for ranking context only.</div>
{table(reg,['index','peak','trough','depth_pct','down_days','recovered','recovery_days'])}<img src=seasonality.png alt=seasonality>
{table(cyc,['ticker','phase','days','median_regime_days','fft_days','history_since'],['ticker','phase','days in phase','median phase length','FFT cycle (trading days)','history since'])}
<h2>Run stats</h2><div class=note>Slot {e(R.get('slot',''))}. Prices updated for {DL['ok']} tickers, failed: {e(', '.join(DL['fail'][:30])) or 'none'}. Analysis {R['runtime_s']}s.</div>"""
    held=set(R['holdings'])|set(R.get('long_term',{}))
    rcv=RC.render(RCV,guest,held,lambda h:GV.safe_text(h,R['holdings'],R.get('long_term',{}),name),an=AV)
    tabs=[('swing','Swing',swing)]+([] if guest else [('lt','Long-term',lt)])+[('rc','Recovery',rcv)]+SV.tabs(SCR.get('US'),AV,'US',guest,held,table)+[('dv','Dividends',DV.tab(DIV,UNI_US,'US',guest,held,table)),('fu','Fundamentals',FV.tab(FUN,'US',guest,held,table)),('mf','Metals & FX',MV.render(MKT,table)),('ge','Global ETFs',GEV.render(GETF,panel_id='us')),('wm','World markets',WV.render(WLD,table)),('gt','Global trending',TV.render(TRD,table,guest,*held_all())),('ip','IPO calendar 2027',IPV.render(IPO,table,guest,*held_all())),('cr','Catalyst radar',CRV.render(CAT,table,guest,*held_all()))]+([] if guest else [('pt','Paper Trade',PTV.render(PAPER))])+SFV.tabs(FNL,FNP,guest,*held_all())+ [('bt','Backtest',btab),('mk','Market',market)]
    radios="".join(f"<input type=radio name=tab id=t_{k}{' checked' if i==0 else ''}>" for i,(k,_,_) in enumerate(tabs))
    mob_jump=("<div class=mob-tab-jump><label class=mob-tab-lbl for=mob_sel_us>Tab</label>"
              "<select id=mob_sel_us class=mob-tab-sel data-group=tab aria-label='Jump to tab'>"
              +"".join(f"<option value=t_{k}{' selected' if i==0 else ''}>{e(n)}</option>" for i,(k,n,_) in enumerate(tabs))
              +"</select></div>")
    tabbar="<div class=tabbar-wrap><div class=tabbar role=tablist>"+"".join(f"<label for=t_{k} role=tab>{n}</label>" for k,n,_ in tabs)+"</div></div>"
    if fragments is not None:
        pane_parts=[]
        for k,n,c in tabs:
            pid=f"p_{k}"
            if k=='swing':
                pane_parts.append(f"<section class=pane id={pid}>{c}</section>")
            else:
                fragments[pid]=c
                pane_parts.append(f"<section class=pane id={pid} data-src=\"tabs/{pid}.html?v={BUILD}\"><div class='note tab-loading'>Loading {e(n)}…</div></section>")
        panes="".join(pane_parts)
    else:
        panes="".join(f"<section class=pane id=p_{k}>{c}</section>" for k,_,c in tabs)
    css_show=" ".join(f"#t_{k}:checked~#p_{k}{{display:block}} #t_{k}:checked~.tabbar-wrap .tabbar label[for=t_{k}]{{background:#fff;color:#111;border-color:#999}}" for k,_,_ in tabs)
    return f"""<!doctype html><html lang=en><head><meta charset=utf-8><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<meta name=apple-mobile-web-app-capable content=yes><title>Stock desk{" (guest)" if guest else ""}</title><style>
body{{font:15px/1.45 -apple-system,system-ui,sans-serif;margin:0 auto;padding:12px 16px calc(24px + env(safe-area-inset-bottom,0px));max-width:min(1440px,96vw);color:#222;background:#fafafa}}
a.tk{{color:#0b57d0;font-weight:600;text-decoration:none;white-space:nowrap}}a.tk:hover{{text-decoration:underline}}
.light{{background:{col};color:#fff;border-radius:12px;padding:14px;margin:8px 0}} .light b{{font-size:22px}} .pend{{background:#fff4ce;border:1px solid #e0c060;border-radius:10px;padding:10px;margin:8px 0}}
.strong{{background:#fff8e1;border:3px solid #f9a825;border-radius:12px;padding:12px;margin:10px 0;font-size:16px}} .strong>b{{font-size:20px;color:#e65100}} .plan{{background:#eef5ff;border:1px solid #9cc0ef;border-radius:10px;padding:10px;margin:8px 0;line-height:1.5}}
.miss{{display:none;background:#fde2e1;border:1px solid #c62828;border-radius:10px;padding:10px;margin:8px 0}}
h2{{margin:22px 0 6px;font-size:18px;border-bottom:1px solid #ddd}} img{{width:100%;height:auto;border:1px solid #eee;border-radius:8px;background:#fff}}
.tw{{overflow:auto;max-height:80vh;overscroll-behavior-x:contain}} th{{position:sticky;top:0;z-index:2}} td.stk,th.stk{{position:sticky;left:0;z-index:1;background:#fff;box-shadow:2px 0 6px rgba(0,0,0,0.14)}} th.stk{{z-index:3;background:#f0f0f0}} tr:hover td.stk{{background:#f5f8ff}} table{{border-collapse:collapse;font-size:13px;width:100%;background:#fff}} td,th{{border:1px solid #e3e3e3;padding:4px 6px;white-space:nowrap;text-align:left}} th{{background:#f0f0f0}}
.src{{color:#777;font-size:12px}} .tag{{font-size:11px;padding:1px 5px;border-radius:6px}} .ok{{background:#d7f5dd}} .no{{background:#fde2e1}} .note{{color:#555;font-size:13px}}
details.why{{background:#fff;border:1px solid #e3e3e3;border-radius:10px;margin:6px 0;padding:6px 10px}} details.why summary{{cursor:pointer;font-weight:600;padding:4px 0}} details.why h4{{margin:10px 0 4px;font-size:14px}} td.ok{{background:#d7f5dd}} td.no{{background:#fde2e1}} td.nt,.nt{{background:#eee}} details.why ul{{padding-left:18px;margin:4px 0}}
.lo{{float:right;margin-top:4px;padding:6px 12px;border:1px solid #ccc;border-radius:8px;background:#fff;color:#333;text-decoration:none;font-weight:600}} input[name=tab]{{display:none}} input[name=tab]+label{{display:inline-block;padding:8px 14px;margin:0 4px 0 0;border:1px solid #ccc;border-bottom:none;border-radius:10px 10px 0 0;background:#eee;cursor:pointer;font-weight:600}}
input[name=tab]:checked+label{{background:#fff}} .pane{{display:none;border-top:1px solid #ccc;padding-top:6px}} {css_show}
</style></head><body>
<header class=topbar><h1>Stock desk{" · guest view" if guest else ""}</h1><div class=topbar-act>{GUEST_REFRESH if guest else REFRESH}{'<a class=lo href=/paper-trade/ style="margin-right:6px">Paper Trade</a>' if guest else ''}{GUEST_LOGIN if guest else LOGOUT}</div></header>
<!--US-START--><div class=note>Last run {e(hb['last_run'])} ({e(hb.get('slot',''))}) · prices to {e(R['data_date'])}{' (intraday)' if not FINAL else ' US close'} · next run due <span id=nr>{e(str(hb.get('next_run_utc')))}</span> · general guidance only, no orders</div>
<div class=miss id=miss><b>Run missed.</b> The scheduled run due <span id=due></span> has not updated this page. Start one from GitHub Actions (stock-desk, Run workflow) or check the Actions log.</div>
<script>(function(){{var n="{e(str(hb.get('next_run_utc') or ''))}";if(!n)return;var t=Date.parse(n);if(isNaN(t))return;var f=function(d){{return new Date(d).toLocaleString('en-GB',{{timeZone:'Europe/Helsinki',weekday:'short',hour:'2-digit',minute:'2-digit'}})+' Helsinki'}};
document.getElementById('nr').textContent=f(t);var m=function(){{if(Date.now()>t+90*60000){{document.getElementById('due').textContent=f(t);document.getElementById('miss').style.display='block'}}}};m();setInterval(m,60000)}})();</script>
{AR.script(BUILD,'/guest/version.json' if guest else '/version.json')}
{radios}{mob_jump}{tabbar}{panes}<!--US-END-->
</body></html>"""
def _write_tabs(base_dir,frags):
    td=f"{base_dir}/tabs"; shutil.rmtree(td,ignore_errors=True); os.makedirs(td,exist_ok=True)
    for pid,content in frags.items():
        open(f"{td}/{pid}.html","w").write(content)
owner_frags={}
open(f"{ROOT}/dashboard/index.html","w").write(build(False,fragments=owner_frags))
_write_tabs(f"{ROOT}/dashboard",owner_frags)
open(f"{ROOT}/dashboard/version.json","w").write(AR.version_json(BUILD))   # owner tab auto-reload
if os.path.exists(f"{ROOT}/results/equity.png"): shutil.copy(f"{ROOT}/results/equity.png",f"{ROOT}/dashboard/backtest.png")
G=f"{ROOT}/dashboard/guest"; shutil.rmtree(G,ignore_errors=True); os.makedirs(G)
for f in ("market.png","backtest.png","seasonality.png","market_in.png"):
    if os.path.exists(f"{ROOT}/dashboard/{f}"): shutil.copy(f"{ROOT}/dashboard/{f}",f"{G}/{f}")
guest_frags={}
gp=build(True,fragments=guest_frags)
_IH={IV.IN.nse(t):h for t,h in ((RI or {}).get('holdings') or {}).items()}; _INN={IV.IN.nse(t):h.get('name') for t,h in ((RI or {}).get('holdings') or {}).items()}
_all_h={**R['holdings'],**_IH}; _all_lt=R.get('long_term',{}); _nm=lambda t:name(t) or _INN.get(t)
leaks=GV.leak_check(gp,_all_h,_all_lt,_nm)
for pid,frag in guest_frags.items():
    fl=GV.leak_check(frag,_all_h,_all_lt,_nm)
    if fl: leaks.extend(f"{pid}:{x}" for x in fl)
if leaks: raise SystemExit(f"guest page leak check failed: {leaks}")
open(f"{G}/index.html","w").write(gp); _write_tabs(G,guest_frags); open(f"{G}/version.json","w").write(AR.version_json(BUILD)); log(f"dashboard written (full + guest, {len(owner_frags)}/{len(guest_frags)} lazy tabs), guest leak check passed"+(f"; recovery tab rows: {len(RCV['full'])} pass all 7, {len(RCV['near'])} near misses" if RCV else "; recovery tab: no data"))
PT_PUB=f"{ROOT}/dashboard/paper-trade"; shutil.rmtree(PT_PUB,ignore_errors=True); os.makedirs(PT_PUB)
pt_pub_html=PTP.render_page(PAPER,PAPER_IN,build_id=BUILD,last_run=hb['last_run'],slot=hb.get('slot',''),data_date=R['data_date'],guest_refresh_html=GUEST_REFRESH,tables_js=TABLES_JS,mobile_js=MOBILE_JS,switch_css=IV.SWITCH_CSS,filter_css=FILTER_CSS,mobile_css=MOBILE_CSS)
pt_leaks=PTP.leak_check(pt_pub_html)
if pt_leaks: raise SystemExit(f"public paper-trade leak check failed: {pt_leaks}")
open(f"{PT_PUB}/index.html","w").write(pt_pub_html); open(f"{PT_PUB}/version.json","w").write(AR.version_json(BUILD))
