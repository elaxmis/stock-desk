"""One-time free SEC download for backtest/fund_veto.py (cached in bt_cache/edgar3/): companyfacts in the current compact
version (edgar_facts.CACHE_V; copied from data/edgar/ when that copy is current) and governance events over the whole
submissions history (8-K items 4.02 / 4.01, NT 10-K/Q, 10-K/A) with their filing dates. Polite: <= 8 requests a second."""
import gzip, json, os, shutil, sys, time
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,ROOT)
import edgar_facts as E
B=f"{ROOT}/bt_cache"; OUT=f"{B}/edgar3"; LIVE=f"{ROOT}/data/edgar"

def events_all(sub,get=None,since='2012-01-01'):
    """Events from the recent block plus the older submission pages (filings.files) that reach past since."""
    ev=E.events(sub,since)
    for fobj in ((sub or {}).get('filings') or {}).get('files',[]) or []:
        if fobj.get('filingTo','9999')<since or get is None: continue
        ev+=E.events({'filings':{'recent':get(f"https://data.sec.gov/submissions/{fobj['name']}")}},since)
    return sorted(map(list,{tuple(x) for x in ev}))

def main(tick):
    import requests
    os.makedirs(OUT,exist_ok=True); s=requests.Session()
    def gj(u): time.sleep(0.13); r=s.get(u,headers=E.SEC_UA,timeout=30); r.raise_for_status(); return r.json()
    copied=0
    for t in tick:
        src=f"{LIVE}/{t}.json.gz"; dst=f"{OUT}/{t}.json.gz"
        if os.path.exists(dst) or not os.path.exists(src): continue
        try:
            if json.load(gzip.open(src,'rt')).get('v')==E.CACHE_V: shutil.copy(src,dst); copied+=1
        except Exception: pass
    print('copied current facts from data/edgar:',copied,flush=True)
    E.fetch_compact(tick,OUT,max_age_days=3650,log=print,session=s)
    ciks=E.cik_map_cached(gj,OUT,print); n=0; bad=0
    for t in tick:
        f=f"{OUT}/{t}.events.json"
        if os.path.exists(f) or t not in ciks: continue
        try: json.dump(events_all(gj(E.SUBS.format(ciks[t])),gj),open(f,'w')); n+=1
        except Exception: bad+=1
    print('events fetched',n,'failed',bad,flush=True)

if __name__=='__main__':
    import pandas as pd
    M=json.load(open(f"{B}/members.json"))
    tick=sorted({x['ticker'] for v in M['intervals'].values() for x in v if (x['end'] is None or x['end']>='2014-01-01') and os.path.exists(f"{B}/prices/{x['ticker']}.parquet")})
    print('tickers',len(tick),flush=True); main(tick)
    print('facts v3:',sum(1 for t in tick if os.path.exists(f"{OUT}/{t}.json.gz")),'events:',sum(1 for t in tick if os.path.exists(f"{OUT}/{t}.events.json")))
