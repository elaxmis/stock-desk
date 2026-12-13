"""Fundamentals tab and score (RULES.md 16). Display only: never used by the live rules, the ranking or alerts.
Universe: the whole US swing universe, S&P 500 + Nasdaq-100 + S&P 400 (screens.swing_us_universe; review fix 7), and Nifty 500 (screens.in_universe).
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
CHUNK=60; PAUSE=2; BACKOFF=(20,60)   # Yahoo politeness as in analysts.py: chunks with a pause, failed names retried after a backoff
WEIGHTS={'growth':35,'valuation':25,'balance':20,'quality':10,'sentiment':10}
# score components: (field, +1 higher is better / -1 lower is better)
COMP={'growth':[('rev_yoy',1),('ni_yoy',1),('rev_cagr3',1),('ni_cagr3',1)],'valuation':[('fpe',-1),('peg',-1)],
      'balance':[('net_cash_mcap',1),('de',-1)],'quality':[('op_margin',1),('roe',1)],'sentiment':[('upside',1)]}
BOUNDS={'fpe':(-2000,2000),'peg':(-100,100),'rev_yoy':(-95,2000),'ni_yoy':(-5000,5000),'rev_cagr3':(-90,500),'ni_cagr3':(-90,1000),
        'op_margin':(-1000,100),'roe':(-1000,1000),'de':(0,100),'fcf_yield':(-100,100),'net_cash_mcap':(-1000,100),'beta':(-5,8),
        'promoter':(0,100),'mcap':(1e6,1e14),'upside':(-95,500)}
TOL={'revenue':0.03,'net_income':0.03,'cash':0.10,'debt':0.10}   # like-for-like tolerance vs SEC (definitions are matched, so tight)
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

def sec_series(facts,f,end=None):
    """Annual SEC values for field f (first-filed per fiscal year), oldest first: [(end, val)]; must reach Yahoo's fiscal year end if given."""
    import edgar_facts as E
    a=[(x[0],x[1]) for x in E.annual(facts.get(f) or [])]
    if end and (not a or (dt.date.fromisoformat(a[-1][0])-dt.date.fromisoformat(end)).days<-10): return None
    return a or None
def sec_check(ann,info,facts,financial=False):
    """Like-for-like comparison of Yahoo with SEC EDGAR (US). Returns ({field: 'ok'|'sec'|'off'|'n/m'|None}, sec values, replacements).
    revenue / net income: latest fiscal year (end within 10 days); Yahoo passes if it matches ANY figure the company filed for that year
    (revenue: every revenue concept; net income: total or after preferred dividends). cash: Yahoo total cash vs cash, cash + short-term
    investments, or the combined concept. debt: Yahoo total debt vs every definition rebuilt from the filing (long-term incl. current
    portion, with/without short-term borrowings, operating and finance leases), same balance-sheet date. Revenue / net income: when
    Yahoo matches none, the filed annual series is used instead ('sec'); else 'off' (held back). Cash / debt are never replaced
    (a total rebuilt from tags can be partial), only held. Banks, insurers and other financials: net cash and
    D/E are not meaningful ('n/m'), and revenue definitions differ, so a revenue mismatch is held back rather than replaced."""
    import edgar_facts as E
    res={}; sv={}; rep={}
    if not facts: return res,sv,rep
    for f in ('revenue','net_income'):
        y=(ann.get(f) or [])[-1:] ; a=E.annual(facts.get(f) or [])
        if not y or not a: res[f]=None; continue
        end=dt.date.fromisoformat(y[0][0]); near=lambda x: abs((dt.date.fromisoformat(x[1] if len(x)>3 else x[0])-end).days)<=10
        m=[x for x in a if near(x)]
        if not m: res[f]=None; continue
        sv[f]=m[-1][1]; alts=[sv[f]]
        dur=lambda r: r[0] and 330<=(dt.date.fromisoformat(r[1])-dt.date.fromisoformat(r[0])).days<=400
        if f=='revenue': alts+=[r[2] for r in facts.get('revenue_all') or [] if dur(r) and near(r)]
        else: alts+=[r[2] for r in facts.get('ni_common') or [] if dur(r) and near(r)]
        if any((rel_diff(y[0][1],v) or 0)<=TOL[f] for v in alts): res[f]='ok'; continue
        ser=None if (f=='revenue' and financial) else sec_series(facts,f,y[0][0])
        if ser and len(ser)>=2:
            v=lambda k: ser[-k][1] if len(ser)>=k else None
            p='rev' if f=='revenue' else 'ni'
            rep[p+'_yoy']=growth(v(1),v(2)); rep[p+'_cagr3']=cagr(v(1),v(4),3); res[f]='sec'
        else: res[f]='off'
    i=info or {}; mc=fnum(i.get('marketCap')) or 0; floor=0.01*mc   # differences under 1% of market cap barely move net cash / market cap
    if financial: res['cash']=res['debt']='n/m'; return res,sv,rep
    b=E.balance(facts)
    if not b: return res,sv,rep
    match=lambda y,opts,tol: y is not None and any((rel_diff(y,o) or 0)<=tol or abs(y-o)<=floor for o in opts)
    yc,yd=fnum(i.get('totalCash')),fnum(i.get('totalDebt'))
    # cash and debt are checked but never replaced: filers tag securities and debt under many concepts (per segment, finance arm,
    # instrument, custom tags), so a total rebuilt from the filing can be partial; a Yahoo value matching no definition is held
    if b.get('debt_opts') and yd is not None:
        sv['debt']=b.get('debt') if b.get('debt') is not None else b['debt_opts'][0]
        res['debt']='ok' if match(yd,b['debt_opts'],TOL['debt']) else 'off'
    if b.get('cash_opts') and yc is not None:
        sv['cash']=b['cash']
        res['cash']='ok' if match(yc,b['cash_opts'],TOL['cash']) else 'off'
    return res,sv,rep
