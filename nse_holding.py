"""NSE promoter holding and pledge (free, no key; reachable from GitHub runners, not from every network). One request per name,
refreshed weekly within a per-run budget; kept in the fundamentals cache (RULES.md 16). Display only."""
import datetime as dt, time
PLEDGE="https://www.nseindia.com/api/corporate-pledgedata?index=equities&symbol={}"
HOME="https://www.nseindia.com/"; REF="https://www.nseindia.com/companies-listing/corporate-filings-pledged-data"
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36','Accept':'application/json'}
BUDGET=200; MAX_AGE_DAYS=7; MAX_EMPTY_STREAK=15

def _make_session():
    """Return (session, is_cffi) using curl_cffi Chrome impersonation when installed for NSE Akamai cookies."""
    try:
        from curl_cffi import requests as creq
        return creq.Session(impersonate="chrome"), True
    except Exception:
        import requests
        return requests.Session(), False

def _f(x):
    try: return float(str(x).strip())
    except Exception: return None
def parse(j):
    """pledgedata JSON -> {'pledge': share of promoter holding pledged (0-1), 'promoter': promoter holding (0-1), 'shp': quarter} or None.
    Held (None) unless the stated pledge % matches pledged / promoter shares within 0.5pp and both are in range."""
    d=(j or {}).get('data') or []
    if not d: return None
    x=d[0]; pp,ph=_f(x.get('percPromoterShares')),_f(x.get('percPromoterHolding'))
    n,tot=_f(x.get('totPromoterShares')),_f(x.get('totPromoterHolding'))
    if pp is None or ph is None or not 0<=pp<=100 or not 0<=ph<=100: return None
    if tot and n is not None and abs(n/tot*100-pp)>0.5: return None   # the record disagrees with itself
    if ph==0: pp=0.0
    return {'pledge':pp/100,'promoter':ph/100,'shp':x.get('shp')}
def fetch(tickers,cache,now,log=print,budget=BUDGET,session=None,sleep=time.sleep):
    """{ticker: parsed} for India tickers (TCS.NS); refreshes at most `budget` stale names per run, keeps the rest from cache."""
    out={}; todo=[]
    for t in tickers:
        p=(cache.get(t) or {}).get('nse')
        if p and (now-dt.datetime.fromisoformat(p['at'])).days<MAX_AGE_DAYS: out[t]=p
        else: todo.append(t)
    if not todo: return out
    if session is None:
        s,is_cffi=_make_session()
    else:
        s,is_cffi=session,False
    H_home={'Accept':'text/html,application/xhtml+xml'} if is_cffi else dict(UA,Referer=REF)
    H_api={'Accept':'application/json','Referer':REF} if is_cffi else dict(UA,Referer=REF)
    try: s.get(HOME,headers=H_home,timeout=15)
    except Exception: pass
    ok=bad=parsed_ok=0
    for t in todo[:budget]:
        try:
            sleep(0.3); r=s.get(PLEDGE.format(t.replace('.NS','')),headers=H_api,timeout=15)
            if r.status_code!=200: bad+=1; continue
            p=parse(r.json()); ok+=1
            if p is None:
                if ok>=MAX_EMPTY_STREAK and parsed_ok==0:
                    log(f"nse holding: {ok} consecutive empty payloads — stopping early")
                    break
                continue
            parsed_ok+=1
            p['at']=now.isoformat(); out[t]=p; cache.setdefault(t,{})['nse']=p
        except Exception: bad+=1
        if bad>=10 and ok==0: break   # blocked: stop early
    log(f"nse holding: {ok} fetched, {bad} failed, {len(out)} with pledge data")
    return out
