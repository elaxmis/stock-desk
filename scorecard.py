"""Fundamentals scorecard (RULES.md 16): measures from SEC filings (US, ~10y) or Yahoo statements (India, ~4y), absolute 0-5 bands from
config/fundamentals_score.yaml, area scores, red-flag penalties and a verdict. Display only: not used by the rules, the ranking or alerts.
Pure functions (no network), unit-tested in tests/test_scorecard.py. Missing data is N/A (never 0): the area is rescaled."""
import datetime as dt, os, statistics, yaml
CFG_PATH=os.path.join(os.path.dirname(os.path.abspath(__file__)),'config','fundamentals_score.yaml')
_CFG=None
def cfg():
    global _CFG
    if _CFG is None: _CFG=yaml.safe_load(open(CFG_PATH))
    return _CFG
def D(s): return dt.date.fromisoformat(s)
def _div(a,b): return a/b if a is not None and b not in (None,0) else None
def _cagr(new,old,yrs): return (new/old)**(1/yrs)-1 if new and old and new>0 and old>0 and yrs>0 else None
def _mean(xs): xs=[x for x in xs if x is not None]; return sum(xs)/len(xs) if xs else None

# ---------- bands, score, verdict ----------
def bandspec(key,c=None,market=None,sector=None):
    """Band definition: growth profile (US tech) > market override (bands_US) > shared bands."""
    c=c or cfg(); gp=c.get(f'growth_profile_{market}') or {}
    if sector in (gp.get('sectors') or []) and key in (gp.get('bands') or {}): return gp['bands'][key]
    return (c.get(f'bands_{market}') or {}).get(key) or c['bands'].get(key)
def band(key,v,c=None,market=None,sector=None):
    """0-5 band score for a measure value (None -> None)."""
    if v is None: return None
    b=bandspec(key,c,market,sector)
    if not b: return None
    for bound,s in b['bands']:
        if (b['dir']=='higher' and v>=bound) or (b['dir']=='lower' and v<=bound): return s
    return 0
LABEL={'rev_cagr_5y':'revenue CAGR','eps_cagr_5y':'EPS CAGR','growth_consistency':'years of revenue growth','roic_3y':'ROIC 3y avg','roe_3y':'ROE 3y avg',
       'op_margin_vs_sector':'op. margin vs sector','fcf_positive':'FCF-positive years','de':'D/E','interest_coverage':'interest coverage','nd_ebitda':'net debt / EBITDA',
       'current_ratio':'current ratio','pe_vs_sector':'fwd P/E vs sector','peg':'PEG','ev_ebitda_vs_sector':'EV/EBITDA vs sector','fcf_yield':'FCF yield',
       'gm_level':'gross margin','gm_stability':'gross margin st. dev.','roic_persistence':'years ROIC ≥ 12%','rev_steadiness':'years revenue fell',
       'filing_record':'restatements / auditor changes / late filings (3y)','dilution_5y':'share dilution','roic_trend':'ROIC trend','shareholder_yield':'shareholder yield',
       'payout_ratio':'payout ratio','promoter_holding':'promoter holding','pledge_pct':'promoter pledge','upside':'analyst target upside','roa':'ROA','equity_assets':'equity / assets','sbc_rev':'stock comp / revenue'}
PCT={'rev_cagr_5y','eps_cagr_5y','roic_3y','roe_3y','op_margin_vs_sector','pe_vs_sector','ev_ebitda_vs_sector','fcf_yield','gm_level','gm_stability','dilution_5y',
     'roic_trend','shareholder_yield','sbc_rev','payout_ratio','promoter_holding','pledge_pct','upside','roa','equity_assets','growth_consistency','fcf_positive','roic_persistence','rev_steadiness'}
def fmtv(k,v):
    if v is None: return 'N/A'
    if k in ('growth_consistency','fcf_positive','roic_persistence','rev_steadiness'): return f"{v*100:.0f}% of years"
    if k in ('op_margin_vs_sector','roic_trend','gm_stability'): return f"{v*100:+.1f}pp" if k!='gm_stability' else f"{v*100:.1f}pp"
    if k in PCT: return f"{v*100:.1f}%"
    if k=='filing_record': return f"{v:.0f}"
    return f"{v:.2f}x"
