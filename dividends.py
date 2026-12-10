"""Dividends & buybacks tab data (display only; never used by the rules, ranking or alerts). RULES.md 13.
Free sources, no keys: Yahoo via yfinance (info, dividend history, quarterly cash flow, share counts); NSE corporate actions
for India buyback offers (best effort; 'limited data' when NSE refuses). Weekly: each ticker is refetched when its entry is
over 7 days old, at most BUDGET per run (stalest first), so normal runs stay fast. Writes data/dividends.json."""
import datetime as dt, json, os, re, time
from concurrent.futures import ThreadPoolExecutor
ROOT=os.path.dirname(os.path.abspath(__file__)); OUT=f"{ROOT}/data/dividends.json"
WEEK_DAYS=7; BUDGET=int(os.environ.get('DIV_BUDGET','200')); WORKERS=4; PAUSE=2; CHUNK=60
MAX_YIELD=25.0; XCHECK=10.0; MAX_BB_YIELD=30.0           # checks: yield over 25% or yield vs annual dividend / price off by >10% -> hidden
TRAP_YIELD=10.0; TRAP_PAYOUT=100.0    # possible yield trap flags

def growth(divs,today):
    """From a dividend history (pd.Series by ex-date): consecutive years of dividend growth, 5-year growth %/yr, a cut in the
    last 2 years (cut_in), last ex-date. Growth uses the median payment per calendar year. The cut flag uses cut_in()."""
    if divs is None or len(divs)==0: return {'years':None,'cagr5':None,'cut2y':False,'last_ex':None}
    import statistics as st
    s=divs[divs>0]; dates=[d.date() if hasattr(d,'date') else d for d in s.index]; vals=[float(v) for v in s.values]
    by={}
    for d,v in zip(dates,vals): by.setdefault(d.year,[]).append(v)
    med={y:st.median(v) for y,v in by.items()}; last_full=today.year-1
    n=0
    for y in range(last_full,min(med)-1,-1):
        if y in med and (y-1) in med and med[y]>med[y-1]*1.001: n+=1
        else: break
    c5=round(((med[last_full]/med[last_full-5])**(1/5)-1)*100,1) if last_full in med and (last_full-5) in med else None
    return {'years':n,'cagr5':c5,'cut2y':cut_in(list(zip(dates,vals)),today),'last_ex':str(max(dates))}

CUT_V=2   # cut-rule version: rows from an older rule are refetched first and their old cut flag is not shown
CUT=0.85; SPIKE=1.25; SPECIAL=4.0; DRIFT=60; SUSPEND_DAYS=455
def cut_in(pay,today):
    """A real dividend cut in the last 2 years (RULES.md 13). pay = [(ex-date, amount)], split- and bonus-adjusted (Yahoo adjusts both).
    Dividend years run back from the latest ex-date (365 days each, 60 days' slack for drifting ex-dates), so no partial calendar
    year is compared. Payments on the same day are added. One-offs are left out: a payment over 4x the median of the company's
    other payments within 2 years (e.g. a year-end extra), and a payment over 1.25x both its same-season neighbours a year before
    and after is cut back to the larger one (a special folded into a regular payment). Cut = BOTH the year's total under 85% of
    the year before AND, pairing each payment one-to-one with the same-season payment about a year earlier (300-430 days), the
    paired later payments under 85% of the paired earlier ones. Checked for the latest year vs the one before, and that year vs
    the one before it if it ended in the last 2 years. So interim/final timing, one-off extras and gaps in Yahoo's history do not
    read as cuts. Also a cut: no payment for 15 months after paying in the 2 years before."""
    import statistics as st
    agg={}
    for d,v in pay:
        if v and v>0: agg[d]=agg.get(d,0.0)+float(v)
    if not agg: return False
    P=sorted(agg.items()); D=dt.timedelta; e=P[-1][0]
    if (today-e).days>SUSPEND_DAYS: return any(d>today-D(days=SUSPEND_DAYS+730) for d,_ in P)
    def near(d,sg,pool):
        c=[(abs(abs((d-x).days)-365),x) for x in pool if 300<=(d-x).days*sg<=430]
        return min(c)[1] if c else None
    reg={}
    for d,v in P:
        others=[w for x,w in P if x!=d and abs((x-d).days)<=730]
        if len(others)>=3 and v>SPECIAL*st.median(others): continue
        a,b=near(d,1,agg),near(d,-1,agg)
        reg[d]=max(agg[a],agg[b]) if a and b and v>SPIKE*max(agg[a],agg[b]) else v
    yr=lambda d:((e-d).days+DRIFT)//365
    def drop(k):
        now_=[d for d in reg if yr(d)==k]; prev=[d for d in reg if yr(d)==k+1]
        a=sum(reg[d] for d in now_); b=sum(reg[d] for d in prev)
        if b<=0 or a>=CUT*b: return False
        free=set(prev); x=y=0.0
        for d in sorted(now_,reverse=True):
            c=near(d,1,free)
            if c: free.discard(c); x+=reg[d]; y+=reg[c]
        return y>0 and x<CUT*y
    return bool(drop(0) or (e-D(days=365-DRIFT)>today-D(days=730) and drop(1)))

