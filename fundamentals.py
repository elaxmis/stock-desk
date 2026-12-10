"""Fundamentals tab and score (RULES.md 16). Display only: never used by the live rules, the ranking or alerts.
Universe: S&P 500 + Nasdaq-100 (screens.us_universe) and Nifty 500 (screens.in_universe).
Primary source: Yahoo Finance via yfinance (free): Ticker.info (forward P/E, PEG, cash, debt, D/E, margins, ROE, FCF, market cap,
beta, insider/promoter %) and Ticker.income_stmt (annual revenue and net income for YoY and 3-year CAGR).
Second source, US: SEC EDGAR companyfacts (edgar_facts.py) for annual revenue and net income, cash and debt. A value that disagrees
with the SEC beyond the tolerances below is held back: the last good value is shown with * and the check column says so.
India: no free second source is reachable, so values are only sanity-bounded (said on the page).
Cadence: each name is refreshed weekly, or 2 days after its earnings date, at most BUDGET names a run (oldest first).
Writes data/fundamentals.json. A failed fetch keeps the last good values (up to STALE_DAYS)."""
import datetime as dt, json, math, os, time
from concurrent.futures import ThreadPoolExecutor
ROOT=os.path.dirname(os.path.abspath(__file__)); D=f"{ROOT}/data"; OUT=f"{D}/fundamentals.json"; EDGAR_DIR=f"{D}/edgar"
REFRESH_DAYS=7; EARN_LAG_DAYS=2; STALE_DAYS=21; BUDGET=int(os.environ.get('FUND_BUDGET','260')); EDGAR_BUDGET=int(os.environ.get('FUND_EDGAR_BUDGET','300')); WORKERS=3
WEIGHTS={'growth':35,'valuation':25,'balance':20,'quality':10,'sentiment':10}
# score components: (field, +1 higher is better / -1 lower is better)
COMP={'growth':[('rev_yoy',1),('ni_yoy',1),('rev_cagr3',1),('ni_cagr3',1)],'valuation':[('fpe',-1),('peg',-1)],
      'balance':[('net_cash_mcap',1),('de',-1)],'quality':[('op_margin',1),('roe',1)],'sentiment':[('upside',1)]}
BOUNDS={'fpe':(-2000,2000),'peg':(-100,100),'rev_yoy':(-95,2000),'ni_yoy':(-5000,5000),'rev_cagr3':(-90,500),'ni_cagr3':(-90,1000),
        'op_margin':(-1000,100),'roe':(-1000,1000),'de':(0,100),'fcf_yield':(-100,100),'net_cash_mcap':(-1000,100),'beta':(-5,8),
        'promoter':(0,100),'mcap':(1e6,1e14),'upside':(-95,500)}
TOL={'revenue':0.03,'net_income':0.06,'cash':0.25,'debt':0.40}   # relative tolerance vs SEC (debt is loose: Yahoo includes leases)
SOURCE="Yahoo Finance (yfinance info + annual income statement); US cross-checked with SEC EDGAR companyfacts"

def fnum(x):
    try: x=float(x); return x if math.isfinite(x) else None
    except (TypeError,ValueError): return None
def growth(new,old):
    return (new/old-1)*100 if new is not None and old is not None and old>0 else None   # from a loss base: undefined
def cagr(new,old,years):
    return ((new/old)**(1/years)-1)*100 if new and old and new>0 and old>0 and years>0 else None
def rel_diff(a,b):
    if a is None or b is None: return None
    m=max(abs(a),abs(b));  return 0.0 if m==0 else abs(a-b)/m

def annual_series(stmt):
    """yfinance income_stmt DataFrame -> {'revenue': [(end, val)], 'net_income': [...]} oldest first (NaN years dropped)."""
    out={}
    if stmt is None or getattr(stmt,'empty',True): return out
    for f,rows in (('revenue',('Total Revenue','Operating Revenue')),('net_income',('Net Income Common Stockholders','Net Income'))):
        for r in rows:
            if r in stmt.index:
                s=[(str(c.date()),fnum(v)) for c,v in stmt.loc[r].items()]; s=[x for x in s if x[1] is not None]
                if s: out[f]=sorted(s); break
    return out
