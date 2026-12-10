"""SEC EDGAR companyfacts (free, no key; SEC asks for a User-Agent with contact and at most 10 requests a second).
Shared by fundamentals.py (live cross-check of Yahoo) and backtest/fund_filter.py (point-in-time fundamentals by filing date).
Only the concepts below are kept, so the cache stays small. Pure parsers are unit-tested in tests/test_fundamentals.py."""
import datetime as dt, gzip, json, os, time
# SEC rejects noreply/URL user agents with 403; override with env SEC_UA if needed
SEC_UA={"User-Agent":__import__("os").environ.get("SEC_UA","elaxmis stock-desk"),"Accept-Encoding":"gzip, deflate"}
TICKERS="https://www.sec.gov/files/company_tickers.json"
FACTS="https://data.sec.gov/api/xbrl/companyfacts/CIK{:010d}.json"
CONCEPTS={   # field: us-gaap concepts in priority order (a company may switch concept over the years)
 'revenue':['RevenueFromContractWithCustomerExcludingAssessedTax','Revenues','SalesRevenueNet','RevenueFromContractWithCustomerIncludingAssessedTax','SalesRevenueGoodsNet'],
 'net_income':['NetIncomeLoss','NetIncomeLossAvailableToCommonStockholdersBasic'],
 'op_income':['OperatingIncomeLoss'],
 'eps':['EarningsPerShareDiluted','EarningsPerShareBasic'],
 'cfo':['NetCashProvidedByUsedInOperatingActivities'],
 'capex':['PaymentsToAcquirePropertyPlantAndEquipment'],
 'cash':['CashAndCashEquivalentsAtCarryingValue','CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents'],
 'st_inv':['ShortTermInvestments','MarketableSecuritiesCurrent','AvailableForSaleSecuritiesDebtSecuritiesCurrent'],
 'debt_lt':['LongTermDebtNoncurrent','LongTermDebt'],
 'debt_cur':['LongTermDebtCurrent','DebtCurrent'],
 'debt_st':['ShortTermBorrowings','CommercialPaper'],
 'equity':['StockholdersEquity','StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest'],
 'leases':['OperatingLeaseLiability'],   # Yahoo's total debt includes lease liabilities
}
INSTANT={'cash','st_inv','debt_lt','debt_cur','debt_st','equity','leases'}
def D(s): return dt.date.fromisoformat(s)

def _k(r): return (r[0] or '',r[1],r[3])
def compact(raw):
    """companyfacts JSON -> {field: [[start|None, end, val, filed, form], ...]} (first concept in priority order wins per period)."""
    g=(raw.get('facts') or {}).get('us-gaap') or {}; out={}
    for f,cs in CONCEPTS.items():
        seen={}
        for c in cs:
            units=(g.get(c) or {}).get('units') or {}
            for u,rows in units.items():
                if u not in ('USD','USD/shares'): continue
                for r in rows:
                    k=(r.get('start'),r['end'])
                    if k in seen and seen[k][0]!=c: continue
                    old=seen.get(k)
                    if old is None or r['filed']<old[1][3]: seen[k]=(c,[r.get('start'),r['end'],r['val'],r['filed'],r.get('form','')])
        if f=='revenue':   # revenue concepts can be partial (one segment): per period, the largest value any concept reports
            best={}; allv={}
            for c in cs:
                for u,rows in ((g.get(c) or {}).get('units') or {}).items():
                    if u!='USD': continue
                    first={}
                    for r in rows:
                        k=(r.get('start'),r['end'])
                        if k not in first or r['filed']<first[k][3]: first[k]=[r.get('start'),r['end'],r['val'],r['filed'],r.get('form','')]
                    for k,v in first.items():
                        if k not in best or v[2]>best[k][2]: best[k]=v
                        allv[(k,v[2])]=v
            out[f]=sorted(best.values(),key=_k); out['revenue_all']=sorted(allv.values(),key=_k); continue   # every concept's figure, for the cross-check
        out[f]=sorted((v[1] for v in seen.values()),key=_k) if seen else []
    sh=(((raw.get('facts') or {}).get('dei') or {}).get('EntityCommonStockSharesOutstanding') or {}).get('units',{}).get('shares',[])
    out['shares']=sorted({(r['end'],r['filed']):[None,r['end'],r['val'],r['filed'],r.get('form','')] for r in sh}.values(),key=lambda x:(x[3],x[1]))
    return out

def _days(r): return (D(r[1])-D(r[0])).days if r[0] else None
def annual(rows,asof=None):
    """Fiscal-year values (duration 330-400 days) known on asof (filed <= asof), first-filed value per year: [(end, val, filed)] oldest first."""
    a={}
    for r in rows:
        if r[0] and 330<=_days(r)<=400 and (asof is None or r[3]<=asof):
            if r[1] not in a or r[3]<a[r[1]][2]: a[r[1]]=(r[1],r[2],r[3])
    return [a[k] for k in sorted(a)]
def instant(rows,asof=None):
    """Latest balance-sheet value filed on or before asof: (end, val, filed) or None."""
    c=[r for r in rows if not r[0] and (asof is None or r[3]<=asof)]
    if not c: return None
    e=max(r[1] for r in c); x=min((r for r in c if r[1]==e),key=lambda r:r[3]); return (x[1],x[2],x[3])
def ttm(rows):
    """Trailing 12 months from the latest filing: a full-year value, or last fiscal year + latest year-to-date - the year-to-date a year before."""
    d=[r for r in rows if r[0]]
    if not d: return None
    e=max(r[1] for r in d); last=[r for r in d if r[1]==e]
    fy=[r for r in last if 330<=_days(r)<=400]
    if fy: return (e,fy[0][2])
    ytd=max(last,key=_days); s=D(ytd[0]); n=_days(ytd)
    prev_fy=[r for r in d if 330<=_days(r)<=400 and abs((D(r[1])-s).days)<=7]
    prev_ytd=[r for r in d if abs(_days(r)-n)<=7 and abs((D(r[1])-D(e)).days-(-365))<=10]
    if not prev_fy or not prev_ytd: return None
    return (e,prev_fy[-1][2]+ytd[2]-prev_ytd[-1][2])

def cik_map(get_json):
    return {v['ticker'].upper().replace('.','-'):int(v['cik_str']) for v in get_json(TICKERS).values()}
def fetch_compact(tickers,cache_dir,max_age_days=7,log=print,session=None,budget=None):
    """Download companyfacts for tickers (polite: <= 8 requests a second), keep the compact form in cache_dir/<T>.json.gz."""
    import requests
    s=session or requests.Session(); os.makedirs(cache_dir,exist_ok=True)
    gj=lambda u: s.get(u,headers=SEC_UA,timeout=30).json()
    try: ciks=cik_map(gj)
    except Exception as ex: log(f"edgar: ticker map failed ({type(ex).__name__})"); return {}
    out={}; n=0
    for t in tickers:
        f=f"{cache_dir}/{t}.json.gz"
        if os.path.exists(f) and time.time()-os.path.getmtime(f)<max_age_days*86400:
            out[t]=json.load(gzip.open(f,'rt')); continue
        if t not in ciks: continue
        if budget is not None and n>=budget: continue
        try:
            time.sleep(0.13); n+=1
            r=s.get(FACTS.format(ciks[t]),headers=SEC_UA,timeout=30)
            if r.status_code!=200: continue
            c=compact(r.json()); json.dump(c,gzip.open(f,'wt')); out[t]=c
        except Exception as ex: log(f"edgar {t}: {type(ex).__name__}")
    return out