def ts_date(x):
    try: return dt.datetime.fromtimestamp(int(x),dt.timezone.utc).date() if x else None
    except Exception: return None

def row(t,info,divs,cf_ttm=None,sh_now=None,sh_1y=None,today=None):
    """One ticker's dividend + buyback row with the data checks applied (warn = reason a value is hidden)."""
    today=today or dt.date.today(); i=info or {}
    px=i.get('currentPrice') or i.get('regularMarketPrice') or i.get('previousClose')
    rate=i.get('dividendRate'); y=i.get('dividendYield'); pay=i.get('payoutRatio')
    y=float(y) if y is not None else None
    if y is not None and y<1 and rate and px and abs(y*100-rate/px*100)<abs(y-rate/px*100): y=y*100   # old yfinance: fraction, new: percent
    g=growth(divs,today); warn=[]
    if not px or px<=0: warn.append('price missing')
    if y is not None and y>MAX_YIELD: warn.append(f'yield {y:.1f}% over {MAX_YIELD:g}%')
    if pay is not None and pay<0: warn.append('negative payout ratio')
    if y and rate and px and px>0:
        calc=rate/px*100
        if abs(calc/y-1)*100>XCHECK: warn.append(f'yield {y:.2f}% vs dividend/price {calc:.2f}% (over {XCHECK:g}% apart)')
    bad=bool(warn)
    ex=ts_date(i.get('exDividendDate')); er=[d for d in (ts_date(i.get('earningsTimestampStart')),ts_date(i.get('earningsTimestamp'))) if d and d>=today]
    cash,debt=i.get('totalCash'),i.get('totalDebt'); mc=i.get('marketCap')
    bb=-cf_ttm if cf_ttm is not None and cf_ttm<0 else (0.0 if cf_ttm is not None else None)
    bby=round(bb/mc*100,2) if bb is not None and mc else None
    shc=round((sh_now/sh_1y-1)*100,2) if sh_now and sh_1y else None
    if bby is not None and bby>MAX_BB_YIELD and not (shc is not None and -shc>=bby/2):   # implausible unless the share count really fell
        warn.append(f'buyback yield {bby:.1f}% over {MAX_BB_YIELD:g}% without a matching share-count drop'); bby=None; bb=None
    trap=[]
    if not bad and y is not None:
        if y>TRAP_YIELD: trap.append(f'yield>{TRAP_YIELD:g}%')
        if pay is not None and pay*100>TRAP_PAYOUT: trap.append('payout>100%')
        if g['cut2y']: trap.append('cut in last 2y')
    return {'ticker':t,'price':px,'yield':None if bad else (round(y,2) if y else None),'rate':None if bad else rate,
            'payout':None if bad or pay is None else round(pay*100,1),'years':g['years'],'cagr5':g['cagr5'],'cut2y':g['cut2y'],
            'last_ex':g['last_ex'],'next_ex':str(ex) if ex and ex>=today else None,'next_earn':str(min(er)) if er else None,
            'pe':round(i['trailingPE'],1) if i.get('trailingPE') else None,'net_cash':(cash-debt) if cash is not None and debt is not None else None,
            'mcap':mc,'currency':i.get('currency'),'buyback':bb,'buyback_yield':bby,'shares_chg':shc,
            'shareholder_yield':round((0 if bad or not y else y)+bby,2) if bby is not None else None,'trap':trap,'warn':'; '.join(warn) or None,'cut_v':CUT_V}

def fetch_one(t,us,today):
    import yfinance as yf, pandas as pd
    tk=yf.Ticker(t.replace('.','-') if not t.endswith('.NS') else t); info=tk.info; divs=tk.dividends
    cf=sh_now=sh_1y=None
    if us:
        try:
            q=tk.quarterly_cashflow
            if 'Repurchase Of Capital Stock' in q.index: cf=float(q.loc['Repurchase Of Capital Stock'].iloc[:4].fillna(0).sum())
            elif len(q.columns): cf=0.0
        except Exception: pass
        try:
            sh=tk.get_shares_full(start=str(today-dt.timedelta(days=400)))
            if sh is not None and len(sh)>5:
                sh=sh[~sh.index.duplicated(keep='last')].sort_index(); sh_now=float(sh.iloc[-1])
                old=sh[sh.index.tz_localize(None)<=pd.Timestamp(today-dt.timedelta(days=365))] if sh.index.tz is not None else sh[sh.index<=pd.Timestamp(today-dt.timedelta(days=365))]
                sh_1y=float(old.iloc[-1]) if len(old) else None
        except Exception: pass
    return row(t,info,divs,cf,sh_now,sh_1y,today)

