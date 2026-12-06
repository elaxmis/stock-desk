"""Free, allow-listed news for CI: latest SEC EDGAR filings (official) for holdings, watchlist and top setups. Best-effort; never fails the run."""
import json, os, requests, yaml, xml.etree.ElementTree as ET
from common import log, ROOT
UA={"User-Agent":"StockDesk elaxmis@users.noreply.github.com","Accept-Encoding":"gzip, deflate"}
try:
    P=yaml.safe_load(open(f"{ROOT}/portfolio.yml")); R=json.load(open(f"{ROOT}/results.json"))
    tick=[h['ticker'] for h in P['holdings']]+[w['ticker'] for w in P.get('watchlist',[])]+[r['ticker'] for r in R.get('setups',[])[:3]]
    cf=f"{ROOT}/data/sec_tickers.json"   # ticker -> CIK map is static: re-pulled at most weekly (data/ is in actions/cache)
    import time
    if os.path.exists(cf) and time.time()-os.path.getmtime(cf)<7*86400: cik=json.load(open(cf))
    else:
        cik={v['ticker']:str(v['cik_str']).zfill(10) for v in requests.get("https://www.sec.gov/files/company_tickers.json",headers=UA,timeout=20).json().values()}
        json.dump(cik,open(cf,"w"))
    out={}
    for t in dict.fromkeys(tick):
        c=cik.get(t.replace('-','.')) or cik.get(t)
        if not c: continue
        try:
            sub=requests.get(f"https://data.sec.gov/submissions/CIK{c}.json",headers=UA,timeout=20).json()['filings']['recent']
            items=[]
            for f,dte,acc,doc,desc in zip(sub['form'],sub['filingDate'],sub['accessionNumber'],sub['primaryDocument'],sub.get('primaryDocDescription',['']*len(sub['form']))):
                if f in ('8-K','10-Q','10-K','424B4','S-1','6-K'):
                    items.append({'form':f,'date':dte,'title':desc or f,'url':f"https://www.sec.gov/Archives/edgar/data/{int(c)}/{acc.replace('-','')}/{doc}"})
                if len(items)>=3: break
            out[t]=items
        except Exception as e: log(f"edgar {t} fail {e}")
    json.dump({'items':out},open(f"{ROOT}/data/edgar.json","w"),indent=1); log(f"edgar filings for {len(out)} tickers")
except Exception as e: log(f"edgar skipped: {e}")