def derive(info,ann,upside=None):
    """Displayed measures from a Yahoo info dict and annual series. Percentages in %, D/E in x, money in reporting currency."""
    i=info or {}; g=lambda k: fnum(i.get(k))
    cash,debt,mcap,fcf=g('totalCash'),g('totalDebt'),g('marketCap'),g('freeCashflow')
    fx=1.0   # Yahoo reports statements in financialCurrency, market cap in the quote currency
    if i.get('financialCurrency') and i.get('currency') and i['financialCurrency']!=i['currency']: fx=None
    rev=ann.get('revenue') or []; ni=ann.get('net_income') or []
    def yoy(s): return growth(s[-1][1],s[-2][1]) if len(s)>=2 else None
    def c3(s): return cagr(s[-1][1],s[-4][1],3) if len(s)>=4 else None
    de=g('debtToEquity'); de=de/100 if de is not None else None   # Yahoo gives D/E in percent
    m={'fpe':g('forwardPE'),'peg':g('trailingPegRatio') if g('trailingPegRatio') is not None else g('pegRatio'),
       'rev_yoy':yoy(rev),'ni_yoy':yoy(ni),'rev_cagr3':c3(rev),'ni_cagr3':c3(ni),
       'op_margin':g('operatingMargins')*100 if g('operatingMargins') is not None else None,
       'roe':g('returnOnEquity')*100 if g('returnOnEquity') is not None else None,'de':de,
       'net_cash':(cash-debt) if cash is not None and debt is not None else None,
       'net_cash_mcap':((cash-debt)/mcap*100) if cash is not None and debt is not None and mcap and fx else None,
       'fcf_yield':(fcf/mcap*100) if fcf is not None and mcap and fx else None,'mcap':mcap,'beta':g('beta'),
       'promoter':g('heldPercentInsiders')*100 if g('heldPercentInsiders') is not None else None,'upside':fnum(upside),
       'currency':i.get('currency'),'fy_end':rev[-1][0] if rev else None}
    for k,(lo,hi) in BOUNDS.items():
        if m.get(k) is not None and not lo<=m[k]<=hi: m[k]=None   # out of sane range: treat as unknown, never shown
    return {k:(round(v,4) if isinstance(v,float) else v) for k,v in m.items()}

def sec_check(ann,info,facts):
    """Compare Yahoo with SEC EDGAR (US). Returns ({field: 'ok'|'off'|None}, sec values). Fields: revenue, net_income (latest fiscal
    year, matched on the fiscal-year end within 10 days), cash (cash + short-term investments) and debt (latest balance sheet)."""
    import edgar_facts as E
    res={}; sv={}
    if not facts: return res,sv
    for f in ('revenue','net_income'):
        y=(ann.get(f) or [])[-1:] ; a=E.annual(facts.get(f) or [])
        if not y or not a: res[f]=None; continue
        end=dt.date.fromisoformat(y[0][0]); near=lambda x: abs((dt.date.fromisoformat(x[1] if len(x)>3 else x[0])-end).days)<=10
        m=[x for x in a if near(x)]
        if not m: res[f]=None; continue
        sv[f]=m[-1][1]
        alts=[sv[f]]+([r[2] for r in facts.get('revenue_all') or [] if r[0] and 330<=(dt.date.fromisoformat(r[1])-dt.date.fromisoformat(r[0])).days<=400 and near(r)] if f=='revenue' else [])
        res[f]='ok' if any((rel_diff(y[0][1],v) or 0)<=TOL[f] for v in alts) else 'off'   # Yahoo matches a figure the company filed
    i=info or {}; floor=0.01*(fnum(i.get('marketCap')) or 0)   # differences under 1% of market cap barely move net cash / market cap
    ok=lambda d,a,b,tol: None if d is None else ('ok' if d<=tol or abs(a-b)<=floor else 'off')
    c=[E.instant(facts.get(k) or []) for k in ('cash','st_inv')]
    if c[0]:
        sv['cash']=c[0][1]+(c[1][1] if c[1] and c[1][0]==c[0][0] else 0); yc=fnum(i.get('totalCash'))
        res['cash']=ok(rel_diff(yc,sv['cash']),yc,sv['cash'],TOL['cash'])
    dd=[E.instant(facts.get(k) or []) for k in ('debt_lt','debt_cur','debt_st')]
    if dd[0]:   # anchored on long-term debt's latest balance-sheet date; current and short-term debt added only for that same date
        e=dd[0][0]; sv['debt']=sum(x[1] for x in dd if x and x[0]==e); yd=fnum(i.get('totalDebt'))
        ls=E.instant(facts.get('leases') or []); alt=sv['debt']+(ls[1] if ls and ls[0]==e else 0)
        res['debt']=None if yd is None else ('ok' if 'ok' in (ok(rel_diff(yd,sv['debt']),yd,sv['debt'],TOL['debt']),ok(rel_diff(yd,alt),yd,alt,TOL['debt'])) else 'off')
    return res,sv
