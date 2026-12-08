"""Download and cache what the India backtest needs (free sources only) into bt_cache/in/:
- the universe: today's Nifty lists in india/ (same indices as portfolio.yml > india.indices). No free point-in-time
  membership exists, so this is a CURRENT-members universe (survivorship bias: stocks that grew into the indices).
- daily prices since 2014 (Yahoo .NS), ^NSEI, ^INDIAVIX
- ECB EUR/INR reference rates; earnings dates (Yahoo earnings history, the only free source for NSE results dates)
Safe to re-run: finished pieces are skipped unless --refresh is given."""
import io, json, os, sys, time, zipfile
from concurrent.futures import ThreadPoolExecutor
import pandas as pd, requests, yaml, yfinance as yf
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,ROOT)
import india as IN
B=f"{ROOT}/bt_cache/in"; PX=f"{B}/prices"; os.makedirs(PX,exist_ok=True)
REFRESH='--refresh' in sys.argv; START='2014-01-01'
def log(m): print(time.strftime('%H:%M:%S'),m,flush=True)
C=IN.cfg(yaml.safe_load(open(f"{ROOT}/portfolio.yml")))
u=IN.build(IN.read_seed(ROOT,C['indices'])); u.to_csv(f"{B}/universe.csv",index=False)
log(f"universe {IN.describe(C['indices'],len(u))}")
syms=u.Symbol.tolist()+[IN.BENCH,IN.VIX]
p=lambda s:f"{PX}/{s.replace('^','_')}.parquet"
need=[s for s in syms if REFRESH or not os.path.exists(p(s))]
for i in range(0,len(need),100):
    b=need[i:i+100]; d=yf.download(b,start=START,auto_adjust=True,group_by='ticker',threads=True,progress=False)
    for s in b:
        try: x=d[s].dropna(how='all')[['Open','High','Low','Close','Volume']]
        except Exception: continue
        x.index=pd.to_datetime(x.index).tz_localize(None).normalize(); x=x[x.Close.notna()]
        if len(x): x.to_parquet(p(s))
log(f"prices: {sum(os.path.exists(p(s)) for s in syms)}/{len(syms)}")
fx=f"{B}/ecb_inr.csv"
if REFRESH or not os.path.exists(fx):
    z=requests.get("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip",timeout=60).content
    pd.read_csv(zipfile.ZipFile(io.BytesIO(z)).open('eurofxref-hist.csv'),parse_dates=['Date']).set_index('Date').sort_index()[['INR']].dropna().to_csv(fx)
ef=f"{B}/earnings.json"
E0={} if REFRESH or not os.path.exists(ef) else json.load(open(ef))
todo=[s for s in u.Symbol if s not in E0]
if todo:
    def one(s):
        try:
            e=yf.Ticker(s).get_earnings_dates(limit=60)
            return s,sorted({str(pd.Timestamp(t).tz_convert(IN.TZ).date()) for t in e.index}) if e is not None and len(e) else []
        except Exception: return s,[]
    with ThreadPoolExecutor(4) as ex: E0.update(ex.map(one,todo))
    json.dump(E0,open(ef,'w')); log(f"earnings dates for {sum(bool(E0.get(s)) for s in u.Symbol)}/{len(u)}")
