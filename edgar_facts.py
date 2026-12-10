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
 'ni_common':['NetIncomeLossAvailableToCommonStockholdersBasic'],   # after preferred dividends (Yahoo's 'net income common')
 'op_income':['OperatingIncomeLoss'],
 'eps':['EarningsPerShareDiluted','EarningsPerShareBasic'],
 'cfo':['NetCashProvidedByUsedInOperatingActivities','NetCashProvidedByUsedInOperatingActivitiesContinuingOperations'],
 'capex':['PaymentsToAcquirePropertyPlantAndEquipment','PaymentsToAcquireProductiveAssets','PaymentsForCapitalImprovements','PaymentsToAcquireOtherPropertyPlantAndEquipment'],
 'cash':['CashAndCashEquivalentsAtCarryingValue','CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents'],
 'st_inv':['ShortTermInvestments','MarketableSecuritiesCurrent','AvailableForSaleSecuritiesDebtSecuritiesCurrent'],
 'debt_lt':['LongTermDebtNoncurrent','LongTermDebt'],
 'debt_cur':['LongTermDebtCurrent','DebtCurrent'],
 'debt_st':['ShortTermBorrowings','CommercialPaper'],
 'equity':['StockholdersEquity','StockholdersEquityIncludingPortionAttributableToNoncontrollingInterest'],
 'leases':['OperatingLeaseLiability'],   # Yahoo's total debt includes lease liabilities
 # scorecard (RULES.md 16): tag fallback lists, first tag in priority order wins per period
 'gross_profit':['GrossProfit'],
 'cost_rev':['CostOfRevenue','CostOfGoodsAndServicesSold','CostOfGoodsSold'],
 'pretax':['IncomeLossFromContinuingOperationsBeforeIncomeTaxesExtraordinaryItemsNoncontrollingInterest','IncomeLossFromContinuingOperationsBeforeIncomeTaxesMinorityInterestAndIncomeLossFromEquityMethodInvestments'],
 'tax':['IncomeTaxExpenseBenefit'],
 'interest':['InterestExpense','InterestExpenseNonoperating','InterestExpenseDebt'],
 'da':['DepreciationDepletionAndAmortization','DepreciationAmortizationAndAccretionNet','DepreciationAndAmortization'],
 'sbc':['ShareBasedCompensation','AllocatedShareBasedCompensationExpense'],
 'div':['PaymentsOfDividends','PaymentsOfDividendsCommonStock','PaymentsOfOrdinaryDividends'],
 'buyback':['PaymentsForRepurchaseOfCommonStock','PaymentsForRepurchaseOfEquity'],
 'issue':['ProceedsFromIssuanceOfCommonStock','ProceedsFromStockOptionsExercised'],
 'assets':['Assets'],'cur_assets':['AssetsCurrent'],'cur_liab':['LiabilitiesCurrent'],
 'receivables':['AccountsReceivableNetCurrent'],
}
CACHE_V=3   # bump when CONCEPTS change: older cache files are re-downloaded (within the run budget)
INSTANT={'cash','st_inv','debt_lt','debt_cur','debt_st','equity','leases','assets','cur_assets','cur_liab','receivables'}
def D(s): return dt.date.fromisoformat(s)

# balance-sheet concepts kept raw ({concept: [[end, val, filed]]}) so debt and cash can be rebuilt under several definitions
DEBT_TOTAL=['LongTermDebtAndCapitalLeaseObligationsIncludingCurrentMaturities','DebtAndCapitalLeaseObligations','DebtLongtermAndShorttermCombinedAmount','LongTermDebt']
DEBT_PAIRS=[('LongTermDebtAndCapitalLeaseObligations','LongTermDebtAndCapitalLeaseObligationsCurrent'),('LongTermDebtNoncurrent','LongTermDebtCurrent'),
            ('LongTermDebtNoncurrent','DebtCurrent'),('ConvertibleDebtNoncurrent','ConvertibleDebtCurrent'),('ConvertibleNotesPayable','ConvertibleNotesPayableCurrent'),
            ('LongTermNotesPayable','NotesPayableCurrent'),('SeniorNotes',None),('UnsecuredDebt',None),('SecuredDebt',None)]
