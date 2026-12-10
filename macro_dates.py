"""Market-moving dates box (display only; RULES.md 17). Short, high-impact list: FOMC decisions and minutes, US CPI, US PCE,
US jobs report, ECB decisions, euro area flash HICP, RBI MPC decisions, India CPI. Weekly: the official pages are re-read
when the cache is over 7 days old; a page that fails keeps its last good copy, and with no copy the committed schedule
(config/macro_dates.yaml, checked against the official pages) is used and the box says so. Every live date is
cross-checked against the committed schedule; dates are also sanity-checked (weekday, cadence, no duplicates, not past).
Suspect dates are shown with ⚠. Writes data/macro_dates.json; the page shows the next 30 days in Helsinki time."""
import datetime as dt, html, json, os, re, sys
from zoneinfo import ZoneInfo
import yaml
from common import ROOT, log
HEL=ZoneInfo('Europe/Helsinki'); CACHE=f"{ROOT}/data/macro_dates.json"; MAX_AGE=7; WINDOW=30
CFG=lambda: yaml.safe_load(open(f"{ROOT}/config/macro_dates.yaml"))
URL={'fed':'https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm',
     'bls_cpi':'https://www.bls.gov/schedule/news_release/cpi.htm','bls_jobs':'https://www.bls.gov/schedule/news_release/empsit.htm',
     'bea':'https://www.bea.gov/news/schedule/ics/online-calendar-subscription.ics','bea_json':'https://apps.bea.gov/API/signup/release_dates.json',
     'ecb':'https://www.ecb.europa.eu/press/calendars/mgcgc/html/index.en.html','ecb_hicp':'https://www.ecb.europa.eu/press/calendars/statscal/ges/html/sthicp.en.html',
     'rbi':'https://www.rbi.org.in/scripts/BS_PressReleaseDisplay.aspx?prid=62422'}
SRC_KINDS={'fed':['fomc'],'bls_cpi':['cpi_us'],'bls_jobs':['jobs_us'],'bea':['pce_us'],'bea_json':['pce_us'],'ecb':['ecb'],'ecb_hicp':['hicp_ea'],'rbi':['rbi']}
LIVE_KINDS={k for v in SRC_KINDS.values() for k in v}
MON={m:i+1 for i,m in enumerate(['jan','feb','mar','apr','may','jun','jul','aug','sep','oct','nov','dec'])}
text=lambda s: re.sub(r'\s+',' ',html.unescape(re.sub(r'<[^>]+>',' ',s)))

# ---- parsers (pure): each returns {kind: [(YYYY-MM-DD, HH:MM or None)]}
def parse_fed(s):
    """Decision = day 2 of each meeting ('April/May 30-1' ends in May)."""
    t=text(s); out=set(); M='January|February|March|April|May|June|July|August|September|October|November|December'
    for m in re.finditer(r'(20\d\d) FOMC Meetings(.*?)(?=20\d\d FOMC Meetings|$)',t):
        for a,b,d in re.findall(rf'\b({M})(?:/({M}))? \d{{1,2}}-(\d{{1,2}})(?!\d|, 20)\*?',m.group(2)):   # ', 2028' = the next year's note
            out.add((dt.date(int(m.group(1)),MON[(b or a)[:3].lower()],int(d)).isoformat(),'14:00'))
    return {'fomc':sorted(out)}
def parse_bls(s,kind):
    return {kind:sorted({(dt.date(int(y),MON[m.lower()],int(d)).isoformat(),f"{(int(h)%12)+(12 if ap=='PM' else 0):02d}:{mi}")
                         for m,d,y,h,mi,ap in re.findall(r'([A-Z][a-z]{2})\.? (\d{1,2}), (20\d\d) (\d\d):(\d\d) (AM|PM)',text(s))})}
def parse_bea_ics(s):
    s=s.replace('\r\n ','').replace('\n ',''); out=set()
    for e in re.findall(r'BEGIN:VEVENT(.*?)END:VEVENT',s,re.S):
        if 'Personal Income and Outlays' in e and (m:=re.search(r'DTSTART[^:\n]*:(\d{8}T\d{4})\d\dZ',e)):
            x=dt.datetime.strptime(m.group(1),'%Y%m%dT%H%M').replace(tzinfo=dt.timezone.utc).astimezone(ZoneInfo('America/New_York'))
            out.add((x.date().isoformat(),x.strftime('%H:%M')))
    return {'pce_us':sorted(out)}
