"""Catalyst radar tab (display only): earnings, IPO listings and macro events from config/catalyst_radar.yaml (static research
snapshot, source link on every row), nearest event day on top, with a live countdown per row, a US / India / Both filter and a
Quiet toggle for after-close prints. Latest prices come from the run's own price cache (same as the IPO calendar tab).
Not fetched, not used by the rules, the ranking, alerts or the backtest. Guest page: rows and banner lines naming an owner holding are left out."""
import html, json, os, urllib.parse, yaml
from datetime import datetime
from zoneinfo import ZoneInfo
from common import ROOT, TV_CHART
from guest_view import _hits
from ipo_view import REFRESH_BTN, last_close, links
e=lambda s: html.escape(str(s))
PATH=f"{ROOT}/config/catalyst_radar.yaml"
AUTO_PATH=f"{ROOT}/data/catalyst_radar_auto.json"
HEL=ZoneInfo('Europe/Helsinki')
HOT_MIN=30   # a row pings (highlight + tab title) when its event is this many minutes away or less
def load(path=PATH):
    return yaml.safe_load(open(path)) if os.path.exists(path) else None
def load_auto(path=AUTO_PATH):
    if not os.path.exists(path): return None
    try:
        d=json.load(open(path))
        return d if isinstance(d,dict) else None
    except Exception:
        return None
def merge(curated,auto,today=None):
    """Merge auto-fetched catalyst data with upcoming future curated rows from config/catalyst_radar.yaml.
    Dedupes by (ticker, Helsinki date) preferring curated rows, drops stale past rows, and refreshes as_of."""
    if not auto: return curated
    today=today or datetime.now(HEL).date().isoformat()
    seen=set(); events=[]
    for src in (curated,auto):
        for r in upcoming(src,today):
            key=(str(r.get('ticker','')).upper(),day(r['at']))
            if key in seen: continue
            seen.add(key); events.append(r)
    events.sort(key=lambda r: datetime.fromisoformat(r['at']))
    ab=auto.get('banner'); cb=(curated or {}).get('banner')
    ban=ab if (isinstance(ab,dict) and ab.get('items')) else cb
    caution=auto.get('caution') or (curated or {}).get('caution') or {'text':'Auto-fetched earnings dates may shift; verify before acting.'}
    return {'as_of':auto.get('as_of') or today,'auto_refreshed':bool(auto.get('auto_refreshed',True)),
            'banner':ban,'events':events,'caution':caution}
def load_merged(path=PATH,auto_path=AUTO_PATH,today=None):
    return merge(load(path),load_auto(auto_path),today=today)
def when(at):
    """'Thu 17 Dec 23:00 EET' (Helsinki) for an ISO time with offset."""
    return datetime.fromisoformat(at).astimezone(HEL).strftime('%a %d %b %H:%M %Z')
def day(at):
    return datetime.fromisoformat(at).astimezone(HEL).date().isoformat()
def upcoming(D,today=None):
    """Events from today (Helsinki) on, nearest first (stable for equal times)."""
    today=today or datetime.now(HEL).date().isoformat()
    ev=[r for r in (D or {}).get('events') or [] if day(r['at'])>=today]
    return sorted(ev,key=lambda r: datetime.fromisoformat(r['at']))
def price(r,root=ROOT):
    """Latest close from the run price cache, else the row's note (e.g. issue price before an IPO lists), else '–'."""
    lc=last_close(r['px'],root) if r.get('px') else None
    if lc:
        cur='₹' if r.get('market')=='IN' else '$'
        return f"{cur}{lc[0]:,.2f} ({lc[1]} close, run price cache)"
    return r.get('price_note') or '–'
def _txt(r):
    return ' '.join(str(v) for k,v in r.items() if k!='sources')+' '+' '.join(f"{s['name']} {s['url']}" for s in r.get('sources') or [])
def tk(r,root=ROOT):
    mark=f"<span class=cr-row data-m={e(r['market'])} data-ah={1 if r.get('ah') else 0}></span>"
    t=f'<a class=tk href="{e(TV_CHART+urllib.parse.quote(r["tv"],safe="."))}" target=_blank rel=noopener>{e(r["ticker"])}</a>' if r.get('tv') else e(r['ticker'])
    return f"{mark}{t} <span class=note>{e(r['market'])}</span><br><span class=note>{e(price(r,root))}</span>"
def ev(r):
    return f"<b>{e(r['name'])}</b> <span class='tag'>{e(r['session'])}</span><br>{e(r['headline'])}"
def move(r):
    g,b=r.get('good') or '',r.get('bad') or ''
    return (f"<span class=cr-up>Good:</span> {e(g)}" if b else e(g or '–'))+(f"<br><span class=cr-dn>Bad:</span> {e(b)}" if b else '')
CSS=("<style>.cr-ctl{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:6px 0}.cr-ctl button{font:13px system-ui,sans-serif;padding:3px 10px;border:1px solid #ccc;background:#fff;border-radius:6px;cursor:pointer}"
     ".cr-ctl button.on{background:#1a73e8;color:#fff;border-color:#1a73e8}.cr-ban{border:1px solid #f0c36d;background:#fff8e1;border-radius:8px;padding:6px 10px;margin:6px 0}"
     ".cr-ban li{margin:2px 0}.cr-cd{font-variant-numeric:tabular-nums;white-space:nowrap}.cr-dim{opacity:.5}.cr-up{color:#137333;font-weight:600}.cr-dn{color:#b3261e;font-weight:600}"
     "tr.cr-hot td{animation:crp 1s infinite alternate}@keyframes crp{from{background:#fff3cd}to{background:#ffcc80}}</style>")