DEBT_SHORT=['ShortTermBorrowings','CommercialPaper','OtherShortTermBorrowings']
OP_LEASE=['OperatingLeaseLiability',('OperatingLeaseLiabilityNoncurrent','OperatingLeaseLiabilityCurrent')]
FIN_LEASE=['FinanceLeaseLiability',('FinanceLeaseLiabilityNoncurrent','FinanceLeaseLiabilityCurrent')]
CASH=['CashAndCashEquivalentsAtCarryingValue','CashCashEquivalentsRestrictedCashAndRestrictedCashEquivalents','Cash']
STI=['ShortTermInvestments','MarketableSecuritiesCurrent','AvailableForSaleSecuritiesDebtSecuritiesCurrent','OtherShortTermInvestments','HeldToMaturitySecuritiesCurrent']
CASH_STI=['CashCashEquivalentsAndShortTermInvestments']
def _flat(xs):
    for x in xs:
        if isinstance(x,tuple): yield from (y for y in x if y)
        elif x: yield x
BS=set(DEBT_TOTAL)|set(_flat(DEBT_PAIRS))|set(DEBT_SHORT)|set(_flat(OP_LEASE))|set(_flat(FIN_LEASE))|set(CASH)|set(STI)|set(CASH_STI)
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
    bs={}
    for c in BS:
        first={}
        for r in ((g.get(c) or {}).get('units') or {}).get('USD',[]):
            if r.get('start'): continue
            if r['end'] not in first or r['filed']<first[r['end']][2]: first[r['end']]=[r['end'],r['val'],r['filed']]
        if first: bs[c]=sorted(first.values())
    out['bs']=bs
    sh=(((raw.get('facts') or {}).get('dei') or {}).get('EntityCommonStockSharesOutstanding') or {}).get('units',{}).get('shares',[])
    # diluted weighted shares as reported in EVERY filing: a 10-K restates prior years for splits, so year-on-year ratios taken
    # within one filing are split-free and can be chained (share_ratio)
    sd=((g.get('WeightedAverageNumberOfDilutedSharesOutstanding') or {}).get('units') or {}).get('shares',[])
    out['shares_dil']=sorted({(r.get('start'),r['end'],r['filed']):[r.get('start'),r['end'],r['val'],r['filed'],r.get('accn','')] for r in sd if r.get('start')}.values(),key=lambda x:(x[3],x[1]))
    out['v']=CACHE_V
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
SEED=os.path.join(os.path.dirname(os.path.abspath(__file__)),'sec_cik_seed.json')   # committed ticker -> CIK for the US universe
def cik_map_cached(get_json,cache_dir,log=print):
    """Live SEC ticker map, saved to cache_dir/_cik.json; when www.sec.gov answers with a block page (seen from CI runners),
    fall back to the last saved map, then the committed seed (CIKs do not change)."""
    f=f"{cache_dir}/_cik.json"
    try:
        m=cik_map(get_json); json.dump(m,open(f,'w')); return m
    except Exception as ex:
        for p in (f,SEED):
            try:
                m={k:int(v) for k,v in json.load(open(p)).items()}
                log(f"edgar: live ticker map failed ({type(ex).__name__}); using {os.path.basename(p)} ({len(m)} tickers)"); return m
            except Exception: pass
        log(f"edgar: ticker map failed ({type(ex).__name__})"); return {}