def parse_bea_json(s):
    d=json.loads(s); k=next((k for k in d if k.startswith('Personal Income and Outlays')),None); out=set()
    for v in (d.get(k) or {}).get('release_dates',[]):
        x=dt.datetime.fromisoformat(v).astimezone(ZoneInfo('America/New_York')); out.add((x.date().isoformat(),x.strftime('%H:%M')))
    return {'pce_us':sorted(out)}
def parse_ecb(s):
    return {'ecb':sorted({(f"{y}-{m}-{d}",'14:15') for d,m,y in re.findall(r'(\d\d)/(\d\d)/(20\d\d) Governing Council of the ECB: monetary policy meeting [^()]*\(Day 2\)',text(s))})}
def parse_ecb_hicp(s):   # the ECB's seasonally adjusted flash is the same day as Eurostat's flash (11:00 CET)
    return {'hicp_ea':sorted({(f"{y}-{m}-{d}",'11:00') for d,m,y in re.findall(r'(\d\d)/(\d\d)/(20\d\d) \d\d:\d\d :? ?Euro area seasonally adjusted HICP flash',text(s))})}
def parse_rbi(s):
    return {'rbi':sorted({(dt.date(int(y),MON[mo[:3].lower()],int(d)).isoformat(),'10:00')
                          for mo,d,y in re.findall(r'(January|February|March|April|May|June|July|August|September|October|November|December) [\d, ]*?(?:and|-) ?(\d{1,2}),? (20\d\d)',text(s))})}
PARSE={'fed':parse_fed,'bls_cpi':lambda s:parse_bls(s,'cpi_us'),'bls_jobs':lambda s:parse_bls(s,'jobs_us'),'bea':parse_bea_ics,'bea_json':parse_bea_json,
       'ecb':parse_ecb,'ecb_hicp':parse_ecb_hicp,'rbi':parse_rbi}

def committed(c):
    out={k:[(d,c['kinds'][k]['time'],'committed') for d in v] for k,v in c['dates'].items()}
    for k,v in (c.get('rule') or {}).items(): out.setdefault(k,[]).extend((d,c['kinds'][k]['time'],'rule') for d in v)
    return out
def minutes(fomc):   # Fed practice: minutes three weeks after each decision, 2:00 p.m. ET
    return [((dt.date.fromisoformat(d)+dt.timedelta(21)).isoformat(),'14:00','rule') for d,_,_ in fomc]

def merge(c,live,today):
    """live: {kind: {'dates':[(d,t)], 'src': name}} from readable pages (a kind missing = page unreadable).
    Returns rows {k,d,t,how,chk,note}: how = live | committed | rule; chk = ok | warn."""
    com=committed(c); rows=[]
    for k in c['kinds']:
        if k=='fomc_min': continue
        cd={d:(t,h) for d,t,h in com.get(k,[])}
        if k in live and live[k]['dates']:
            L=dict(live[k]['dates']); lo,hi=min(L),max(L)
            for d,t in L.items():
                if d in cd: rows.append(dict(k=k,d=d,t=t,how='live',chk='ok',note='matches committed schedule'))
                else:
                    near=[x for x in cd if abs((dt.date.fromisoformat(x)-dt.date.fromisoformat(d)).days)<=12]
                    rows.append(dict(k=k,d=d,t=t,how='live',chk='warn' if near else 'ok',note=f"committed schedule says {near[0]}" if near else 'new on the official page'))
            for d,(t,h) in cd.items():   # on the committed list inside the live page's range but not on the live page
                if lo<=d<=hi and d not in L and not any(abs((dt.date.fromisoformat(x)-dt.date.fromisoformat(d)).days)<=12 for x in L):
                    rows.append(dict(k=k,d=d,t=t,how=h,chk='warn',note='not on the live official page'))
        else:
            rows+=[dict(k=k,d=d,t=t,how=h,chk='ok',note=('official page not readable: committed schedule' if k in LIVE_KINDS else 'committed official calendar') if h=='committed' else 'publisher practice') for d,(t,h) in cd.items()]
    fomc=sorted((r['d'],r['t'],r['how']) for r in rows if r['k']=='fomc' and r['chk']=='ok')
    rows+=[dict(k='fomc_min',d=d,t=t,how='rule',chk='ok',note='3 weeks after the decision') for d,t,_ in minutes(fomc)]
    return sanity(c,rows,today)
