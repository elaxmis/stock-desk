"""US listing exchange per ticker, for TradingView chart links only (RULES.md 11.0). Display only: never used by the rules,
the ranking, the sizing or the alerts, and no TradingView data is fetched.
Source (free, no key): Nasdaq Trader symbol directory, nasdaqlisted.txt (all NASDAQ) and otherlisted.txt (Exchange column).
Cached in data/us_exchanges.json and re-pulled at most every REFRESH_DAYS. Any failure keeps the old cache (or none):
links then fall back to the bare symbol, and the run never stops."""
import datetime as dt, json, os
from common import ROOT, log
OUT=os.path.join(ROOT,"data","us_exchanges.json")
REFRESH_DAYS=7
SRC={'nasdaq':"https://www.nasdaqtrader.com/dynamic/SymDir/nasdaqlisted.txt",
     'other':"https://www.nasdaqtrader.com/dynamic/SymDir/otherlisted.txt"}
# otherlisted.txt Exchange code -> TradingView exchange prefix (NYSE American and NYSE Arca are AMEX on TradingView)
OTHER={'N':'NYSE','A':'AMEX','P':'AMEX','Z':'CBOE','V':'IEX'}
def parse(nasdaq_txt,other_txt):
    """Both directory files -> {symbol (dot form, e.g. BRK.B): TradingView exchange}. Test issues and footer lines skipped."""
    m={}
    def rows(txt):
        lines=[l for l in (txt or '').splitlines() if l.strip()]
        if not lines: return
        hdr=lines[0].split('|')
        for l in lines[1:]:
            if l.startswith('File Creation Time'): continue
            p=l.split('|')
            if len(p)==len(hdr): yield dict(zip(hdr,p))
    for r in rows(other_txt):
        ex=OTHER.get(r.get('Exchange','')); s=r.get('ACT Symbol','')
        if ex and s and r.get('Test Issue')!='Y': m[s]=ex
    for r in rows(nasdaq_txt):
        s=r.get('Symbol','')
        if s and r.get('Test Issue')!='Y': m[s]='NASDAQ'
    return m
def age_days(path=OUT):
    try: return (dt.date.today()-dt.date.fromisoformat(json.load(open(path))['fetched'])).days
    except Exception: return None
def refresh(path=OUT,force=False):
    """Re-pull the directory if the cache is missing or older than REFRESH_DAYS. Never raises."""
    a=age_days(path)
    if not force and a is not None and a<REFRESH_DAYS: return False
    try:
        import requests
        H={"User-Agent":"Mozilla/5.0 (stock-desk research script)"}
        txt={k:requests.get(u,headers=H,timeout=30) for k,u in SRC.items()}
        for k,r in txt.items(): r.raise_for_status()
        m=parse(txt['nasdaq'].text,txt['other'].text)
        if len(m)<1000: raise ValueError(f"only {len(m)} symbols parsed")
        os.makedirs(os.path.dirname(path),exist_ok=True)
        json.dump({'fetched':dt.date.today().isoformat(),'source':'nasdaqtrader.com symbol directory','map':m},open(path,"w"))
        log(f"US exchange map refreshed: {len(m)} symbols"); return True
    except Exception as e:
        log(f"US exchange map refresh failed ({e}); {'keeping cache' if a is not None else 'links use the bare symbol'}"); return False
if __name__=="__main__": refresh(force=True)