def fetch_compact(tickers,cache_dir,max_age_days=7,log=print,session=None,budget=None):
    """Download companyfacts for tickers (polite: <= 8 requests a second), keep the compact form in cache_dir/<T>.json.gz."""
    import requests
    s=session or requests.Session(); os.makedirs(cache_dir,exist_ok=True)
    gj=lambda u: s.get(u,headers=SEC_UA,timeout=30).json()
    ciks=cik_map_cached(gj,cache_dir,log)
    if not ciks: return {}
    out={}; n=0; bad={}
    for t in tickers:
        f=f"{cache_dir}/{t}.json.gz"
        if os.path.exists(f) and time.time()-os.path.getmtime(f)<max_age_days*86400:
            try: c=json.load(gzip.open(f,'rt'))
            except Exception: c={}
            if c.get('v')==CACHE_V or (budget is not None and n>=budget): out[t]=c; continue   # old version: re-download when budget allows
        if t not in ciks: continue
        if budget is not None and n>=budget: continue
        try:
            time.sleep(0.13); n+=1
            r=s.get(FACTS.format(ciks[t]),headers=SEC_UA,timeout=30)
            if r.status_code!=200: bad[r.status_code]=bad.get(r.status_code,0)+1; continue
            c=compact(r.json()); json.dump(c,gzip.open(f,'wt')); out[t]=c
        except Exception as ex: log(f"edgar {t}: {type(ex).__name__}")
    if bad: log(f"edgar: companyfacts refused {bad} (HTTP status: count)")
    return out

def _at(bs,c,d,asof):
    """Value of concept c dated d (first filed, known by asof) or None."""
    for e,v,f in bs.get(c) or []:
        if e==d and (asof is None or f<=asof): return v
    return None
def balance(fc,asof=None,max_gap_days=100,on=None):
    """Debt and cash rebuilt from the filing under several definitions, on the latest balance-sheet date known by asof.
    Returns {'date', 'debt' (main: long-term incl. current + short-term borrowings, no operating leases), 'debt_opts' (every
    definition: with/without short-term borrowings, operating and finance leases), 'cash' (cash + short-term investments),
    'cash_opts'} or None. Debt is None when no debt concept is dated on that balance-sheet date (stale or unknown)."""
    bs=(fc or {}).get('bs') or {}
    if not bs: return None
    dates=[e for c in BS for e,v,f in bs.get(c) or [] if asof is None or f<=asof]
    if not dates: return None
    d=on if on else max(dates); out={'date':d}   # on: a given balance-sheet date (fiscal year end)
    g=lambda c: _at(bs,c,d,asof)
    def pick(spec):
        for x in spec:
            if isinstance(x,tuple):
                a,b=g(x[0]),(g(x[1]) if x[1] else None)
                if a is not None or b is not None: return (a or 0)+(b or 0)
            elif g(x) is not None: return g(x)
        return None
    cores=[v for v in (g(c) for c in DEBT_TOTAL) if v is not None]
    for a,b in DEBT_PAIRS:
        if g(a) is not None: cores.append(g(a)+((g(b) or 0) if b else 0))
    st=next((g(c) for c in DEBT_SHORT if g(c) is not None),0)
    ol=pick(OP_LEASE) or 0; fl=pick(FIN_LEASE) or 0
    if cores:
        out['debt']=cores[0]+st
        out['debt_opts']=sorted({round(c+x+y+z) for c in cores for x in (0,st) for y in (0,ol) for z in (0,fl)})
    else:
        cur=g('DebtCurrent')   # only short-term debt reported: still a full definition if nothing long-term is dated here
        out['debt']=None; out['debt_opts']=[]
        if cur is not None or st: out['debt_opts']=sorted({round((cur or 0)+st+y) for y in (0,ol)})
    cash=pick(CASH); sti=pick(STI); both=pick(CASH_STI)
    opts=set()
    if both is not None: opts.add(round(both))
    if cash is not None: opts|={round(cash),round(cash+(sti or 0))}
    out['cash']=both if both is not None else (cash+(sti or 0) if cash is not None else None); out['cash_opts']=sorted(opts)
    # complete = every component the company reported in the year before d is also dated d (a part that is missing here,
    # e.g. securities tagged under a new concept, would make the rebuilt total too small to stand in for Yahoo's)
    dd=dt.date.fromisoformat(d)
    def gone(concepts):
        for c in concepts:
            if g(c) is not None: continue
            for e,v,f in bs.get(c) or []:
                if (asof is None or f<=asof) and v and 0<(dd-dt.date.fromisoformat(e)).days<=400: return True
        return False
    out['cash_complete']=out['cash'] is not None and not gone(STI+CASH_STI)
    out['debt_complete']=out.get('debt') is not None and not gone(DEBT_SHORT)
    return out

