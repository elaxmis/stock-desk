"""2027 IPO calendar tab (display only): a static research snapshot from config/ipo_calendar_2027.yaml (as of 15 Dec 2026).
Not fetched, not used by the rules, the ranking, alerts or the backtest. Guest page: rows naming an owner holding are left out."""
import html, os, urllib.parse, yaml
from common import ROOT, TV_CHART
from guest_view import _hits
e=lambda s: html.escape(str(s))
PATH=f"{ROOT}/config/ipo_calendar_2027.yaml"
# Same Refresh as the top of the page: clicks its button (#rf), which POSTs to /api/refresh (functions/api/refresh.js starts
# stock-desk.yml server-side; no token in the page). A run updates the listed prices that are in the price cache; the research rows are static.
REFRESH_BTN=("<p><button class=lo style='float:none;cursor:pointer' onclick=\"var b=document.getElementById('rf');if(b){b.click();window.scrollTo(0,0)}\">Refresh now</button>"
             " <span class=note>Starts the same dashboard update as the Refresh button at the top (status shows there).</span></p>")
def last_close(t,root=ROOT):
    """(close, 'YYYY-MM-DD') from the run's own price cache (s1_universe.py), or None."""
    f=f"{root}/data/{t}.parquet"
    if not os.path.exists(f): return None
    try:
        import pandas as pd
        c=pd.read_parquet(f)['Close'].dropna()
        return (float(c.iloc[-1]),str(c.index[-1])[:10]) if len(c) and c.iloc[-1]>0 else None
    except Exception: return None
def live(r,root=ROOT):
    """Already-listed row with the cached close when it is newer than the snapshot date."""
    lc=last_close(r['px'],root) if r.get('px') else None
    if not lc or lc[1]<=str(r.get('latest_date','')): return r
    c,d=lc; n=r.get('issue_num')
    return dict(r,latest=f"${c:,.2f} ({d}, last close, run price cache)",vs_issue=f"{(c/n-1)*100:+.0f}%" if n else r.get('vs_issue'))
def load(path=PATH):
    return yaml.safe_load(open(path)) if os.path.exists(path) else None
def _txt(r):
    """All text of a row, links included, for the guest filter."""
    return ' '.join(str(v) for k,v in r.items() if k!='sources')+' '+' '.join(f"{s['name']} {s['url']}" for s in r.get('sources') or [])
def links(srcs):
    return ' · '.join(f'<a href="{e(s["url"])}" target=_blank rel=noopener>{e(s["name"])}</a>' for s in srcs or []) or '–'
def render(D,table,guest=False,held=(),held_names=(),root=ROOT):
    if not D: return "<h2>2027 IPO calendar</h2><p class=note>No calendar file yet.</p>"
    ok=(lambda r: not _hits(_txt(r),held,held_names)) if guest else (lambda r: True)
    out=[f"<h2>2027 IPO calendar: India, US and global</h2><div class=note>As of {e(D['as_of'])}. Research snapshot, not live data; "
         "confirmed dates where they exist, otherwise <b>tentative</b> windows with their basis. Display only: not used by the rules, ranking or alerts.</div>",
         REFRESH_BTN+f"<p>{e(D['headline'])}</p>","<h3>2027 timeline</h3>"]
    for t in D['timeline']:
        rows=[dict(r) for r in t['rows'] if ok(r)]
        out.append(f"<h4>{e(t['period'])}</h4>"+table(rows,['when','what','detail','status'],['when','company / event','detail','status'],nolink=True))
    out.append(f"<h3>Pipeline by market</h3><div class=note>{e(D['confidence_note'])}</div>")
    cols=['company','exchange','sector','size','status','timing','confidence','price','src']
    hdr=['company','exchange','sector','size / valuation','status','2027 timing','confidence','price signal (type, date)','source']
    for m,rows in D['pipeline'].items():
        rows=[dict(r,src=links(r.get('sources'))) for r in rows if ok(r)]
        out.append(f"<h4>{e(m)}</h4>"+table(rows,cols,hdr,nolink=True,raw=('src',)))
    def co(r):
        if not r.get('tv'): return e(r['company'])
        return f'<a class=tk href="{e(TV_CHART+urllib.parse.quote(r["tv"],safe="."))}" target=_blank rel=noopener>{e(r["company"])}</a>'
    lr=[dict(r,co=co(r),src=links(r.get('sources'))) for r in (live(x,root) for x in D['listed']) if ok(r)]
    out.append("<h3>Already listed in late 2026: issue price vs now</h3><div class=note>Latest prices marked 'run price cache' update on every run from this desk's own price cache (date shown); the other rows are as dated.</div>"+table(lr,['co','listing','issue','latest','vs_issue','src'],['company','listing','issue price','latest price (date)','vs issue','source'],nolink=True,raw=('co','src')))
    c=D['caution']; cs=[s for s in c.get('sources') or [] if not guest or not _hits(f"{s['name']} {s['url']}",held,held_names)]
    out.append(f"<div class=note><span class='tag no'>Caution</span> {e(c['text'])}"+(f" Source: {links(cs)}." if cs else '')+"</div>"
               "<div class=note>This is a second opinion, not personalised advice. General guidance only; nothing here trades.</div>")
    return ''.join(out)
