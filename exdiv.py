"""Upcoming ex-dividend dates (display only, RULES.md 13.3). Daily cache (CACHE_H), its own 'updated' stamp.
US: Nasdaq dividend calendar (api.nasdaq.com/api/calendar/dividends?date=..., free, no key), one call per weekday for the next DAYS days.
India: NSE corporate actions (subject = dividend), best effort: NSE refuses some networks; then India shows Yahoo's date only.
Check: the amount is compared with the Yahoo annual dividend rate in data/dividends.json (US: Nasdaq's indicated annual dividend
within 20%, or the payment x 1/2/4/12 within 20%; India: the payment between 5% and 150% of the annual rate). An amount that fails
is not shown ('–⚠', reason in the cell title); an ex-date more than 3 days from Yahoo's is flagged ⚠. Writes data/exdiv.json."""
import datetime as dt, json, os, re, time
ROOT=os.path.dirname(os.path.abspath(__file__)); OUT=f"{ROOT}/data/exdiv.json"
CACHE_H=20; DAYS=30; TOL=0.2; MAX_CONSEC_FAIL=3
UA={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36','Accept':'application/json'}
NASDAQ="https://api.nasdaq.com/api/calendar/dividends?date={}"
NSE_HOME="https://www.nseindia.com/"; NSE_API="https://www.nseindia.com/api/corporates-corporateActions?index=equities&subject=dividend"

def _make_session():
    """Return a curl_cffi Chrome-impersonating session when installed (avoids Akamai TLS hangs), else requests.Session."""
    try:
        from curl_cffi import requests as creq
        return creq.Session(impersonate="chrome"), True
    except Exception:
        import requests
        return requests.Session(), False

def mdY(s):
    try: return dt.datetime.strptime(s,'%m/%d/%Y').date()
    except Exception: return None
def parse_nasdaq(rows):
    """Nasdaq calendar rows -> {symbol: {'ex','amount','annual','pay'}} (symbols in Yahoo style, BRK.B -> BRK-B)."""
    out={}
    for r in rows or []:
        ex=mdY(r.get('dividend_Ex_Date') or ''); sym=str(r.get('symbol') or '').strip().replace('.','-').replace('/','-')
        if not ex or not sym: continue
        try: amt=float(r.get('dividend_Rate'))
        except (TypeError,ValueError): amt=None
        try: ann=float(r.get('indicated_Annual_Dividend'))
        except (TypeError,ValueError): ann=None
        out[sym]={'ex':str(ex),'amount':amt,'annual':ann,'pay':str(mdY(r.get('payment_Date') or '') or '') or None}
    return out
def parse_nse(items,today,days=DAYS+15):
    """NSE corporate-action rows -> {'SYM.NS': {'ex','amount'}} for dividends with an ex-date in [today, today+days]."""
    out={}
    for a in items or []:
        sub=str(a.get('subject','')); 
        if 'dividend' not in sub.lower(): continue
        try: ex=dt.datetime.strptime(a.get('exDate') or '','%d-%b-%Y').date()
        except Exception: continue
        if not today<=ex<=today+dt.timedelta(days=days): continue
        amt=sum(float(x.replace(',','')) for x in re.findall(r'(?:Rs\.?|Re\.?|₹|INR)\s*([\d,]*\.?\d+)',sub,flags=re.I)) or None   # interim + special in one line are added
        t=f"{a.get('symbol')}.NS"
        if t in out and out[t]['ex']==str(ex) and amt: out[t]['amount']=(out[t]['amount'] or 0)+amt
        else: out[t]={'ex':str(ex),'amount':amt,'subject':sub[:120]}
    return out
def check(e,y,market):
    """e: calendar entry; y: dividends.json row (Yahoo). Returns (amount_ok: True/False/None, date_note or None)."""
    rate=(y or {}).get('rate'); amt=e.get('amount'); ok=None
    if amt and rate:
        if market=='US':
            ok=bool((e.get('annual') and abs(e['annual']/rate-1)<=TOL) or any(abs(amt*k/rate-1)<=TOL for k in (1,2,4,12)))
        else: ok=0.05*rate<=amt<=1.5*rate
    yx=(y or {}).get('next_ex'); note=None
    if yx and abs((dt.date.fromisoformat(yx)-dt.date.fromisoformat(e['ex'])).days)>3: note=f"Yahoo says {yx}"
    return ok,note

def fetch_us(today,get=None,log=print,sleep=time.sleep,max_consec_fail=MAX_CONSEC_FAIL):
    if get is None:
        s,is_cffi=_make_session()
        hdrs={'Accept':'application/json'} if is_cffi else UA
        get=lambda u: s.get(u,headers=hdrs,timeout=10)
    out={}; ok=0; consec_fail=0; days=[today+dt.timedelta(days=i) for i in range(DAYS+1)]
    for d in days:
        if d.weekday()>=5: continue
        try:
            r=get(NASDAQ.format(d))
            if getattr(r,'status_code',200)!=200: raise ValueError(f"HTTP {r.status_code}")
            rows=((r.json().get('data') or {}).get('calendar') or {}).get('rows') or []
            out.update({k:v for k,v in parse_nasdaq(rows).items() if k not in out}); ok+=1; consec_fail=0; sleep(0.3)
        except Exception as ex:
            consec_fail+=1
            log(f"exdiv: Nasdaq {d} failed ({type(ex).__name__})")
            if consec_fail>=max_consec_fail:
                log(f"exdiv: Nasdaq aborted after {consec_fail} consecutive failures")
                break
    return out,ok
def fetch_in(today,log=print):
    s,is_cffi=_make_session()
    H_home={'Accept':'text/html,application/xhtml+xml'} if is_cffi else dict(UA,Referer='https://www.nseindia.com/companies-listing/corporate-filings-actions')
    H_api={'Accept':'application/json','Referer':'https://www.nseindia.com/companies-listing/corporate-filings-actions'} if is_cffi else dict(UA,Referer='https://www.nseindia.com/companies-listing/corporate-filings-actions')
    s.get(NSE_HOME,headers=H_home,timeout=15)
    rng=f"&from_date={today:%d-%m-%Y}&to_date={today+dt.timedelta(days=DAYS+15):%d-%m-%Y}"   # ex-date window; the bare call lists only recent announcements
    out={}; ok=False; status=None
    for u in (NSE_API+rng,NSE_API):
        r=s.get(u,headers=H_api,timeout=15); status=r.status_code
        if r.status_code!=200: continue
        ok=True; out.update({k:v for k,v in parse_nse(r.json(),today).items() if k not in out})
    if not ok: raise ValueError(f"HTTP {status}")
    return out

def run(log=print,now=None):
    now=now or dt.datetime.now(dt.timezone.utc); today=now.date()
    try: old=json.load(open(OUT))
    except Exception: old={}
    fresh=lambda m: (old.get(m) or {}).get('at') and (now-dt.datetime.fromisoformat(old[m]['at'])).total_seconds()<CACHE_H*3600 and old[m].get('status')=='ok'
    res=dict(old)
    if not fresh('US'):
        items,ok=fetch_us(today,log=log)
        res['US']={'at':now.isoformat(timespec='minutes'),'status':'ok' if ok else 'failed','items':items if ok else (old.get('US') or {}).get('items',{}),
                   'source':'Nasdaq dividend calendar'} 
    if not fresh('IN'):
        try: res['IN']={'at':now.isoformat(timespec='minutes'),'status':'ok','items':fetch_in(today,log),'source':'NSE corporate actions'}
        except Exception as ex:
            log(f"exdiv: NSE unavailable ({type(ex).__name__}: {str(ex)[:40]})")
            res['IN']={'at':now.isoformat(timespec='minutes'),'status':'failed','items':{},'source':'NSE corporate actions (fetch failed)'}
    for m in ('US','IN'):   # drop past ex-dates kept from an older run
        it=(res.get(m) or {}).get('items') or {}; res.setdefault(m,{})['items']={k:v for k,v in it.items() if v.get('ex') and v['ex']>=str(today)}
    json.dump(res,open(OUT,'w'))
    log(f"exdiv: US {res['US'].get('status')} {len(res['US']['items'])} upcoming, India {res['IN'].get('status')} {len(res['IN']['items'])}")
def load(root=ROOT):
    try: return json.load(open(f"{root}/data/exdiv.json"))
    except Exception: return {}
def cell(X,t,y,market):
    """('2026-12-11 · 1.90', title or None) for the dividends table: calendar first (checked), else Yahoo's next ex-date."""
    e=((X or {}).get(market) or {}).get('items',{}).get(t if market=='IN' else t.replace('.','-'))
    if not e: return ((y or {}).get('next_ex'),None)
    ok,note=check(e,y,market); s=e['ex']
    if ok: s+=f" · {e['amount']:,.2f}"
    elif ok is False: s+=" · –⚠"
    if note: s+=" ⚠"
    why=[]
    if ok is False: why.append(f"amount {e['amount']} not consistent with the Yahoo annual rate {(y or {}).get('rate')}: hidden")
    if note: why.append(note)
    return s,('; '.join(why) or None)
if __name__=='__main__':
    from common import log
    try: run(log=log)
    except Exception as ex: log(f"exdiv skipped: {type(ex).__name__}")