AFFECTS={'revenue':('rev_yoy','rev_cagr3'),'net_income':('ni_yoy','ni_cagr3'),'cash':('net_cash','net_cash_mcap'),'debt':('net_cash','net_cash_mcap','de')}
def publish(m,checks,good,rep=None,financial=False):
    """Apply the cross-check: 'sec' fields take the value rebuilt from the SEC filing (listed in 'from SEC'); 'off' fields the last good
    value (flagged) or None. Financials: net cash and D/E not meaningful (None)."""
    out=dict(m); held=[]; sec=[]; rep=rep or {}
    ok=lambda k,v: v is None or k not in BOUNDS or BOUNDS[k][0]<=v<=BOUNDS[k][1]
    for f,st in (checks or {}).items():
        if st=='sec':
            for k in AFFECTS[f]:
                if k in rep:
                    v=rep[k]; out[k]=(round(v,4) if isinstance(v,float) else v) if ok(k,v) else None; sec.append(k)
        if st=='off':
            for k in AFFECTS[f]: out[k]=(good or {}).get(k); held.append(k)
    if financial:
        for k in ('net_cash','net_cash_mcap','de'): out[k]=None
    return out,sorted(set(held)),sorted(set(sec)-set(held))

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
    try: inc=tk.income_stmt; ann=annual_series(inc)
    except Exception: inc=None; ann={}
    if t.endswith('.NS'):   # India scorecard: Yahoo statements (~4 years); the US scorecard uses SEC filings
        import scorecard as SCD
        try: ann['st']=SCD.statements(inc,tk.balance_sheet,tk.cashflow)
        except Exception: pass
    keep={k:info.get(k) for k in ('forwardPE','pegRatio','trailingPegRatio','operatingMargins','returnOnEquity','debtToEquity','totalCash',
          'totalDebt','freeCashflow','marketCap','beta','heldPercentInsiders','financialCurrency','currency','earningsTimestamp','shortName')}
    return keep,ann

def fetch_all(todo,fetch,log=print,sleep=time.sleep):
    """{ticker: result} for the names that answered; chunked with a pause, failures (rate limits) retried after BACKOFF. Returns (got, failed)."""
    def one(t):
        try: return t,fetch(t),None
        except Exception as ex: return t,None,type(ex).__name__
    got={}; left=list(todo)
    for k in range(len(BACKOFF)+1):
        if not left: break
        res=[]
        with ThreadPoolExecutor(WORKERS) as ex:
            for i in range(0,len(left),CHUNK):
                if i: sleep(PAUSE)
                res+=list(ex.map(one,left[i:i+CHUNK]))
        got.update({t:r for t,r,_ in res if r is not None}); err=[(t,e) for t,r,e in res if r is None]
        left=[t for t,_ in err]
        if not left or len(left)<max(3,0.05*len(todo)): break   # a few dead tickers are not a rate limit: no backoff, retried next run
        if k<len(BACKOFF): log(f"fundamentals: {len(left)} Yahoo fetches failed ({err[0][1]}), retry after {BACKOFF[k]}s"); sleep(BACKOFF[k])
    return got,left