def reason(k,v,s,c=None,note=None,market=None,sector=None):
    """One line: 'ROIC 3y avg 22.0% (≥ 20.0%) → 5/5'."""
    lab=LABEL.get(k,k)
    if note and v is None: return f"{lab}: {note}" if note.startswith('n/m') else f"{lab}: N/A ({note})"
    if v is None: return f"{lab}: N/A"
    b=bandspec(k,c,market,sector); hit=next(((bd,sc) for bd,sc in b['bands'] if (b['dir']=='higher' and v>=bd) or (b['dir']=='lower' and v<=bd)),None)
    th='' if hit is None or abs(hit[0])>=999 else f" ({'≥' if b['dir']=='higher' else '≤'} {fmtv(k,hit[0])})"
    return f"{lab} {fmtv(k,v)}{th} → {s}/5"+(f" · {note}" if note else '')
def _cond(m,c,market):
    k,op,x=c; v=m.get(k)
    if isinstance(x,dict): x=x.get(market)
    if v is None or x is None: return False
    return {'>':v>x,'>=':v>=x,'<':v<x,'<=':v<=x,'==':v==x}[op]
def score(m,market,financial=False,notes=None,c=None,sector=None):
    """m: measures (None = N/A). Returns {'score','verdict','incomplete','areas','flags','why','missing'}."""
    c=c or cfg(); notes=notes or {}; areas={a:list(ms) for a,ms in c['areas'][market].items()}
    if financial:
        drop=set(c['financials']['drop'])
        areas={a:[k for k in ms if k not in drop] for a,ms in areas.items()}
        for a,ks in c['financials']['add'].items(): areas[a]=areas.get(a,[])+ks
    why=[]; pts={}; got_w=0; tot=0; n=0; miss=0
    for a,ks in areas.items():
        sc=[]
        for k in ks:
            if m.get(k) is None and str(notes.get(k,'')).startswith('n/m'):   # not meaningful: not scored and not counted as missing
                why.append(f"{a.replace('_',' ')}: "+reason(k,None,None,c,notes[k])); continue
            s=band(k,m.get(k),c,market,sector); n+=1; miss+=s is None
            why.append(f"{a.replace('_',' ')}: "+reason(k,m.get(k),s,c,notes.get(k),market,sector))
            if s is not None: sc.append(s)
        if sc and ks:
            w=c['weights'][a]; pts[a]=round(sum(sc)/(5*len(sc))*w,1); tot+=sum(sc)/(5*len(sc))*w; got_w+=w
        else: pts[a]=None
    raw=tot/got_w*100 if got_w else None   # areas without any data are left out and the total rescaled to 100
    flags=[f for f in c['red_flags'] if f.get('enabled',True) and f.get('market',market)==market and sector not in (f.get('exclude_sectors') or [])
           and all(_cond(m,x,market) for x in f['when'])]
    pen=sum(f['penalty'] for f in flags)
    total=None if raw is None else max(0.0,raw-pen)
    for f in flags: why.append(f"red flag ({f['severity']}): {f['text']} → −{f['penalty']}" if f['penalty'] else f"note: {f['text']} (no penalty)")
    highs=sum(f['severity']=='high' for f in flags)
    verdict=None if total is None else next(v for t,v in c['verdicts'] if total>=t)
    if highs>=2: verdict='Avoid'; why.append('two high-severity red flags → Avoid regardless of score')
    inc=n>0 and miss/n>c['incomplete_missing_share']
    if n and miss/n>c.get('no_grade_missing_share',0.5) and highs<2: verdict='Incomplete'   # mostly N/A: no grade (two high flags still say Avoid)
    return {'score':None if total is None else round(total,1),'verdict':verdict,'incomplete':inc,'areas':pts,'missing':f"{miss}/{n}",
            'flags':[f['key'] for f in flags if f['penalty']],'notes':[f['key'] for f in flags if not f['penalty']],'high':highs,'why':why}

def apply_bounds(m,notes,c=None):
    for k,(lo,hi) in (c or cfg())['bounds'].items():
        if m.get(k) is not None and not lo<=m[k]<=hi: notes[k]=f"held: {m[k]:.3g} outside sanity range"; m[k]=None
    return m

