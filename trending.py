"""Global trending top 50 (display only; never used by the rules, ranking or alerts). RULES.md 15.
Universe: European large caps as a STOXX 600 proxy (DAX, CAC 40, FTSE 100, AEX, IBEX 35, FTSE MIB, SMI, OMXS30, OMXC25, OBX,
BEL 20, Euro Stoxx 50; no free STOXX 600 list), OMX Helsinki 25, Hang Seng (Wikipedia lists) and Nikkei 225 (nikkei.co.jp).
Prices: Yahoo via yfinance (1 year daily). FX: Yahoo EURxxx=X checked against the ECB reference rate. Daily cache.
Writes data/trending.json; the universe is cached weekly in data/global_universe.csv. Nothing here places orders."""
import datetime as dt, io, json, os, re, time
import numpy as np, pandas as pd
ROOT=os.path.dirname(os.path.abspath(__file__)); D=f"{ROOT}/data"; OUT=f"{D}/trending.json"; UNI=f"{D}/global_universe.csv"
H={"User-Agent":"Mozilla/5.0 (stock-desk research script)"}
WIKI={'DAX':('DAX','.DE'),'CAC 40':('CAC_40','.PA'),'FTSE 100':('FTSE_100_Index','.L'),'AEX':('AEX_index','.AS'),'IBEX 35':('IBEX_35','.MC'),
      'FTSE MIB':('FTSE_MIB','.MI'),'SMI':('Swiss_Market_Index','.SW'),'OMXS30':('OMX_Stockholm_30','.ST'),'OMXC25':('OMX_Copenhagen_25','.CO'),
      'OBX':('OBX_Index','.OL'),'BEL 20':('BEL_20','.BR'),'Euro Stoxx 50':('Euro_Stoxx_50',''),'OMX Helsinki 25':('OMX_Helsinki_25','.HE'),'Hang Seng':('Hang_Seng_Index','.HK')}
NIKKEI="https://indexes.nikkei.co.jp/en/nkave/index/component?idx=nk225"
CCY={'.DE':'EUR','.PA':'EUR','.AS':'EUR','.MC':'EUR','.MI':'EUR','.HE':'EUR','.BR':'EUR','.IR':'EUR','.LS':'EUR','.VI':'EUR','.L':'GBp','.SW':'CHF',
     '.ST':'SEK','.CO':'DKK','.OL':'NOK','.T':'JPY','.HK':'HKD'}
FXPAIR={'GBP':'EURGBP=X','CHF':'EURCHF=X','SEK':'EURSEK=X','DKK':'EURDKK=X','NOK':'EURNOK=X','JPY':'EURJPY=X','HKD':'EURHKD=X'}
ECB_FX="https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
TOP_N=50; CACHE_H=20; UNI_DAYS=7
MAX_D1=30.0; MAX_M1=150.0; STALE_D=5; FX_TOL=1.5; MIN_HISTORY=200   # checks (RULES.md 15)

def norm_ticker(raw,suffix):
    """Wikipedia ticker cell -> Yahoo ticker ('SEHK: 5' -> 0005.HK, 'OSE: DNB' -> DNB.OL, 'MAERSK B' -> MAERSK-B.CO, 'NOVN' -> NOVN.SW)."""
    t=str(raw).replace('\xa0',' ').strip()
    if not t or t.lower().startswith(('no longer','nan')): return None
    t=re.sub(r'^[A-Z]+:\s*','',t).strip()
    if suffix=='.HK': return f"{int(re.sub(r'\D','',t)):04d}.HK" if re.sub(r'\D','',t) else None
    if '.' in t and suffix=='': return t
    if re.search(r'\.[A-Z]{1,2}$',t): return t
    if suffix=='.L': t=t.rstrip('.')
    return t.replace(' ','-')+suffix
def currency(t):
    for s,c in CCY.items():
        if t.endswith(s): return c
    return None
