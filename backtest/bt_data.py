"""Download and cache everything the 10-year backtest needs (free sources only) into bt_cache/.
- Index members now + change tables (Wikipedia): S&P 500, S&P 400, Nasdaq-100 -> point-in-time membership
- Daily prices since 2014 (Yahoo via yfinance): members, removed members, SPY, QQQ, ^VIX, VT, VWCE.DE
- ECB EUR/USD reference rates (ECB history zip)
- Earnings release dates: SEC EDGAR 8-K filings with item 2.02 (Results of Operations); Yahoo earnings calendar as fallback
Safe to re-run: finished pieces are skipped unless --refresh is given."""
import io, json, os, sys, time, zipfile
import pandas as pd, requests, yfinance as yf
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); B=f"{ROOT}/bt_cache"; PX=f"{B}/prices"
os.makedirs(PX,exist_ok=True)
REFRESH='--refresh' in sys.argv
WH={"User-Agent":"Mozilla/5.0 (stock-desk research script)"}
SEC={"User-Agent":"StockDesk elaxmis@users.noreply.github.com","Accept-Encoding":"gzip, deflate"}
START='2014-01-01'
def log(m): print(time.strftime('%H:%M:%S'),m,flush=True)
import re
def norm(t): return re.sub(r'\[.*?\]','',str(t)).strip().replace('.','-') if isinstance(t,str) and t.strip() and t.strip().lower()!='nan' else None
def tables(url): return pd.read_html(io.StringIO(requests.get(url,headers=WH,timeout=30).text))
def flat(df): df=df.copy(); df.columns=[' '.join(dict.fromkeys(map(str,c))) if isinstance(c,tuple) else str(c) for c in df.columns]; return df
# ---------- 1. membership
mf=f"{B}/members.json"
if REFRESH or not os.path.exists(mf):
    cur={}; sectors={}; names={}
    for idx,url in [('SP500','https://en.wikipedia.org/wiki/List_of_S%26P_500_companies'),('SP400','https://en.wikipedia.org/wiki/List_of_S%26P_400_companies')]:
        t=tables(url)[0]; cur[idx]=[norm(x) for x in t.Symbol]
        for s,sec,nm in zip(t.Symbol,t['GICS Sector'],t.Security): sectors[norm(s)]=sec; names[norm(s)]=nm
    ndx=None
    for t in tables('https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies'):
        for c in ('Ticker','Symbol'):
            if c in t.columns and len(t)>90: ndx=t; break
        if ndx is not None: break
    if ndx is None: raise SystemExit('NDX table not found')
    sc=[c for c in ndx.columns if 'Sector' in str(c)]; cur['NDX']=[norm(x) for x in ndx[[c for c in ('Ticker','Symbol') if c in ndx.columns][0]]]
    if sc:
        for s,sec in zip(cur['NDX'],ndx[sc[0]]): sectors.setdefault(s,sec)
    changes={}
    for idx,url in [('SP500','https://en.wikipedia.org/wiki/Historical_components_of_the_S%26P_500'),('SP400','https://en.wikipedia.org/wiki/Historical_components_of_the_S%26P_400')]:
        t=flat(tables(url)[0]); dc=[c for c in t.columns if 'Date' in c][0]
        rows=[]
        for _,r in t.iterrows():
            d=pd.to_datetime(str(r[dc]).split('[')[0],errors='coerce')
            if pd.isna(d): continue
            rows.append({'date':str(d.date()),'added':norm(r.get('Added Ticker')),'removed':norm(r.get('Removed Ticker'))})
        changes[idx]=rows; log(f"{idx}: {len(cur[idx])} now, {len(rows)} changes back to {min(x['date'] for x in rows)}")
    # walk back from today: intervals [start,end) per ticker
    iv={}
    for idx in ('SP500','SP400'):
        mem=set(cur[idx]); open_={s:None for s in mem}; out=[]  # open_[s]=end date (None=still member)
        for ch in sorted(changes[idx],key=lambda x:x['date'],reverse=True):
            a,r_,d=ch['added'],ch['removed'],ch['date']
            if a and a in mem: out.append((a,d,open_.pop(a))); mem.discard(a)
            if r_ and r_ not in mem: mem.add(r_); open_[r_]=d
        earliest=min(x['date'] for x in changes[idx])
        for s,end in open_.items(): out.append((s,'1900-01-01',end))   # member since before the table starts
        iv[idx]=[{'ticker':s,'start':st,'end':en} for s,st,en in out]
    iv['NDX']=[{'ticker':s,'start':'1900-01-01','end':None} for s in cur['NDX']]  # current members only (survivorship bias)
    json.dump({'current':cur,'changes':changes,'intervals':iv,'sectors':sectors,'names':names,'built':time.strftime('%Y-%m-%d')},open(mf,'w'))