# ---------- sector-relative measures (one market at a time) ----------
def relative(rows,min_peers=5):
    """rows: [{'sector','m':measures}] -> sets op_margin_vs_sector, pe_vs_sector, ev_ebitda_vs_sector from the sector median
    (the market median when the sector has fewer than min_peers values)."""
    for src,dst,diff in (('op_margin','op_margin_vs_sector',True),('fpe','pe_vs_sector',False),('ev_ebitda','ev_ebitda_vs_sector',False)):
        ok=lambda v: v is not None and (diff or v>0)
        allv=[r['m'][src] for r in rows if ok(r['m'].get(src))]
        by={}
        for r in rows:
            if ok(r['m'].get(src)): by.setdefault(r.get('sector'),[]).append(r['m'][src])
        for r in rows:
            v=r['m'].get(src); peers=by.get(r.get('sector')) or []
            if len(peers)<min_peers: peers=allv
            if v is None or not peers: r['m'][dst]=None; continue
            med=statistics.median(peers)
            if diff: r['m'][dst]=v-med
            elif v<=0: r['m'][dst]=999.0 if src=='fpe' else None   # forward losses: most expensive band
            else: r['m'][dst]=v/med-1 if med>0 else None
    return rows

# ---------- US: SEC companyfacts ----------
def _ann(fc,f):
    import edgar_facts as E
    return {e:v for e,v,_ in E.annual((fc or {}).get(f) or [])}
def _at(series,end,tol=10):
    if end in series: return series[end]
    for e,v in series.items():
        if abs((D(e)-D(end)).days)<=tol: return v
    return None
def _inst(fc,f,end,tol=10):
    rows=[r for r in (fc or {}).get(f) or [] if not r[0] and abs((D(r[1])-D(end)).days)<=tol]
    return min(rows,key=lambda r:r[3])[2] if rows else None
def share_ratio(fc,end_new,end_old):
    """Diluted weighted shares at end_new / end_old, chained from year-on-year ratios taken within one filing (split-free)."""
    rows=[r for r in (fc or {}).get('shares_dil') or [] if r[0] and 330<=(D(r[1])-D(r[0])).days<=400]
    ends=sorted({r[1] for r in rows}); ends=[e for e in ends if D(end_old)-dt.timedelta(days=10)<=D(e)<=D(end_new)+dt.timedelta(days=10)]
    if len(ends)<2: return None
    ratio=1.0
    for a,b in zip(ends,ends[1:]):
        if not 330<=(D(b)-D(a)).days<=400: return None
        fil=min(r[3] for r in rows if r[1]==b)   # the filing that first reported year b also restates year a on the same basis
        nb=[r[2] for r in rows if r[1]==b and r[3]==fil]; na=[r[2] for r in rows if r[1]==a and r[3]==fil]
        if not nb or not na or na[0]<=0: return None
        ratio*=nb[0]/na[0]
    return ratio if abs((D(ends[0])-D(end_old)).days)<=10 and abs((D(ends[-1])-D(end_new)).days)<=10 else None
def debt_at(fc,e):
    """Main debt on balance-sheet date e; 0 when no debt concept is dated e and none was reported in the year before (no borrowings);
    None when debt was reported recently but not on e (unknown)."""
    import edgar_facts as E
    b=E.balance(fc,on=e) or {}
    if b.get('debt') is not None: return b['debt'],b.get('cash')
    bs=(fc or {}).get('bs') or {}; cs=set(E.DEBT_TOTAL)|set(E._flat(E.DEBT_PAIRS))|set(E.DEBT_SHORT)
    recent=any(0<=(D(e)-D(x[0])).days<=400 and x[1] for c in cs for x in bs.get(c) or [])
    return (None if recent else 0.0),b.get('cash')