NSE_HOME="https://www.nseindia.com/"; NSE_API="https://www.nseindia.com/api/corporates-corporateActions?index=equities&subject=buy%20back"
def parse_nse(items,price_of,today):
    """NSE corporate-action rows (subject mentions buy back) -> offers with price, record date, type and premium."""
    out=[]
    for a in items or []:
        sub=str(a.get('subject','')); 
        if 'buy' not in sub.lower(): continue
        m=re.search(r'(?:Rs\.?|₹|INR)\s*([\d,]+(?:\.\d+)?)',sub); bp=float(m.group(1).replace(',','')) if m else None
        sym=a.get('symbol'); px=price_of(f"{sym}.NS") if sym else None
        rec=a.get('recDate') or a.get('exDate')
        try: recd=dt.datetime.strptime(rec,'%d-%b-%Y').date() if rec and rec!='-' else None
        except Exception: recd=None
        if recd and recd<today-dt.timedelta(days=120): continue
        typ='tender offer' if 'tender' in sub.lower() else ('open market' if 'open market' in sub.lower() else None)
        out.append({'ticker':f"{sym}.NS",'company':a.get('comp'),'buyback_price':bp,'record_date':str(recd) if recd else None,'type':typ,
                    'price':px,'premium':round((bp/px-1)*100,1) if bp and px else None,'subject':sub[:160]})
    return out
def yahoo_close(t):
    """Last close for a ticker outside the cache (India buyback names), None on failure."""
    try:
        import yfinance as yf; h=yf.Ticker(t).history(period='5d')['Close'].dropna(); return float(h.iloc[-1]) if len(h) else None
    except Exception: return None
def india_buybacks(price_of,today,log=print):
    import requests
    H={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/120 Safari/537.36','Accept':'application/json','Referer':'https://www.nseindia.com/companies-listing/corporate-filings-actions'}
    try:
        s=requests.Session(); s.get(NSE_HOME,headers=H,timeout=15); r=s.get(NSE_API,headers=H,timeout=15)
        if r.status_code!=200: raise ValueError(f"HTTP {r.status_code}")
        return {'status':'ok','source':'NSE corporate actions','offers':parse_nse(r.json(),price_of,today)}
    except Exception as ex:
        log(f"dividends: NSE buybacks unavailable ({type(ex).__name__}: {str(ex)[:40]})")
        return {'status':'limited','source':'NSE corporate actions (the fetch failed this week)','offers':[]}

if __name__=='__main__':
    from common import log
    import screens as SC, analysts as AN
    t0=time.time(); today=dt.date.today(); now=dt.datetime.now(dt.timezone.utc)
    try: old=json.load(open(OUT))
    except Exception: old={}
    items=old.get('items',{})
    for r in items.values():
        if r.get('cut_v')!=CUT_V and r.get('cut2y'): r['cut2y']=False; r['trap']=[x for x in r.get('trap') or [] if 'cut' not in x]   # old rule over-flagged (Dec 2026)
    uni={'US':[u['Symbol'] for u in SC.us_universe()],'IN':[u['Symbol'] for u in SC.in_universe()]}
    age=lambda t:(now-dt.datetime.fromisoformat(items[t]['at'])).total_seconds()/86400+(0 if items[t].get('cut_v')==CUT_V else 1e6) if t in items and items[t].get('at') else 1e9
    todo=sorted([(m,t) for m,l in uni.items() for t in l if age(t)>=WEEK_DAYS],key=lambda x:-age(x[1]))[:BUDGET]
    def one(mt):
        m,t=mt
        try: return mt,fetch_one(t,m=='US',today)
        except Exception: return mt,None
    left=todo
    for k,wait in enumerate((0,30,90)):   # Yahoo rate limits: retry the failures twice with backoff
        if not left: break
        if wait: log(f"dividends: {len(left)} failed, retry after {wait}s"); time.sleep(wait)
        bad=[]
        with ThreadPoolExecutor(WORKERS) as ex:
            for i in range(0,len(left),CHUNK):
                if i: time.sleep(PAUSE)
                for mt,r in ex.map(one,left[i:i+CHUNK]):
                    if r: items[mt[1]]={**r,'at':now.isoformat(timespec='minutes')}
                    else: bad.append(mt)
        if len(bad)>len(left)//2: left=bad; log('dividends: mostly rate limited, the rest waits for the next run'); break
        left=bad
    fails=len(left)
    res={'items':items,'updated':{m:max([items[t]['at'] for t in l if t in items] or [None],key=lambda x:x or '') for m,l in uni.items()}}
    bbo=old.get('india_buybacks') or {}
    if not bbo.get('at') or (now-dt.datetime.fromisoformat(bbo['at'])).days>=1:
        bbo={**india_buybacks(lambda t:AN.last_close(t) or yahoo_close(t),today,log),'at':now.isoformat(timespec='minutes')}
    res['india_buybacks']=bbo
    json.dump(res,open(OUT,'w'))
    log(f"dividends: refreshed {len(todo)-fails}/{len(todo)} (budget {BUDGET}), {fails} failed, have {sum(t in items for l in uni.values() for t in l)}/{sum(map(len,uni.values()))}, India buybacks {bbo['status']}, {time.time()-t0:.0f}s")