def score_rows(R):
    """Trending score 0-100 = 40 × rank of 1-month return + 30 × rank of volume surge (5-day vs 50-day average volume)
    + 30 × rank of closeness to the 52-week high (percentile ranks across the checked universe)."""
    if not R: return []
    df=pd.DataFrame(R); pr=lambda c:df[c].rank(pct=True).fillna(0)
    df['score']=(40*pr('m1')+30*pr('vol_surge')+30*pr('close_hi')).round(1)
    return df.sort_values('score',ascending=False).to_dict('records')
def stats(df,today=None):
    """Close, 1-day and 1-month %, volume surge, 52-week high/low, % below the high; 'warn' when a sanity check fails."""
    c=df['Close'].dropna(); c=c[c>0]; v=df['Volume'].fillna(0)
    if len(c)<MIN_HISTORY: return {'warn':f'only {len(c)} days of history'}
    last=float(c.iloc[-1]); t=c.index[-1]; b=c[c.index<=t-pd.Timedelta(days=30)]
    hi,lo=float(c.tail(252).max()),float(c.tail(252).min())
    v50=float(v.tail(50).mean()); r={'close':last,'d1':round((last/float(c.iloc[-2])-1)*100,2),'m1':round((last/float(b.iloc[-1])-1)*100,2) if len(b) else None,
       'vol_surge':round(float(v.tail(5).mean())/v50,2) if v50>0 else None,'hi52':hi,'lo52':lo,'below_hi':round((1-last/hi)*100,2),'close_hi':last/hi,'date':str(t.date())}
    w=[]
    if abs(r['d1'])>MAX_D1: w.append(f"1-day move {r['d1']:+.0f}% over {MAX_D1:g}%")
    if r['m1'] is not None and abs(r['m1'])>MAX_M1: w.append(f"1-month move {r['m1']:+.0f}% over {MAX_M1:g}%")
    if today and (pd.Timestamp(today)-t).days>STALE_D: w.append(f"last price {r['date']} (stale)")
    if not r['vol_surge']: w.append('no volume data')
    if r['m1'] is None: w.append('no 1-month history')
    r['warn']='; '.join(w) or None
    return r
def fx_checked(H,ecb):
    """{currency: local units per EUR} for currencies whose Yahoo rate is within FX_TOL of the ECB rate; {currency: reason} otherwise."""
    ok,bad={'EUR':1.0},{}
    for cur,p in FXPAIR.items():
        s=H.get(p)
        if s is None or not len(s.dropna()): bad[cur]='no FX rate'; continue
        y=float(s.dropna().iloc[-1])
        if cur in ecb and abs(y/ecb[cur]-1)*100>FX_TOL: bad[cur]=f"Yahoo {p} {abs(y/ecb[cur]-1)*100:.1f}% from ECB"; continue
        ok[cur]=y
    ok['GBp']=ok['GBP']*100 if 'GBP' in ok else None
    if 'GBP' in bad: bad['GBp']=bad['GBP']
    return ok,bad
def build(U,prices,fx,fxbad,old_rows,now,today):
    """Rows for every universe name that passes the checks, scored; held = names that failed with their last good row."""
    good,held=[],[]; prev={r['ticker']:r for r in old_rows or []}
    for u in U:
        t=u['ticker']; df=prices.get(t); cur=currency(t)
        r=stats(df,today) if df is not None and len(df) else {'warn':'no price data'}
        if not r.get('warn') and cur in fxbad: r['warn']=fxbad[cur]
        if r.get('warn'):
            if t in prev and 'score' in prev[t]: held.append({**prev[t],'warn':r['warn'],'held':True})
            continue
        div=fx.get(cur); r['eur']=r['close']/div if div else None
        good.append({**u,'currency':cur,**r,'at':now})
    return score_rows(good),held