IC_FLOOR=0.05   # invested capital (debt + equity − cash) at or under 5% of revenue: ROIC is n/m (a near-zero denominator gives meaningless %)
NM='n/m'
def roic_measures(m,notes,rv,trend=True):
    """ROIC 3y avg, persistence and trend from yearly ROIC values (oldest first; NM = tiny/negative invested capital).
    Any n/m year in a window makes that measure n/m (not scored, area rescaled)."""
    nm='n/m: invested capital ≤ 5% of revenue or negative'
    if len(rv)>=3:
        if NM in rv[-3:]: notes['roic_3y']=nm
        else: m['roic_3y']=_mean(rv[-3:])
    if len(rv)>=4:
        w=rv[-5:]
        if NM in w: notes['roic_persistence']=nm
        else: m['roic_persistence']=sum(x>=0.12 for x in w)/len(w)
    if trend and len(rv)>=6:
        if NM in rv[-6:]: notes['roic_trend']=nm
        else: m['roic_trend']=_mean(rv[-3:])-_mean(rv[-6:-3])
def us_measures(fc,info,row,events,financial,today):
    """Measures from SEC filings (+ Yahoo price data already cross-checked in row). Returns (m, notes)."""
    import edgar_facts as E
    m={}; notes={}; i=info or {}
    R=_ann(fc,'revenue'); ends=sorted(R)
    if not ends or (today-D(ends[-1])).days>550: return m,{'_':'no recent annual filing in SEC data (foreign filer or not reported)'}
    ends=ends[-11:]; last=ends[-1]
    NI,OCF,CAP,SBC=_ann(fc,'net_income'),_ann(fc,'cfo'),_ann(fc,'capex'),_ann(fc,'sbc')
    OP,PT,TX,INT,DA=_ann(fc,'op_income'),_ann(fc,'pretax'),_ann(fc,'tax'),_ann(fc,'interest'),_ann(fc,'da')
    GP,COST,DIV,BUY,ISS=_ann(fc,'gross_profit'),_ann(fc,'cost_rev'),_ann(fc,'div'),_ann(fc,'buyback'),_ann(fc,'issue')
    g=lambda S,e: _at(S,e)
    def yrs_back(k):   # FY end about k years before the last one
        x=[e for e in ends if abs((D(last)-D(e)).days-365*k)<=20]; return x[0] if x else None
    e5,e3=yrs_back(5),yrs_back(3)
    m['rev_cagr_5y']=_cagr(g(R,last),g(R,e5),5) if e5 else None
    if e5:
        n1,n0=g(NI,last),g(NI,e5); sr=share_ratio(fc,last,e5)
        m['dilution_5y']=sr-1 if sr else None
        if n0 is not None and n0>0 and n1 is not None and sr:
            m['eps_cagr_5y']=-1.0 if n1<=0 else ((n1/n0)/sr)**(1/5)-1
            if n1<=0: notes['eps_cagr_5y']='loss in the latest year'
    yoy=[(g(R,b)/g(R,a)-1) for a,b in zip(ends,ends[1:]) if g(R,a) and g(R,b) and 330<=(D(b)-D(a)).days<=400]
    if len(yoy)>=5: m['growth_consistency']=sum(x>0 for x in yoy[-5:])/5
    if len(yoy)>=5: m['rev_steadiness']=sum(x<0 for x in yoy[-10:])/len(yoy[-10:])
    debt_ok=(row.get('checks') or {}).get('debt')!='off'; cash_ok=(row.get('checks') or {}).get('cash')!='off'
    ebit=lambda e: g(OP,e) if g(OP,e) is not None else (g(PT,e)+g(INT,e) if g(PT,e) is not None and g(INT,e) is not None else None)
    eq=lambda e: _inst(fc,'equity',e)
    roic={}
    if not financial:
        for e in ends[-6:]:
            dbt,csh=debt_at(fc,e); x=ebit(e); q=eq(e); b={'debt':dbt,'cash':csh}
            if x is None or q is None or dbt is None or csh is None: continue
            pt,tx=g(PT,e),g(TX,e); t=min(0.35,max(0.0,tx/pt)) if pt and pt>0 and tx is not None else 0.21
            ic=b['debt']+q-b['cash']
            roic[e]=x*(1-t)/ic if ic>IC_FLOOR*abs(g(R,e) or 0) and ic>0 else NM   # tiny or negative invested capital: n/m
        if not debt_ok: notes['roic_3y']=notes['roic_trend']=notes['roic_persistence']='held: SEC debt check differs'
        else: roic_measures(m,notes,[roic[e] for e in sorted(roic)])
    roe=[]
    for a,b in zip(ends,ends[1:]):
        qa,qb,n=eq(a),eq(b),g(NI,b)
        if qa and qb and qa>0 and qb>0 and n is not None: roe.append(n/((qa+qb)/2))
        elif b in ends[-3:]: roe.append(None)
    r3=roe[-3:]; m['roe_3y']=_mean(r3) if len(r3)==3 and None not in r3 else None
    if len(r3)==3 and None in r3: notes['roe_3y']='equity zero or negative'
    rl=g(R,last); x=ebit(last)
    m['op_margin']=_div(x,rl)
    fcf=[g(OCF,e)-g(CAP,e) for e in ends[-5:] if g(OCF,e) is not None and g(CAP,e) is not None]   # capex must be filed (a missing tag is not zero)
    if len(fcf)>=4 and not financial: m['fcf_positive']=sum(v>0 for v in fcf)/len(fcf)
    ql=eq(last); m['equity_neg']=None if ql is None else int(ql<0)
    mc=row.get('mcap'); yd=i.get('totalDebt'); yc=i.get('totalCash')
    if not financial:
        m['de']=row.get('de') if ql is None or ql>0 else None
        if ql is not None and ql<=0: notes['de']='equity zero or negative (N/A per US spec)'
        if 'de' in (row.get('held') or []): m['de']=None; notes['de']='held: SEC debt check differs'
        iv=g(INT,last)
        if x is not None and iv and iv>0: m['interest_coverage']=x/iv
        elif x is not None and yd is not None and mc and yd<0.01*mc: m['interest_coverage']=99.0; notes['interest_coverage']='no meaningful debt'
        da=g(DA,last); ebitda=x+da if x is not None and da is not None else None
        if yd is not None and yc is not None and debt_ok and cash_ok and ebitda is not None:
            nd=yd-yc
            m['nd_ebitda']=nd/ebitda if ebitda>0 else (99.0 if nd>0 else -1.0)
            if ebitda<=0: notes['nd_ebitda']='EBITDA zero or negative'
            if ebitda>0 and mc: m['ev_ebitda']=(mc+nd)/ebitda
        elif not (debt_ok and cash_ok): notes['nd_ebitda']=notes['ev_ebitda_vs_sector']='held: SEC cash/debt check differs'
        ca,cl=_inst(fc,'cur_assets',last),_inst(fc,'cur_liab',last); m['current_ratio']=_div(ca,cl)
        gp={e:(g(GP,e) if g(GP,e) is not None else (g(R,e)-g(COST,e) if g(COST,e) is not None and g(R,e) else None)) for e in ends[-5:]}
        gm=[gp[e]/g(R,e) for e in ends[-5:] if gp[e] is not None and g(R,e)]
        m['gm_level']=gm[-1] if gm and gp[last] is not None else None
        m['gm_stability']=statistics.pstdev(gm) if len(gm)>=4 else None
        own=[g(OCF,e)-g(CAP,e)-g(SBC,e) for e in ends[-3:] if None not in (g(OCF,e),g(CAP,e),g(SBC,e))]
        m['fcf_yield']=_mean(own)/mc if len(own)==3 and mc else None
        if len(own)<3: notes['fcf_yield']='capex or stock comp not filed under a known tag'
    else:
        a=_inst(fc,'assets',last); m['roa']=_div(g(NI,last),a); m['equity_assets']=_div(ql,a)
    m['fpe']=row.get('fpe'); m['peg']=row.get('peg') if row.get('peg') and row['peg']>0 else None
    m['upside']=row['upside']/100 if row.get('upside') is not None else None
    if mc:
        ret=(g(DIV,last) or 0)+(g(BUY,last) or 0)-(g(ISS,last) or 0)
        m['shareholder_yield']=ret/mc if g(OCF,last) is not None else None
    m['sbc_rev']=_div(g(SBC,last),rl)
    on=[g(OCF,e) for e in ends[-5:]]; nn=[g(NI,e) for e in ends[-5:]]
    if len(ends)>=5 and None not in on and None not in nn and sum(nn)>0: m['cash_conversion_5y']=sum(on)/sum(nn)
    if e3 and not financial and debt_ok:
        d1,d0=debt_at(fc,last)[0],debt_at(fc,e3)[0]
        dc,pc=_cagr(d1,d0,3),_cagr(g(NI,last),g(NI,e3),3)
        if dc is not None and pc is not None and rl and d1>=0.1*rl: m['debt_vs_profit_3y']=dc-pc   # only when debt is material (>= 10% of revenue)
    if e3 and not financial:
        rc,rg=_cagr(_inst(fc,'receivables',last),_inst(fc,'receivables',e3),3),_cagr(g(R,last),g(R,e3),3)
        if rc is not None and rg is not None: m['receivables_vs_rev_3y']=rc-rg
    if events is not None:
        k=lambda kind: sum(1 for _,x in events if x==kind)
        m['restatements'],m['auditor_changes'],m['late_filings'],m['amended_10ks']=k('restatement'),k('auditor_change'),k('late_filing'),k('amended_10k')
        m['filing_record']=m['restatements']+m['auditor_changes']+m['late_filings']
    m['fy_end']=last
    return apply_bounds(m,notes),notes

