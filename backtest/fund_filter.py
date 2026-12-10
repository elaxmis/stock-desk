"""Fundamentals score as a swing filter (Dec 2026, RULES.md 16.4). Run after bt_data.py: python backtest/fund_filter.py
(first run downloads SEC EDGAR companyfacts for the backtest tickers into bt_cache/edgar/ and Yahoo split history into bt_cache/splits.json).
Point in time: every value comes from SEC filings with a filing date on or before the day it is used (first-filed value per fiscal
year, so later restatements are not seen early). The score is rebuilt on the first trading day of each month with the same
weights and percentile ranking as the live tab (fundamentals.score_rows), within that day's point-in-time index members.
Differences from the live score, because no point-in-time free source exists: trailing P/E (price / last fiscal-year diluted EPS)
instead of forward P/E, PEG = trailing P/E / EPS growth, and sentiment neutral for everyone. Names without SEC data (mostly
delisted companies with no ticker in today's SEC map) have no score and are not filtered (coverage is reported).
Variants: live rules + skip rule-D setups with score < X, for several X. Adoption: only if CAGR/DD does not drop in BOTH periods."""
import datetime as dt, gzip, json, os, sys
from multiprocessing import Pool
import numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import backtest as bt
from backtest import LIVE, PER, PN, f2
import edgar_facts as E, fundamentals as F
XS=[30,40,50,60]
ED=f"{bt.B}/edgar"; SPL=f"{bt.B}/splits.json"

def load_facts(tick):
    if not os.path.isdir(ED) or len(os.listdir(ED))<len(tick)*0.5: E.fetch_compact(tick,ED,max_age_days=3650,log=bt.log)
    out={}
    for t in tick:
        f=f"{ED}/{t}.json.gz"
        if os.path.exists(f): out[t]=json.load(gzip.open(f,'rt'))
    return out
def load_splits(tick):
    if not os.path.exists(SPL):
        import yfinance as yf
        from concurrent.futures import ThreadPoolExecutor
        def g(t):
            try: return t,{str(k.date()):float(v) for k,v in yf.Ticker(t).splits.items()}
            except Exception: return t,{}
        with ThreadPoolExecutor(4) as ex: json.dump(dict(ex.map(g,tick)),open(SPL,'w'))
    return json.load(open(SPL))

def pit_metrics(fc,asof,adj_close,splits):
    """Point-in-time measures for one company on date asof (ISO string). adj_close: split-adjusted close that day;
    the raw price (comparable with filed EPS and share counts) = adjusted close x splits after asof."""
    if not fc or adj_close is None or not np.isfinite(adj_close): return None
    px=adj_close*float(np.prod([v for d,v in (splits or {}).items() if d>asof and v>0] or [1.0]))
    rev=E.annual(fc.get('revenue',[]),asof); ni=E.annual(fc.get('net_income',[]),asof); eps=E.annual(fc.get('eps',[]),asof)
    if not rev and not ni: return None
    fresh=lambda s: s and (dt.date.fromisoformat(asof)-dt.date.fromisoformat(s[-1][0])).days<=550   # last fiscal year at most ~18 months old
    rev=rev if fresh(rev) else []; ni=ni if fresh(ni) else []; eps=eps if fresh(eps) else []
    v=lambda s,k=1: s[-k][1] if len(s)>=k else None
    m={'rev_yoy':F.growth(v(rev),v(rev,2)),'ni_yoy':F.growth(v(ni),v(ni,2)),'rev_cagr3':F.cagr(v(rev),v(rev,4),3),'ni_cagr3':F.cagr(v(ni),v(ni,4),3)}
    e=v(eps); m['fpe']=(px/e if e and e>0 else (-1.0 if e is not None else None))   # trailing P/E stands in for forward P/E
    eg=F.growth(v(eps),v(eps,2)); m['peg']=m['fpe']/eg if m['fpe'] and m['fpe']>0 and eg and eg>0 else None
    inst={k:E.instant(fc.get(k,[]),asof) for k in ('cash','st_inv','debt_lt','debt_cur','debt_st','equity')}
    sh=[r for r in fc.get('shares',[]) if r[3]<=asof]; shares=sh[-1][2] if sh else None
    mcap=px*shares if shares else None
    debt=None
    if inst['debt_lt']:
        e0=inst['debt_lt'][0]; debt=sum(inst[k][1] for k in ('debt_lt','debt_cur','debt_st') if inst[k] and inst[k][0]==e0)
    cash=None
    if inst['cash']: cash=inst['cash'][1]+(inst['st_inv'][1] if inst['st_inv'] and inst['st_inv'][0]==inst['cash'][0] else 0)
    m['net_cash_mcap']=(cash-debt)/mcap*100 if cash is not None and debt is not None and mcap else None
    eq=inst['equity'][1] if inst['equity'] else None
    m['de']=debt/eq if debt is not None and eq and eq>0 else None
    op=E.annual(fc.get('op_income',[]),asof)
    m['op_margin']=op[-1][1]/v(rev)*100 if op and v(rev) and fresh(op) else None
    m['roe']=v(ni)/eq*100 if v(ni) is not None and eq and eq>0 else None
    m['upside']=None   # no point-in-time analyst data: sentiment neutral
    for k,(lo,hi) in F.BOUNDS.items():
        if m.get(k) is not None and not lo<=m[k]<=hi and k!='fpe': m[k]=None
    return m