def sanity(c,rows,today):
    """Weekday, no duplicates, plausible gap to the neighbouring date of the same kind; past dates dropped."""
    seen=set(); out=[]
    for r in sorted(rows,key=lambda r:(r['k'],r['d'],r['chk']!='ok')):
        if (r['k'],r['d']) in seen: continue
        seen.add((r['k'],r['d'])); out.append(r)
    for k in c['kinds']:
        ds=[r for r in out if r['k']==k]; lo,hi=c['kinds'][k]['gap']
        for i,r in enumerate(ds):
            d=dt.date.fromisoformat(r['d'])
            if d.weekday()>=5: r['chk']='warn'; r['note']='falls on a weekend'
            gaps=[abs((dt.date.fromisoformat(x['d'])-d).days) for x in ds[max(0,i-1):i+2] if x is not r]
            if gaps and min(gaps)<lo*0.6: r['chk']='warn'; r['note']=f"only {min(gaps)} days from the neighbouring date"
    return [r for r in out if r['d']>=today.isoformat()]

def window(rows,c,now,days=WINDOW):
    """Rows in the next `days` days with the Helsinki date/time; an event whose time has passed today is dropped."""
    out=[]
    for r in rows:
        tz=ZoneInfo(c['kinds'][r['k']]['tz']); h,m=map(int,(r['t'] or '00:00').split(':'))
        at=dt.datetime.fromisoformat(r['d']).replace(hour=h,minute=m,tzinfo=tz).astimezone(HEL)
        if now<=at<=now+dt.timedelta(days): out.append(dict(r,local=at.strftime('%a %d %b %H:%M'),at=at.isoformat()))
    return sorted(out,key=lambda r:r['at'])

def fetch(get,now,old=None):
    """Read every official page; a failed page keeps its last good copy from `old`."""
    old=old or {}; src={}
    for name,u in URL.items():
        try:
            p=PARSE[name](get(u)); n=sum(len(v) for v in p.values())
            if not n: raise ValueError('no dates')
            src[name]=dict(ok=True,at=now,dates={k:v for k,v in p.items()})
        except Exception as ex:
            prev=(old.get('sources') or {}).get(name) or {}
            src[name]=dict(prev,ok=False,error=type(ex).__name__,tried=now)
    return src
def live_from(src):
    live={}
    for name,s in src.items():
        for k,v in (s.get('dates') or {}).items():
            if v and k not in live: live[k]=dict(dates=[tuple(x) for x in v],src=name)
    return live
def bea_agree(src):   # PCE: BEA calendar file vs BEA release-dates JSON (two official files)
    a=set(map(tuple,(src.get('bea',{}).get('dates') or {}).get('pce_us',[]))); b=set(map(tuple,(src.get('bea_json',{}).get('dates') or {}).get('pce_us',[])))
    return None if not a or not b else {d for d,_ in a}^{d for d,_ in b}

def run(now=None,get=None):
    import requests
    now=now or dt.datetime.now(HEL); c=CFG()
    old=json.load(open(CACHE)) if os.path.exists(CACHE) else {}
    age=(now-dt.datetime.fromisoformat(old['fetched'])).days if old.get('fetched') else 99
    if age>=MAX_AGE or os.environ.get('MACRO_FORCE'):
        get=get or (lambda u: requests.get(u,timeout=20,headers={'User-Agent':'Mozilla/5.0 (compatible; stock-desk)'}).text)
        src=fetch(get,now.isoformat(timespec='minutes'),old); fetched=now.isoformat(timespec='minutes')
    else: src,fetched=old['sources'],old['fetched']
    rows=merge(c,live_from(src),now.date())
    diff=bea_agree(src)
    for r in rows:
        if r['k']=='pce_us' and diff and r['d'] in diff: r['chk']='warn'; r['note']='BEA calendar and BEA release-dates file differ'
    json.dump(dict(fetched=fetched,verified=c['verified'],sources=src,rows=rows),open(CACHE,'w'),indent=1)
    log(f"macro dates: {sum(1 for s in src.values() if s.get('ok'))}/{len(src)} official pages read; {len(window(rows,c,now))} dates in the next {WINDOW} days")


def probe():   # report-only reachability check from a runner (probe.yml): prints counts only
    import requests
    for n,u in URL.items():
        try: r=requests.get(u,timeout=20,headers={'User-Agent':'Mozilla/5.0 (compatible; stock-desk)'}); p=PARSE[n](r.text); print('macro',n,r.status_code,{k:len(v) for k,v in p.items()})
        except Exception as ex: print('macro',n,'FAILED (report only)',type(ex).__name__,str(ex)[:60])

if __name__=='__main__': probe() if '--probe' in sys.argv else run()