def load_universe(log=print,get=None):
    import requests
    get=get or (lambda u: requests.get(u,headers=H,timeout=30).text)
    rows=[]
    for idx,(page,suf) in WIKI.items():
        try:
            best=None
            for t in pd.read_html(io.StringIO(get('https://en.wikipedia.org/wiki/'+page))):
                k=[c for c in map(str,t.columns) if any(w in c.lower() for w in ('ticker','symbol'))]
                if k and len(t)>=15 and (best is None or len(t)>len(best[0])): best=(t,k[0])
            t,k=best; nm=[c for c in map(str,t.columns) if c.lower() in ('company','name')]; sec=[c for c in map(str,t.columns) if 'sector' in c.lower() or 'industry' in c.lower()]
            for _,x in t.iterrows():
                y=norm_ticker(x[k],suf)
                if y and currency(y): rows.append({'ticker':y,'name':str(x[nm[0]]) if nm else None,'index':idx,'sector':str(x[sec[0]]) if sec else None})
        except Exception as ex: log(f"trending: {idx} list failed ({type(ex).__name__})")
    try:
        h=get(NIKKEI)
        for code,name in re.findall(r'<td[^>]*>(\d{3}[0-9A-Z])</td>\s*<td[^>]*>(?:<a[^>]*>)?([^<]+)',h):
            rows.append({'ticker':f"{code}.T",'name':name.strip(),'index':'Nikkei 225','sector':None})
    except Exception as ex: log(f"trending: Nikkei list failed ({type(ex).__name__})")
    df=pd.DataFrame(rows)
    if len(df): df=df.groupby('ticker').agg({'name':'first','sector':'first','index':lambda s:'/'.join(dict.fromkeys(s))}).reset_index()
    return df

if __name__=='__main__':
    from common import log
    import requests, yfinance as yf
    t0=time.time(); now=dt.datetime.now(dt.timezone.utc)
    try: old=json.load(open(OUT))
    except Exception: old={}
    if old.get('updated') and (now-dt.datetime.fromisoformat(old['updated'])).total_seconds()<CACHE_H*3600 and os.environ.get('FORCE_TRENDING')!='1':
        log(f"trending: cached ({old['updated']})"); raise SystemExit
    try:
        fresh=os.path.exists(UNI) and (time.time()-os.path.getmtime(UNI))<UNI_DAYS*86400
        U=pd.read_csv(UNI) if fresh else load_universe(log)
        if len(U)<300:
            if os.path.exists(UNI): U=pd.read_csv(UNI); log("trending: universe refresh too small; cached list used")
            else: raise ValueError(f"universe too small: {len(U)}")
        elif not fresh: U.to_csv(UNI,index=False)
        U=U.where(pd.notna(U),None).to_dict('records'); tk=[u['ticker'] for u in U]
        P={}
        for i in range(0,len(tk),100):
            b=tk[i:i+100]
            for k in range(3):
                try: d=yf.download(b,period='1y',auto_adjust=True,group_by='ticker',progress=False,threads=True); break
                except Exception: d=None; time.sleep(10*(k+1))
            for s in b:
                try:
                    x=d[s].dropna(how='all') if d is not None and s in d.columns.get_level_values(0) else None
                    if x is not None and len(x): P[s]=x
                except Exception: pass
            time.sleep(2)
        FX=yf.download(list(FXPAIR.values()),period='5d',progress=False,group_by='ticker')
        Hfx={p:FX[p]['Close'] for p in FXPAIR.values() if p in FX.columns.get_level_values(0)}
        try: ecb={c:float(v) for c,v in re.findall(r"currency='([A-Z]{3})' rate='([\d.]+)'",requests.get(ECB_FX,timeout=20).text)}
        except Exception: ecb={}; log("trending: ECB FX check unavailable; Yahoo FX used unchecked")
        fx,fxbad=fx_checked(Hfx,ecb)
        good,held=build(U,P,fx,fxbad,(old.get('rows') or [])+(old.get('held') or []),now.isoformat(timespec='minutes'),now.date())
        res={'updated':now.isoformat(timespec='minutes'),'n':len(U),'priced':len(P),'checked':len(good),'rows':good[:TOP_N],'held':held,'fx_warn':fxbad,'ecb_checked':bool(ecb),
             'missing':[t for t in tk if t not in P][:80]}
        json.dump(res,open(OUT,'w'))
        log(f"trending: {len(U)} names, {len(P)} priced, {len(good)} passed checks, {len(held)} held back, top {[r['ticker'] for r in good[:5]]}, {time.time()-t0:.0f}s")
    except Exception as ex: log(f"trending failed: {type(ex).__name__}: {ex}")