def score_matrix():
    """(days x tickers) score array, NaN = unknown; rebuilt on the first trading day of each month, carried forward."""
    facts=load_facts(bt.tick); spl=load_splits(bt.tick)
    nd,nt=len(bt.dates),len(bt.tick); S=np.full((nd,nt),np.nan); mem=bt.member.to_numpy()
    month=bt.dates.to_period('M'); firsts=[i for i in range(nd) if i==0 or month[i]!=month[i-1]]
    cov=[]
    for k,i in enumerate(firsts):
        asof=str(bt.dates[i].date()); rows=[]; js=[]
        for j in np.flatnonzero(mem[i]):
            t=bt.tick[j]; m=pit_metrics(facts.get(t),asof,bt.RAWC[i,j] if np.isfinite(bt.RAWC[i,j]) else bt.CL[i,j],spl.get(t))
            if m: rows.append(m); js.append(j)
        F.score_rows(rows); nxt=firsts[k+1] if k+1<len(firsts) else nd
        for r,j in zip(rows,js): S[i:nxt,j]=r['score']
        cov.append((len(js),int(mem[i].sum())))
    return S,cov,len(facts)
S,COV,NF=score_matrix()
bt.log(f"fund score: SEC facts for {NF}/{len(bt.tick)} tickers; scored members per month median {int(np.median([a for a,_ in COV]))} of {int(np.median([b for _,b in COV]))}")
_base=bt.NPX[bt.LIVE_KW['npx']] if bt.LIVE_KW.get('npx') else np.zeros_like(S,dtype=bool)
for x in XS: bt.NPX[f'f{x}']=_base|(np.isfinite(S)&(S<x))   # skip = live news proxy (if on) or a known score below X
VAR=[('live','Current live rules',bt.LIVE_KW.get('npx'))]+[(f'f{x}',f'Live + score ≥ {x}',f'f{x}') for x in XS]
def job(a):
    k,per=a; npx=dict((v[0],v[2]) for v in VAR)[k]
    r=bt.sim(*LIVE,per,**dict(bt.LIVE_KW,npx=npx)); r.pop('equity',None); r.pop('trade_list',None)
    return k,per,r
if __name__=='__main__':
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool: res=pool.map(job,[(k,p) for k,_,_ in VAR for p in PER])
    M={}
    for k,p,r in res: M.setdefault(k,{})[p]=r
    base=M['live']; adopt={}
    for k,_,_ in VAR[1:]: adopt[k]=bool(all(M[k][p]['ret_dd']>=base[p]['ret_dd'] for p in ('in_sample','out_of_sample')))
    sig=bt.SIG['D']; known=np.isfinite(S)&sig
    cov={'signals':int(sig.sum()),'scored':int(known.sum())}
    for x in XS: cov[f'skip_{x}']=int((known&(S<x)).sum())
    json.dump({'variants':M,'adopt':adopt,'coverage':cov,'periods':{k:[str(a.date()),str(b.date())] for k,(a,b) in bt.PERIODS.items()}},
              open(f"{bt.OUT}/fund_filter.json","w"),indent=1,default=float)
    L=["## Fundamentals score as a swing filter (10 Dec 2026)\n",
       "Live rules (entry D, baseline exits, "+bt.LIVE_DESC+") plus: skip a rule-D setup when its fundamentals score (RULES.md 16) is below X. "
       "Point in time from SEC EDGAR filings (value used only after its filing date, first-filed figure per fiscal year), score rebuilt monthly within the point-in-time members. "
       "Trailing P/E stands in for forward P/E and sentiment is neutral (no free point-in-time history). US only: no free point-in-time fundamentals exist for India. "
       f"Coverage: {cov['scored']:,} of {cov['signals']:,} rule-D signals had a score ({cov['scored']/max(cov['signals'],1)*100:.0f}%); unscored setups are not filtered. Run with `python backtest/fund_filter.py`.\n",
       "| period | variant | CAGR % | max DD % | CAGR / DD | win % | expectancy %/trade | trades/month |","|---|---|---|---|---|---|---|---|"]
    for p in PER:
        for k,nm,_ in VAR:
            r=M[k][p]; L.append(f"| {PN[p]} | {nm} | {f2(r['cagr'])} | {f2(r['max_dd'])} | {f2(r['ret_dd'])} | {f2(r['win_rate'],1)} | {f2(r['expectancy'])} | {f2(r['trades_per_month'])} |")
    L.append("\n**Adoption rule:** a threshold qualifies (the owner decides) only if CAGR/DD does not drop in BOTH the first 7 years and the last 3 years.\n")
    for k,nm,_ in VAR[1:]:
        L.append(f"- **{nm}: {'qualifies' if adopt[k] else 'does not qualify'}.** CAGR/DD {f2(M[k]['in_sample']['ret_dd'])} vs {f2(base['in_sample']['ret_dd'])} (first 7 years), "
                 f"{f2(M[k]['out_of_sample']['ret_dd'])} vs {f2(base['out_of_sample']['ret_dd'])} (last 3 years); skips {cov['skip_'+k[1:]]:,} signals.")
    L.append("\n"+("**Decision:** at least one threshold qualifies; still display-only until the owner switches it on." if any(adopt.values()) else
                   "**Decision:** no threshold helps in both periods, so the score stays display-only (not a swing filter)."))
    bt.write_section("## Fundamentals score as a swing filter","\n".join(L)); print('adopt:',adopt); print(json.dumps(cov))