M=json.load(open(mf))
tick=sorted({x['ticker'] for v in M['intervals'].values() for x in v if (x['end'] is None or x['end']>=START)})
log(f"tickers needed (member at any time since {START}): {len(tick)}")
# ---------- 2. prices
extra=['SPY','QQQ','^VIX','VT','VWCE.DE']
path=lambda s: f"{PX}/{s.replace('^','_')}.parquet"
need=[s for s in tick+extra if REFRESH or not os.path.exists(path(s))]
fail=json.load(open(f"{B}/price_fail.json")) if os.path.exists(f"{B}/price_fail.json") and not REFRESH else []
need=[s for s in need if s not in fail]
log(f"prices to download: {len(need)}")
for i in range(0,len(need),80):
    b=need[i:i+80]; d=None
    for k in range(3):
        try: d=yf.download(b,start=START,auto_adjust=True,group_by='ticker',threads=True,progress=False); break
        except Exception as e: log(f"retry {e}"); time.sleep(15)
    for s in b:
        try:
            x=d[s].dropna(how='all') if d is not None and s in d.columns.get_level_values(0) else None
            x=x[x['Close'].notna()] if x is not None else None
        except Exception: x=None
        if x is None or len(x)<30: fail.append(s); continue
        x.index=pd.to_datetime(x.index); x.index=(x.index.tz_localize(None) if x.index.tz is not None else x.index).normalize()
        x[['Open','High','Low','Close','Volume']].astype('float32').to_parquet(path(s))
    log(f"batch {i//80+1}/{(len(need)+79)//80}: failed so far {len(fail)}"); time.sleep(2)
json.dump(sorted(set(fail)),open(f"{B}/price_fail.json",'w'))
# ---------- 3. ECB
ef=f"{B}/ecb_usd.csv"
if REFRESH or not os.path.exists(ef):
    for k in range(4):
        try: z=requests.get("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip",timeout=180).content; break
        except Exception as e: log(f"ECB retry {e}"); time.sleep(20)
    df=pd.read_csv(zipfile.ZipFile(io.BytesIO(z)).open('eurofxref-hist.csv'),parse_dates=['Date']).set_index('Date').sort_index()
    df[['USD']].dropna().to_csv(ef); log(f"ECB USD rates {len(df)}")
# ---------- 4. earnings dates: SEC EDGAR 8-K item 2.02 first; Yahoo earnings calendar for the rest
erf=f"{B}/earnings.json"; E=json.load(open(erf)) if os.path.exists(erf) and not REFRESH else {}
src=E.pop('_source',{})
have=[s for s in tick if os.path.exists(path(s))]
todo=[s for s in have if not E.get(s)]
def edgar(todo):
    try:
        r=requests.get("https://www.sec.gov/files/company_tickers.json",headers=SEC,timeout=30)
        if r.status_code!=200: log(f"EDGAR unavailable (HTTP {r.status_code}); using Yahoo"); return
        cik={v['ticker'].replace('.','-'):str(v['cik_str']).zfill(10) for v in r.json().values()}
    except Exception as e: log(f"EDGAR unavailable ({e}); using Yahoo"); return
    def grab(j):
        f=j.get('form',[]); it=j.get('items',['']*len(f)); dt=j.get('filingDate',[])
        return [d for fm,i,d in zip(f,it,dt) if fm in ('8-K','8-K/A') and '2.02' in str(i)]
    for n,s in enumerate(todo):
        c=cik.get(s)
        if not c: continue
        try:
            j=requests.get(f"https://data.sec.gov/submissions/CIK{c}.json",headers=SEC,timeout=30).json(); time.sleep(0.12)
            ds=grab(j['filings']['recent'])
            for fobj in j['filings'].get('files',[]):
                if fobj.get('filingTo','9999')>=START:
                    ds+=grab(requests.get(f"https://data.sec.gov/submissions/{fobj['name']}",headers=SEC,timeout=30).json()); time.sleep(0.12)
            ds=sorted(set(d for d in ds if d>=START))
            if ds: E[s]=ds; src[s]='edgar'
        except Exception as e: log(f"edgar {s}: {e}"); time.sleep(1)
        if n%100==0: json.dump({**E,'_source':src},open(erf,'w')); log(f"edgar {n}/{len(todo)}")
def yahoo(todo):
    for n,s in enumerate(todo):
        try:
            d=yf.Ticker(s).get_earnings_dates(limit=60)
            if d is not None and len(d):
                ix=pd.to_datetime(d.index)
                # after-close reports (16:00 or later) move the market the next day; keep the calendar date (5-day window covers both)
                E[s]=sorted(set(str(x.date()) for x in ix if str(x.date())>=START)); src[s]='yahoo'
        except Exception as e: log(f"yahoo earnings {s}: {e}"); time.sleep(3)
        time.sleep(0.3)
        if n%100==0: json.dump({**E,'_source':src},open(erf,'w')); log(f"yahoo earnings {n}/{len(todo)}")
if todo: edgar(todo)
todo=[s for s in have if not E.get(s)]
if todo: log(f"Yahoo earnings for {len(todo)} tickers"); yahoo(todo)
json.dump({**E,'_source':src},open(erf,'w'))
log(f"earnings dates: {sum(1 for k,v in E.items() if v)} tickers ({sum(1 for v in src.values() if v=='edgar')} EDGAR, {sum(1 for v in src.values() if v=='yahoo')} Yahoo)")
log("done")