AFFECTS={'revenue':('rev_yoy','rev_cagr3'),'net_income':('ni_yoy','ni_cagr3'),'cash':('net_cash','net_cash_mcap'),'debt':('net_cash','net_cash_mcap','de')}
def publish(m,checks,good):
    """Apply the cross-check: fields touched by an 'off' check are replaced with the last good value (flagged) or None."""
    out=dict(m); held=[]
    for f,st in (checks or {}).items():
        if st!='off': continue
        for k in AFFECTS[f]:
            out[k]=(good or {}).get(k); held.append(k)
    return out,sorted(set(held))

def pct_rank(vals,sign):
    """Percentile rank 0..1 of each value (None stays None); sign -1 = lower is better."""
    xs=sorted(v*sign for v in vals if v is not None); n=len(xs)
    if n<2: return [None if v is None else 0.5 for v in vals]
    import bisect
    def r(v):
        lo=bisect.bisect_left(xs,v*sign); hi=bisect.bisect_right(xs,v*sign); return (lo+hi-1)/2/(n-1)
    return [None if v is None else r(v) for v in vals]
def prep(field,v):
    """Score input: a negative forward P/E (losses) ranks as the most expensive; a negative PEG or D/E is unknown."""
    if v is None: return None
    if field=='fpe' and v<=0: return 1e9
    if field=='peg' and v<=0: return None
    return v
def score_rows(rows):
    """rows: [{field: value}] for ONE market. Adds 'score' (0-100) and per-group 'g_<group>' (0-1). Each component is the percentile
    rank within the market; a missing component counts as neutral 0.5; groups are averaged and weighted by WEIGHTS."""
    comp={}
    for grp,fs in COMP.items():
        for f,s in fs: comp[f]=pct_rank([prep(f,r.get(f)) for r in rows],s)
    for j,r in enumerate(rows):
        tot=0
        for grp,fs in COMP.items():
            v=[comp[f][j] for f,_ in fs]; v=[0.5 if x is None else x for x in v]; g=sum(v)/len(v)
            r['g_'+grp]=round(g,3); tot+=WEIGHTS[grp]*g
        r['score']=round(tot,1)
    return rows

def due(c,now,refresh_days=REFRESH_DAYS):
    """Refresh priority (lower = sooner) or None if fresh: never fetched, earnings 2+ days ago since the last fetch, or a week old."""
    if not c or not c.get('at'): return 0
    at=dt.datetime.fromisoformat(c['at']); e=c.get('earn_ts')
    if e:
        ed=dt.datetime.fromtimestamp(e,dt.timezone.utc)+dt.timedelta(days=EARN_LAG_DAYS)
        if at<ed<=now: return 1
    if (now-at).total_seconds()>=refresh_days*86400: return 2+1/(1+(now-at).total_seconds())   # older = sooner
    return None

def fetch_one(t):
    import yfinance as yf
    ysym=t if t.endswith('.NS') else t.replace('.','-')
    tk=yf.Ticker(ysym); info=tk.info or {}
    try: ann=annual_series(tk.income_stmt)
    except Exception: ann={}
    keep={k:info.get(k) for k in ('forwardPE','pegRatio','trailingPegRatio','operatingMargins','returnOnEquity','debtToEquity','totalCash',
          'totalDebt','freeCashflow','marketCap','beta','heldPercentInsiders','financialCurrency','currency','earningsTimestamp','shortName')}
    return keep,ann