# One script for every copy of the tab (US and India panes): state in localStorage, every copy kept in sync, 1 s tick.
JS=("<script>(function(){var K='stockdesk-cr-mkt',Q='stockdesk-cr-quiet',HOT="+str(HOT_MIN)+"*60000;"
    "function g(k,d){try{return localStorage.getItem(k)||d}catch(x){return d}}function s(k,v){try{localStorage.setItem(k,v)}catch(x){}}"
    "function all(q){return [].slice.call(document.querySelectorAll(q))}"
    "function fmt(d){var m=Math.floor(d/60000),dd=Math.floor(m/1440),h=Math.floor(m%1440/60),mi=m%60,sec=Math.floor(d/1000)%60;"
    "return dd>0?dd+'d '+h+'h '+mi+'m':h>0?h+'h '+mi+'m':mi+'m '+(sec<10?'0':'')+sec+'s'}"
    "function tick(){var now=Date.now(),q=g(Q,'0')==='1',hot=0;all('.cr-cd').forEach(function(c){var t=Date.parse(c.getAttribute('data-t')),d=t-now,"
    "ah=c.getAttribute('data-ah')==='1',tr=c.closest('tr');if(isNaN(t))return;c.textContent=d>0?fmt(d):(d>-3600000?'out now':'passed');"
    "var h=d>0&&d<=HOT&&!(q&&ah);if(tr)tr.classList.toggle('cr-hot',h);if(h&&tr&&tr.style.display!=='none')hot++});"
    "var b=document.title.replace(/^\u23f0 /,'');document.title=hot?'\u23f0 '+b:b}"
    "function apply(){var m=g(K,'both'),q=g(Q,'0')==='1';all('.cr-mkt button').forEach(function(b){b.classList.toggle('on',b.getAttribute('data-v')===m)});"
    "all('.cr-quiet').forEach(function(c){c.checked=q});all('.cr-row').forEach(function(r){var tr=r.closest('tr');if(!tr)return;"
    "tr.style.display=(m==='both'||m===r.getAttribute('data-m').toLowerCase())?'':'none';tr.classList.toggle('cr-dim',q&&r.getAttribute('data-ah')==='1')});tick()}"
    "all('.cr-mkt button').forEach(function(b){if(b.dataset.crB)return;b.dataset.crB='1';b.addEventListener('click',function(){s(K,b.getAttribute('data-v'));apply()})});"
    "all('.cr-quiet').forEach(function(c){if(c.dataset.crB)return;c.dataset.crB='1';c.addEventListener('change',function(){s(Q,c.checked?'1':'0');apply()})});apply();if(!window.__crInit){window.__crInit=1;setInterval(tick,1000)}})();</script>")
CONTROLS=("<div class=cr-ctl><span class=cr-mkt><button data-v=us>US only</button> <button data-v=in>India only</button> <button data-v=both class=on>Both</button></span>"
          f"<label><input type=checkbox class=cr-quiet> Quiet: mute after-close pings (dims those rows)</label>"
          f"<span class=note>Rows pulse when an event is {HOT_MIN} min away or less.</span></div>")
def banner(D,ok,today):
    b=(D or {}).get('banner')
    if not b: return ''
    items=[i for i in b.get('items') or [] if ok(i)]
    if not items: return ''
    stale='' if b.get('date')==today else f" <span class=note>(as of {e(b.get('date'))}, not updated since)</span>"
    li=''.join(f"<li>{e(i['text'])} <span class=note>{links(i.get('sources'))}</span></li>" for i in items)
    return f"<div class=cr-ban><b>{e(b.get('title','Moving the index today'))}</b>{stale}<ul>{li}</ul></div>"
def render(D,table,guest=False,held=(),held_names=(),root=ROOT,today=None):
    if not D: return "<h2>Catalyst radar</h2><p class=note>No catalyst file yet.</p>"
    today=today or datetime.now(HEL).date().isoformat()
    ok=(lambda r: not _hits(_txt(r),held,held_names)) if guest else (lambda r: True)
    rows=[dict(tkh=tk(r,root),wh=f"{e(when(r['at']))}<br><span class=note>{e(r.get('timing',''))}</span>",evh=ev(r),
               cd=f"<span class=cr-cd data-t='{e(r['at'])}' data-ah={1 if r.get('ah') else 0}>{e(when(r['at']))}</span>",
               mv=move(r),last=r.get('last') or 'not verified',src=links(r.get('sources'))) for r in upcoming(D,today) if ok(r)]
    out=[CSS,f"<h2>Catalyst radar: earnings, IPO listings and macro</h2><div class=note>As of {e(D['as_of'])}. Research snapshot with a source on every row; "
         "times shown in Helsinki time. Nearest event day on top; past days drop off on each run. Display only: not used by the rules, ranking or alerts.</div>",
         REFRESH_BTN,banner(D,ok,today),CONTROLS,
         table(rows,['tkh','wh','evh','cd','mv','last','src'],['ticker · latest price','when (Helsinki)','headline / event','countdown','expected move (good / bad news)','last report → reaction','source'],nolink=True,raw=('tkh','wh','evh','cd','mv','src')),
         f"<div class=note><span class='tag no'>Caution</span> {e(D['caution']['text'])}</div>"
         "<div class=note>This is a second opinion, not personalised advice. General guidance only; nothing here trades.</div>",JS]
    return ''.join(out)
