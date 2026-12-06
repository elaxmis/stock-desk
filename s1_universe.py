"""Universe (S&P 500 + Nasdaq-100 + S&P 400 midcaps + portfolio tickers) and price cache in data/*.parquet.
First run downloads full history (period=max); later runs only fetch the last 3 months and append."""
import pandas as pd, requests, io, time, yfinance as yf, os, json, yaml
from common import log, ROOT
t0=time.time(); D=f"{ROOT}/data"; os.makedirs(D,exist_ok=True)
P=yaml.safe_load(open(f"{ROOT}/portfolio.yml"))
port=[h['ticker'] for h in P.get('holdings',[])]+[w['ticker'] for w in P.get('watchlist',[])]
H={"User-Agent":"Mozilla/5.0 (stock-desk research script)"}
def tbl(url):
    for t in pd.read_html(io.StringIO(requests.get(url,headers=H,timeout=30).text)):
        for c in ["Symbol","Ticker","Ticker symbol"]:
            if c in t.columns:
                sec=[x for x in t.columns if 'Sector' in str(x)]
                nm=[x for x in t.columns if str(x) in ('Security','Company','Company name','Name')]
                out=t[[c]+nm[:1]+sec[:1]].copy(); out.columns=['Symbol']+(['Name'] if nm else [])+(['Sector'] if sec else []); return out
uf=f"{D}/universe.csv"
try:
    parts=[]
    for n,u in [("SP500","https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"),("NDX","https://en.wikipedia.org/wiki/List_of_NASDAQ-100_companies"),("SP400","https://en.wikipedia.org/wiki/List_of_S%26P_400_companies")]:
        t=tbl(u); t['Index']=n; parts.append(t); log(f"universe {n}: {len(t)}")
    parts.append(pd.DataFrame({'Symbol':port,'Index':'Portfolio'}))
    u=pd.concat(parts); u['Symbol']=u.Symbol.astype(str).str.replace(r'\[.*?\]','',regex=True).str.replace('.','-',regex=False).str.strip()
    u=u.groupby('Symbol').agg({'Sector':'first','Name':'first','Index':lambda s:'/'.join(sorted(set(s)))}).reset_index()
    if len(u)<850: raise ValueError(f"universe too small: {len(u)}")
    u.to_csv(uf,index=False)
except Exception as e:
    if not os.path.exists(uf): raise
    log(f"universe refresh failed ({e}); using cached list"); u=pd.read_csv(uf)
log(f"universe unique: {len(u)}")
# company names (free, from the same Wikipedia tables) -> data/names.json; fallback = ticker
EXTRA={'QQQ':'Invesco QQQ Trust','SPY':'SPDR S&P 500 ETF','^VIX':'CBOE Volatility Index','NVDA':'NVIDIA','ANT':'Anthropic','ARM':'Arm Holdings','AMD':'Advanced Micro Devices'}
nf=f"{D}/names.json"; names=json.load(open(nf)) if os.path.exists(nf) else {}
if 'Name' in u.columns:
    for sym,nm in zip(u.Symbol,u.Name):
        if isinstance(nm,str) and nm.strip(): names[sym]=nm.strip()
names.update(EXTRA)
json.dump(names,open(nf,"w"),indent=0,sort_keys=True); log(f"names: {len(names)}")
syms=u.Symbol.tolist()+['QQQ','SPY','^VIX']
path=lambda s: f"{D}/{s.replace('^','_')}.parquet"
new=[s for s in syms if not os.path.exists(path(s))]; old=[s for s in syms if os.path.exists(path(s))]
ok,fail=[],[]
def fetch(lst,period):
    for i in range(0,len(lst),100):
        b=lst[i:i+100]; d=None
        for k in range(3):
            try: d=yf.download(b,period=period,auto_adjust=True,group_by='ticker',threads=True,progress=False); break
            except Exception as e: log(f"retry {e}"); time.sleep(10)
        for s in b:
            try: x=d[s].dropna(how='all') if d is not None and s in d.columns.get_level_values(0) else None
            except Exception: x=None
            if x is None or len(x)==0:
                if len(b)>1 and period=='max':  # retry single (IPOs, odd tickers)
                    try: x=yf.Ticker(s).history(period='max',auto_adjust=True)[['Open','High','Low','Close','Volume']]
                    except Exception: x=None
                if x is None or len(x)==0: fail.append(s); continue
            x.index=pd.to_datetime(x.index); x.index=(x.index.tz_localize(None) if x.index.tz is not None else x.index).normalize()
            x=x[x['Close'].notna()]   # Yahoo sometimes returns a row with no close; never let it overwrite a cached close
            if len(x)==0: fail.append(s); continue
            if os.path.exists(path(s)):
                o=pd.read_parquet(path(s)); o=o[o["Close"].notna()]; o.index=pd.to_datetime(o.index); o.index=(o.index.tz_localize(None) if o.index.tz is not None else o.index).normalize(); com=o.index.intersection(x.index)
                if len(com) and (o.Close.reindex(com)/x.Close.reindex(com)-1).abs().median()>0.005:
                    try:  # split/dividend re-adjustment: refetch full history
                        x=yf.Ticker(s).history(period='max',auto_adjust=True)[['Open','High','Low','Close','Volume']]
                        x.index=pd.to_datetime(x.index); x.index=(x.index.tz_localize(None) if x.index.tz is not None else x.index).normalize(); log(f"{s}: re-adjusted, full refetch")
                        x=x[x['Close'].notna()]; x=pd.concat([x,o[o.index>x.index.max()]]).sort_index()
                    except Exception: pass
                else: x=pd.concat([o[~o.index.isin(x.index)],x]).sort_index()
            if len(x)<5: fail.append(s); continue
            x.to_parquet(path(s)); ok.append(s)
        log(f"{period} batch {i}: ok {len(ok)} fail {len(fail)}"); time.sleep(1)
if new: fetch(new,'max')
if old: fetch(old,'3mo')
json.dump({'ok':len(ok),'fail':fail,'new_full_history':len(new),'updated':len(old),'secs':round(time.time()-t0)},open(f"{D}/download.json","w"))
log(f"download done ok={len(ok)} failed={fail} in {time.time()-t0:.0f}s")