def run(log=print,now=None,fetch=fetch_one,edgar=None,sleep=time.sleep):
    import screens as SC, analysts as AN
    now=now or dt.datetime.now(dt.timezone.utc)
    try: old=json.load(open(OUT))
    except Exception: old={}
    cache=old.get('cache',{})
    USU=SC.swing_us_universe(); INU=SC.in_universe()   # US: the whole swing universe incl. the S&P 400 (review fix 7)
    U={'US':[u['Symbol'] for u in USU],'IN':[u['Symbol'] for u in INU]}
    names={u['Symbol']:(u.get('Name'),u.get('Sector')) for u in USU+INU}
    allt=U['US']+U['IN']
    def due2(t):   # India names without statements for the scorecard yet come right after new names / fresh earnings
        p=due(cache.get(t),now)
        return 1.5 if p is None and t in U['IN'] and 'st' not in (cache.get(t) or {'st':1}) else p
    pri=sorted((p,t) for t in allt for p in [due2(t)] if p is not None)
    todo=[t for _,t in pri[:BUDGET]]; T0=time.time(); tm={}   # step timings for the run log (runtime watch, review fix 7)
    got,failed=fetch_all(todo,fetch,log,sleep); fails=len(failed)
    for t in todo:
            r=got.get(t)
            if r is None: continue
            info,ann=r; c=cache.get(t,{}); st=ann.pop('st',None)
            c.update({'at':now.isoformat(),'info':info,'ann':ann,'earn_ts':fnum(info.get('earningsTimestamp'))}); cache[t]=c
            if st is not None: c['st']=st
    tm['yahoo']=time.time()-T0
    # SEC EDGAR for the US names (weekly per name, limited per run); failures leave the SEC check empty
    if edgar is None:
        import edgar_facts as E
        try: facts=E.fetch_compact(U['US'],EDGAR_DIR,max_age_days=REFRESH_DAYS,log=log,budget=EDGAR_BUDGET)
        except Exception as ex: log(f"fundamentals: SEC EDGAR unavailable ({type(ex).__name__})"); facts={}
    else: facts=edgar
    tm['sec_facts']=time.time()-T0-sum(tm.values())
    # scorecard inputs (RULES.md 16): SEC governance events + full-text phrases (US), NSE pledge (India)
    import scorecard as SCD
    ev={}; ft=None; pledge={}
    if edgar is None:
        try:
            ciks=E.cik_map_cached(lambda u: __import__('requests').get(u,headers=E.SEC_UA,timeout=30).json(),EDGAR_DIR,log)
            ev=E.fetch_events(U['US'],ciks,EDGAR_DIR,now.date(),log=log,budget=EDGAR_BUDGET)
            ff=f"{EDGAR_DIR}/_fulltext.json"; old_ft=json.load(open(ff)) if os.path.exists(ff) else {}
            if old_ft.get('date')==now.date().isoformat(): ft=old_ft.get('hits')
            else:
                ft=E.fetch_fulltext([ciks[t] for t in U['US'] if t in ciks],now.date(),log=log)
                if ft is not None: json.dump({'date':now.date().isoformat(),'hits':ft},open(ff,'w'))
                else: ft=old_ft.get('hits')
            ft={k:{int(c):v for c,v in d.items()} for k,d in (ft or {}).items()}; cikof=ciks
        except Exception as ex: log(f"fundamentals: SEC events unavailable ({type(ex).__name__})"); cikof={}
        tm['sec_events']=time.time()-T0-sum(tm.values())
        try:
            import nse_holding as NH; pledge=NH.fetch(U['IN'],cache,now,log=log)
        except Exception as ex: log(f"fundamentals: NSE pledge unavailable ({type(ex).__name__})")
    else: cikof={}
    tm['nse']=time.time()-T0-sum(tm.values()) if edgar is None else 0.0
    A=AN.load(); items={}; nheld=0; nchk=0
    for mk,lst in U.items():
        rows=[]
        for t in lst:
            c=cache.get(t)
            if not c or not c.get('at') or (now-dt.datetime.fromisoformat(c['at'])).days>STALE_DAYS: continue
            m=derive(c.get('info'),c.get('ann') or {},(A.get(t) or {}).get('upside_pct'))
            fin=(names.get(t,(None,None))[1] or '')=='Financials'
            checks,sv,rep=sec_check(c.get('ann') or {},c.get('info'),facts.get(t),fin) if mk=='US' else ({},{},{})
            pub,held,secf=publish(m,checks,c.get('good'),rep,fin and mk=='US')
            good=dict(c.get('good') or {}); good.update({k:v for k,v in pub.items() if k not in held}); c['good']=good
            nheld+=bool(held); nchk+=any(v=='ok' for v in checks.values())
            rows.append(dict(pub,from_sec=secf,financial=fin and mk=='US',ticker=t,name=names.get(t,(None,))[0] or (c.get('info') or {}).get('shortName'),sector=(names.get(t,(None,None))[1] or None),market=mk,checks=checks,held=held,
                             sec={k:round(v) for k,v in sv.items()},at=c['at'][:10]))
        score_rows(rows)
        sc_rows=[]
        for r in rows:   # absolute scorecard: measures, bands, red flags, verdict (display only)
            c=cache.get(r['ticker']) or {}
            try:
                if mk=='US': mx,nt=SCD.us_measures(facts.get(r['ticker']),c.get('info'),r,ev.get(r['ticker']) if r['ticker'] in ev else None,r['financial'],now.date())
                else: mx,nt=SCD.in_measures(c.get('st') or {},c.get('info'),r,(names.get(r['ticker'],(None,None))[1] or '')=='Financials',pledge.get(r['ticker']))
            except Exception as ex: mx,nt={},{'_':f'measures failed ({type(ex).__name__})'}
            sc_rows.append({'sector':r.get('sector'),'m':mx,'notes':nt,'row':r})
        SCD.relative(sc_rows)
        for x in sc_rows:
            r=x['row']; fin=r['financial'] or (mk=='IN' and (r.get('sector') or '')=='Financials')
            s_=SCD.score(x['m'],mk,fin,x['notes'],sector=r.get('sector'))
            if mk=='US' and cikof.get(r['ticker']) and ft:
                for kind,lab in (('going_concern','going-concern doubt'),('material_weakness','material weakness')):
                    hit=ft.get(kind,{}).get(cikof[r['ticker']])
                    if hit and x['m'].get('fy_end') and hit[0]>x['m']['fy_end']:
                        s_['why'].append(f"check: '{lab}' wording found in the latest 10-K ({hit[0]}) by SEC full-text search; may be risk-factor text, not scored"); s_.setdefault('checks',[]).append(kind)
            if '_' in x['notes']: s_['why'].insert(0,x['notes']['_'])
            r['sc']=s_; r['mx']={k:(round(v,4) if isinstance(v,float) else v) for k,v in x['m'].items()}
        for i,r in enumerate(sorted(rows,key=lambda r:-r['score'])): r['rank']=i+1; r['of']=len(rows)
        items.update({r['ticker']:r for r in rows})
    json.dump({'source':SOURCE,'updated':now.isoformat(timespec='minutes'),'updated_utc':now.strftime('%Y-%m-%d %H:%M UTC'),'items':items,'cache':cache,
               'counts':{mk:sum(1 for r in items.values() if r['market']==mk) for mk in U},'universe':{mk:len(v) for mk,v in U.items()}},open(OUT,'w'),default=str)
    log(f"fundamentals: refreshed {len(todo)-fails}/{len(todo)} (due {len(pri)}), shown US {sum(r['market']=='US' for r in items.values())}/{len(U['US'])}, "
        f"India {sum(r['market']=='IN' for r in items.values())}/{len(U['IN'])}; SEC-checked {nchk}, held back {nheld}; "
        f"US verdicts {sum(1 for r in items.values() if r['market']=='US' and (r.get('sc') or {}).get('verdict') not in (None,'Incomplete'))}; "
        +"time "+", ".join(f"{k} {v:.0f}s" for k,v in {**tm,'score':time.time()-T0-sum(tm.values())}.items()))
def load(root=ROOT):
    try: return json.load(open(f"{root}/data/fundamentals.json"))
    except Exception: return {}
if __name__=='__main__':
    from common import log
    try: run(log=log)
    except Exception as ex: log(f"fundamentals skipped: {type(ex).__name__}: {ex}")
