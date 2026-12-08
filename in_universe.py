"""India universe (Nifty index lists, india.py) and price cache in data/in/*.parquet (Yahoo .NS tickers, free, no keys).
First run downloads full history; later runs fetch the last 3 months and append (split re-adjustment refetches)."""
import json, os, time
import pandas as pd, yaml, yfinance as yf
from common import log, ROOT
import india as IN
t0=time.time(); D=f"{ROOT}/data/in"; os.makedirs(D,exist_ok=True)
P=yaml.safe_load(open(f"{ROOT}/portfolio.yml")); C=IN.cfg(P)
u=IN.load_universe(ROOT,C['indices'],D,force=os.environ.get('FORCE_UNIVERSE')=='1',log=log)
port=[IN.yahoo(h['ticker']) for h in C.get('holdings') or []]
miss=[t for t in port if t not in set(u.Symbol)]
if miss: u=pd.concat([u,pd.DataFrame({'Symbol':miss,'Index':'Portfolio'})],ignore_index=True)
u.to_csv(f"{D}/universe.csv",index=False)
log(f"india universe: {IN.describe(C['indices'],int((u.Index!='Portfolio').sum()))}")
names={s:n for s,n in zip(u.Symbol,u.get('Name',pd.Series(dtype=str))) if isinstance(n,str)}
names.update({'^NSEI':'Nifty 50','^INDIAVIX':'India VIX'})
json.dump(names,open(f"{D}/names.json","w"),indent=0,sort_keys=True)
syms=u.Symbol.tolist()+[IN.BENCH,IN.VIX]
path=lambda s: f"{D}/{s.replace('^','_')}.parquet"
def norm(x):
    x.index=pd.to_datetime(x.index); x.index=(x.index.tz_localize(None) if x.index.tz is not None else x.index).normalize()
    return x[x['Close'].notna()]
ok,fail=[],[]
BATCH,PAUSE,BACKOFF=50,2,(20,60)   # polite to Yahoo with the ~500-stock Nifty 500 set: small batches, a pause, then backoff retries
def save(s,x):
    x=norm(x[['Open','High','Low','Close','Volume']])
    if os.path.exists(path(s)):
        o=norm(pd.read_parquet(path(s))); com=o.index.intersection(x.index)
        if len(com) and (o.Close.reindex(com)/x.Close.reindex(com)-1).abs().median()>0.005:
            try:
                x=norm(yf.Ticker(s).history(period='max',auto_adjust=True)[['Open','High','Low','Close','Volume']]); log(f"{s}: re-adjusted, full refetch")
            except Exception: pass
        else: x=pd.concat([o[~o.index.isin(x.index)],x]).sort_index()
    if len(x)<5: return False
    x.to_parquet(path(s)); return True
def batch_pass(lst,period):
    """One pass in batches of BATCH; returns the symbols that came back empty (rate limit, or no data)."""
    miss=[]
    for i in range(0,len(lst),BATCH):
        b=lst[i:i+BATCH]; d=None
        try: d=yf.download(b,period=period,auto_adjust=True,group_by='ticker',threads=True,progress=False)
        except Exception as e: log(f"india batch {i}: {type(e).__name__}")
        for s in b:
            try: x=d[s].dropna(how='all') if d is not None and s in d.columns.get_level_values(0) else None
            except Exception: x=None
            if x is None or len(x)==0 or not save(s,x): miss.append(s)
            else: ok.append(s)
        time.sleep(PAUSE)
    return miss
def fetch(lst,period):
    miss=batch_pass(lst,period); log(f"india {period}: ok {len(lst)-len(miss)}/{len(lst)}")
    for w in BACKOFF:
        if len(miss)<=max(3,len(lst)//20): break   # a few empties are new listings with no Yahoo data, not a rate limit
        log(f"india {period}: {len(miss)} empty, retry after {w}s"); time.sleep(w)
        miss=batch_pass(miss,period)
    for s in miss:   # last resort, one at a time (new listings with short history)
        try: x=yf.Ticker(s).history(period=period,auto_adjust=True); good=len(x)>0 and save(s,x)
        except Exception: good=False
        (ok if good else fail).append(s); time.sleep(0.5)
new=[s for s in syms if not os.path.exists(path(s))]; old=[s for s in syms if os.path.exists(path(s))]
if new: fetch(new,'max')
if old: fetch(old,'3mo')
json.dump({'ok':len(ok),'fail':fail,'new_full_history':len(new),'updated':len(old),'secs':round(time.time()-t0)},open(f"{D}/download.json","w"))
log(f"india download done ok={len(ok)} failed={fail} in {time.time()-t0:.0f}s")