# ---------- India: Yahoo statements ----------
ROWS={'revenue':['Total Revenue','Operating Revenue'],'ni':['Net Income Common Stockholders','Net Income'],'ebit':['EBIT','Operating Income'],
      'interest':['Interest Expense'],'pretax':['Pretax Income'],'tax':['Tax Provision'],'gp':['Gross Profit'],'shares':['Diluted Average Shares'],
      'debt':['Total Debt'],'equity':['Stockholders Equity','Common Stock Equity'],'cash':['Cash And Cash Equivalents','Cash Cash Equivalents And Short Term Investments'],
      'ca':['Current Assets'],'cl':['Current Liabilities'],'assets':['Total Assets'],'recv':['Accounts Receivable','Receivables'],
      'ocf':['Operating Cash Flow'],'capex':['Capital Expenditure'],'fcf':['Free Cash Flow'],'div':['Cash Dividends Paid','Common Stock Dividend Paid']}
def statements(*dfs):
    """yfinance statement DataFrames -> {key: {end: value}} for ROWS (first row name present wins)."""
    import math
    out={}
    for k,names in ROWS.items():
        for df in dfs:
            if df is None or getattr(df,'empty',True): continue
            n=next((x for x in names if x in df.index),None)
            if n:
                s={str(c.date()):float(v) for c,v in df.loc[n].items() if v is not None and not (isinstance(v,float) and math.isnan(v))}
                if s: out[k]=s; break
    return out