def run(log=print,now=None,fetch=fetch_one,edgar=None):
    import screens as SC, analysts as AN
    now=now or dt.datetime.now(dt.timezone.utc)
    try: old=json.load(open(OUT))
    except Exception: old={}
    cache=old.get('cache',{})
    U={'US':[u['Symbol'] for u in SC.us_universe()],'IN':[u['Symbol'] for u in SC.in_universe()]}
    names={u['Symbol']:(u.get('Name'),u.get('Sector')) for u in SC.us_universe()+SC.in_universe()}
    allt=U['US']+U['IN']; pri=sorted((p,t) for t in allt for p in [due(cache.get(t),now)] if p is not None)
    todo=[t for _,t in pri[:BUDGET]]; fails=0
    def one(t):
        try: return t,fetch(t),None
        except Exception as ex: return t,None,type(ex).__name__
    with ThreadPoolExecutor(WORKERS) as ex:
        for t,r,err in ex.map(one,todo):
            if r is None: fails+=1; continue
            info,ann=r; c=cache.get(t,{}); c.update({'at':now.isoformat(),'info':info,'ann':ann,'earn_ts':fnum(info.get('earningsTimestamp'))}); cache[t]=c
    # SEC EDGAR for the US names (weekly per name, limited per run); failures leave the SEC check empty
    if edgar is None:
        import edgar_facts as E
        try: facts=E.fetch_compact(U['US'],EDGAR_DIR,max_age_days=REFRESH_DAYS,log=log,budget=EDGAR_BUDGET)
        except Exception as ex: log(f"fundamentals: SEC EDGAR unavailable ({type(ex).__name__})"); facts={}
    else: facts=edgar
    A=AN.load(); items={}; nheld=0; nchk=0
    for mk,lst in U.items():
        rows=[]
        for t in lst:
            c=cache.get(t)
            if not c or not c.get('at') or (now-dt.datetime.fromisoformat(c['at'])).days>STALE_DAYS: continue
            m=derive(c.get('info'),c.get('ann') or {},(A.get(t) or {}).get('upside_pct'))
            checks,sv=sec_check(c.get('ann') or {},c.get('info'),facts.get(t)) if mk=='US' else ({},{})
            pub,held=publish(m,checks,c.get('good'))
            good=dict(c.get('good') or {}); good.update({k:v for k,v in m.items() if k not in held}); c['good']=good
            nheld+=bool(held); nchk+=any(v=='ok' for v in checks.values())
            rows.append(dict(pub,ticker=t,name=names.get(t,(None,))[0] or (c.get('info') or {}).get('shortName'),sector=(names.get(t,(None,None))[1] or None),market=mk,checks=checks,held=held,
                             sec={k:round(v) for k,v in sv.items()},at=c['at'][:10]))
        score_rows(rows)
        for i,r in enumerate(sorted(rows,key=lambda r:-r['score'])): r['rank']=i+1; r['of']=len(rows)
        items.update({r['ticker']:r for r in rows})
    json.dump({'source':SOURCE,'updated':now.isoformat(timespec='minutes'),'updated_utc':now.strftime('%Y-%m-%d %H:%M UTC'),'items':items,'cache':cache,
               'counts':{mk:sum(1 for r in items.values() if r['market']==mk) for mk in U},'universe':{mk:len(v) for mk,v in U.items()}},open(OUT,'w'),default=str)
    log(f"fundamentals: refreshed {len(todo)-fails}/{len(todo)} (due {len(pri)}), shown US {sum(r['market']=='US' for r in items.values())}/{len(U['US'])}, "
        f"India {sum(r['market']=='IN' for r in items.values())}/{len(U['IN'])}; SEC-checked {nchk}, held back {nheld}")
def load(root=ROOT):
    try: return json.load(open(f"{root}/data/fundamentals.json"))
    except Exception: return {}
if __name__=='__main__':
    from common import log
    try: run(log=log)
    except Exception as ex: log(f"fundamentals skipped: {type(ex).__name__}: {ex}")