SUBS="https://data.sec.gov/submissions/CIK{:010d}.json"
EVENT_FORMS={'NT 10-K','NT 10-Q','10-K/A','NT 10-K/A','NT 10-Q/A'}
def events(sub,since):
    """submissions JSON -> governance events filed on/after since (ISO date): [[date, kind]] with kind restatement (8-K item 4.02),
    auditor_change (8-K item 4.01), late_filing (NT 10-K / NT 10-Q) or amended_10k (10-K/A)."""
    r=((sub or {}).get('filings') or {}).get('recent') or {}; out=[]
    for f,d,it in zip(r.get('form',[]),r.get('filingDate',[]),r.get('items',[]) or ['']*len(r.get('form',[]))):
        if d<since: continue
        items=set((it or '').split(','))
        if f.startswith('8-K'):
            if '4.02' in items: out.append([d,'restatement'])
            if '4.01' in items: out.append([d,'auditor_change'])
        elif f.startswith('NT 10-'): out.append([d,'late_filing'])
        elif f=='10-K/A': out.append([d,'amended_10k'])
    return sorted(out)
def fetch_events(tickers,ciks,cache_dir,today,max_age_days=7,log=print,session=None,budget=None,years=3):
    """Governance events per ticker from data.sec.gov submissions (one request per name, cached weekly as <T>.sub.json)."""
    import requests
    s=session or requests.Session(); out={}; n=0; bad={}
    since=(today-dt.timedelta(days=365*years)).isoformat()
    for t in tickers:
        f=f"{cache_dir}/{t}.sub.json"
        if os.path.exists(f) and time.time()-os.path.getmtime(f)<max_age_days*86400:
            try: out[t]=[x for x in json.load(open(f)) if x[0]>=since]; continue
            except Exception: pass
        if t not in ciks or (budget is not None and n>=budget): continue
        try:
            time.sleep(0.13); n+=1
            r=s.get(SUBS.format(ciks[t]),headers=SEC_UA,timeout=30)
            if r.status_code!=200: bad[r.status_code]=bad.get(r.status_code,0)+1; continue
            ev=events(r.json(),since); json.dump(ev,open(f,'w')); out[t]=ev
        except Exception as ex: log(f"edgar events {t}: {type(ex).__name__}")
    if bad: log(f"edgar: submissions refused {bad}")
    return out

EFTS="https://efts.sec.gov/LATEST/search-index"
PHRASES={'going_concern':['substantial doubt about our ability to continue as a going concern',"substantial doubt about the Company's ability to continue as a going concern"],
         'material_weakness':['identified a material weakness']}
def fetch_fulltext(ciks,today,log=print,session=None,batch=100,months=15):
    """SEC full-text search (efts, free): latest 10-K filings (last `months`) of these CIKs that contain each phrase.
    Returns {kind: {cik(int): [file_date, accession]}} or None if the search failed. A handful of requests per run."""
    import requests
    s=session or requests.Session(); out={k:{} for k in PHRASES}
    start=(today-dt.timedelta(days=31*months)).isoformat(); cl=sorted(set(ciks))
    try:
        for kind,phr in PHRASES.items():
            for p in phr:
                for i in range(0,len(cl),batch):
                    frm=0
                    while True:
                        time.sleep(0.13)
                        r=s.get(EFTS,params={'q':f'"{p}"','forms':'10-K','dateRange':'custom','startdt':start,'enddt':today.isoformat(),
                                             'ciks':','.join(f"{c:010d}" for c in cl[i:i+batch]),'from':frm},headers=SEC_UA,timeout=30)
                        r.raise_for_status(); h=r.json()['hits']
                        for x in h['hits']:
                            src=x['_source']
                            for c in src.get('ciks') or []:
                                c=int(c); old=out[kind].get(c)
                                if old is None or src['file_date']>old[0]: out[kind][c]=[src['file_date'],src.get('adsh','')]
                        frm+=len(h['hits'])
                        if not h['hits'] or frm>=h['total']['value'] or frm>=1000: break
    except Exception as ex:
        log(f"edgar: full-text search failed ({type(ex).__name__})"); return None
    return out