def in_measures(st,info,row,financial,pledge=None):
    m={}; notes={}; i=info or {}
    m['promoter_holding']=row['promoter']/100 if row.get('promoter') is not None else None
    if isinstance(pledge,dict):   # NSE filing: promoter holding from the shareholding record (Yahoo insider % only as fallback)
        m['promoter_holding']=pledge.get('promoter',m['promoter_holding']); pledge=pledge.get('pledge')
    m['pledge_pct']=pledge
    if pledge is None: notes['pledge_pct']='no NSE pledge record'
    m['upside']=row['upside']/100 if row.get('upside') is not None else None
    notes['dilution_5y']='Yahoo gives no split- and bonus-adjusted share count'
    R=st.get('revenue') or {}; ends=sorted(R)
    if len(ends)<2: return apply_bounds(m,notes),dict(notes,_='no annual statements from Yahoo yet')
    last=ends[-1]; n=len(ends)-1; S=lambda k,e: (st.get(k) or {}).get(e)
    m['rev_cagr_5y']=_cagr(R[last],R[ends[0]],n) if n>=3 else None
    if n>=3: notes['rev_cagr_5y']=f"{n}y (Yahoo has ~4 years)"
    n1,n0=S('ni',last),S('ni',ends[0]); s1,s0=S('shares',last),S('shares',ends[0])
    if n>=3 and n0 and n0>0 and n1 is not None:
        sr=s1/s0 if s1 and s0 else 1.0
        m['eps_cagr_5y']=-1.0 if n1<=0 else ((n1/n0)/sr)**(1/n)-1
        notes['eps_cagr_5y']=f"{n}y, net income per diluted share" if s1 and s0 else f"{n}y, net income (Yahoo gives no share count)"
    if s1 and s0 and n>=3: m['dilution_5y']=s1/s0-1; notes['dilution_5y']=f"{n}y"
    yoy=[R[b]/R[a]-1 for a,b in zip(ends,ends[1:]) if R[a]]
    if len(yoy)>=3: m['growth_consistency']=sum(x>0 for x in yoy)/len(yoy); m['rev_steadiness']=sum(x<0 for x in yoy)/len(yoy)
    roe=[]; roic=[]
    for a,b in zip(ends,ends[1:]):
        qa,qb,ni=S('equity',a),S('equity',b),S('ni',b)
        roe.append(ni/((qa+qb)/2) if qa and qb and qa>0 and qb>0 and ni is not None else None)
    for e in ends:
        x,q,d,c=S('ebit',e),S('equity',e),S('debt',e) or 0,S('cash',e) or 0
        pt,tx=S('pretax',e),S('tax',e); t=min(0.35,max(0.0,tx/pt)) if pt and pt>0 and tx is not None else 0.25
        if x is not None and q is not None: roic.append(x*(1-t)/(d+q-c) if d+q-c>IC_FLOOR*abs(R.get(e) or 0) and d+q-c>0 else NM)
    if len(roe)>=3 and None not in roe[-3:]: m['roe_3y']=_mean(roe[-3:])
    if not financial:
        roic_measures(m,notes,roic,trend=False)
    x=S('ebit',last); m['op_margin']=_div(x,R[last])
    q=S('equity',last); m['equity_neg']=None if q is None else int(q<0)
    fx=not (i.get('financialCurrency') and i.get('currency') and i['financialCurrency']!=i['currency']); mc=row.get('mcap') if fx else None
    if not financial:
        m['de']=row.get('de') if q is None or q>0 else 99.0
        iv=S('interest',last)
        if x is not None and iv and iv>0: m['interest_coverage']=x/abs(iv)
        elif x is not None and (S('debt',last) or 0)==0: m['interest_coverage']=99.0; notes['interest_coverage']='no debt'
        m['current_ratio']=_div(S('ca',last),S('cl',last))
        gm=[S('gp',e)/R[e] for e in ends if S('gp',e) is not None and R[e]]
        if gm and S('gp',last) is not None: m['gm_level']=gm[-1]
        if len(gm)>=4: m['gm_stability']=statistics.pstdev(gm)
        fcf=[S('fcf',e) if S('fcf',e) is not None else (S('ocf',e)+S('capex',e) if S('ocf',e) is not None and S('capex',e) is not None else None) for e in ends]
        fcf=[v for v in fcf if v is not None]
        if len(fcf)>=3: m['fcf_positive']=sum(v>0 for v in fcf)/len(fcf); m['fcf_yield']=_mean(fcf[-3:])/mc if mc else None
        da_ebitda=None
        d,c=S('debt',last),S('cash',last)
        if x and x>0 and d is not None and c is not None and mc: m['ev_ebitda']=(mc+d-c)/x   # EBIT stands in for EBITDA (not in every Yahoo statement)
    else:
        a=S('assets',last); m['roa']=_div(S('ni',last),a); m['equity_assets']=_div(q,a)
    m['fpe']=row.get('fpe'); m['peg']=row.get('peg') if row.get('peg') and row['peg']>0 else None
    dv=S('div',last); ni=S('ni',last)
    if dv is not None and ni and ni>0: m['payout_ratio']=abs(dv)/ni
    oc=[S('ocf',e) for e in ends]; nn=[S('ni',e) for e in ends]
    if len(ends)>=4 and None not in oc and None not in nn and sum(nn)>0: m['cash_conversion_5y']=sum(oc)/sum(nn); notes['cash_conversion_5y']=f"{len(ends)}y"
    if n>=3 and not financial:
        dc,pc=_cagr(S('debt',last),S('debt',ends[-4]),3),_cagr(S('ni',last),S('ni',ends[-4]),3)
        if dc is not None and pc is not None and S('debt',last)>=0.1*R[last]: m['debt_vs_profit_3y']=dc-pc   # material debt only
        rc,rg=_cagr(S('recv',last),S('recv',ends[-4]),3),_cagr(R[last],R[ends[-4]],3)
        if rc is not None and rg is not None: m['receivables_vs_rev_3y']=rc-rg
    m['fy_end']=last
    return apply_bounds(m,notes),notes
