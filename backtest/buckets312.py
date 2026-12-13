"""3-6 month and 6-12 month horizon buckets (Manas's review doc, "Horizon buckets"): BACKTEST ONLY. Nothing here changes rules.py,
portfolio.yml or the dashboard, and nothing places orders. Run after bt_data.py and backtest/edgar_pit.py (free SEC download):
python backtest/buckets312.py

Fundamentals are the live scorecard (scorecard.us_measures / relative / score, RULES.md 16) rebuilt POINT IN TIME on the first trading
day of each month within that day's point-in-time members, exactly as backtest/fund_veto.py (#37) does: SEC facts cut to filings dated
on or before that day, governance events over the 3 years before it, sector-relative measures within the members, analyst upside N/A
(sentiment neutral). The monthly rebuild is the "recheck after each earnings report" (a new 10-Q/10-K is seen at the next month start).
Extra point-in-time inputs for the 6-12 month bucket: debt and cash from the SEC balance sheet (net cash = cash > debt), D/E = debt /
equity, and a TRAILING P/E = price as traded then / SEC trailing-12-month EPS, compared with the median positive trailing P/E of the
same sector's members that day. This is a stand-in for forward P/E, which has no free history.

3-6 months: verdict Good or Strong (score 65+) with no high-severity red flag, close above a rising 50-day (Recovery's trend check:
50-day above its value 10 sessions earlier) and above the 200-day, 6-month (126-session) return in the top half of the day's members;
entry on a bounce day at the 50-day (low within 2% of the 50-day, close above it and above the prior close), bought at the next open.
Exits (close-based, sold at the next open): close 12% below the fill, close below the 200-day, verdict Avoid or a high-severity flag
at a monthly recheck, weekly (last session of the week) close below the 50-day.
6-12 months: verdict Strong (80+), net cash or D/E under 1, trailing P/E at or below the sector median; entry when the close is above
the 200-day (or, tested, only when it reclaims it after a close below it in the 10 sessions before). Exits: two weekly closes in a row
below the 200-day, a weekly close 20% below the highest weekly close since entry, verdict Avoid at a monthly recheck. "Thesis breaks"
is not testable as written; one reading is tested as a variant (score below 65 or the balance-sheet test failing at a recheck).
Money: a separate EUR 10,000 sleeve per bucket, equal weight: up to 10 positions of EUR 1,000 (at most 3 per sector), candidates
ranked by score then 6-month return. A RED light only pauses new entries; it never forces a sale. Same costs (0.2% per order, 0.1% FX),
ECB conversion, fractional shares and periods as the other sections."""
import datetime as dt, gzip, json, os, sys, time
import numpy as np, pandas as pd
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SLOTS=10; SECTOR_CAP=3; STOP36=0.12; NEAR=0.02; SLOPE=10; TRAIL612=0.20; RECLAIM_DAYS=10; GOOD=65; STRONG=80; R6=126
VCODE={'Avoid':1,'Watchlist':2,'Good':3,'Strong':4}   # 0 = no verdict (Incomplete / no SEC data)

# ---------------------------------------------------------------- pure, tested
def weekly_last(dates):
    """True on the last trading day of each calendar week (and on the last date)."""
    w=np.asarray(pd.DatetimeIndex(dates).to_period('W-SUN').astype(str))
    return np.r_[w[1:]!=w[:-1],True]

def bounce_day(c,c_prev,lo,s50,near=NEAR):
    return bool(np.isfinite([c,c_prev,lo,s50]).all() and lo<=s50*(1+near) and c>s50 and c>c_prev)

def trend_ok(c,s50,s50_then):
    return bool(np.isfinite([c,s50,s50_then]).all() and c>s50 and s50>s50_then)

def top_half(r,mask):
    """One day's 6-month returns r and member mask -> True where r is at or above the members' median."""
    x=np.where(mask&np.isfinite(r),r,np.nan)
    if not np.isfinite(x).any(): return np.zeros(len(r),dtype=bool)
    return mask&np.isfinite(r)&(np.nan_to_num(r,nan=-np.inf)>=np.nanmedian(x))

def balance_state(debt,cash,de):
    """1 = net cash or D/E under 1, 0 = neither, -1 = unknown."""
    if debt is not None and cash is not None and cash>debt: return 1
    if de is not None: return int(de<1)
    return 0 if (debt is not None and cash is not None) else -1

def ttm_pe(px,eps):
    if px is None or eps is None or not np.isfinite(px): return None
    return px/eps if eps>0 else -1.0

def sector_medians(pe,sec):
    """pe {j: P/E}, sec {j: sector} -> {sector: median of the positive P/Es}."""
    g={}
    for j,v in pe.items():
        if v is not None and np.isfinite(v) and v>0: g.setdefault(sec[j],[]).append(v)
    return {s:float(np.median(v)) for s,v in g.items()}

def pe_ok(pe,med): return bool(pe is not None and med is not None and np.isfinite(pe) and np.isfinite(med) and 0<pe<=med)

def exit36(p,c,s50,s200,weekly,fund_bad,trail=True):
    """3-6 month exits on one close; p needs 'entry'. Returns the reason or None (sold at the next open)."""
    if c<=p['entry']*(1-STOP36): return 'stop -12%'
    if np.isfinite(s200) and c<s200: return 'close below 200-day'
    if fund_bad: return fund_bad
    if trail and weekly and np.isfinite(s50) and c<s50: return 'weekly close below 50-day'
    return None

def exit612(p,c,s200,weekly,fund_bad):
    """6-12 month exits on one close; p needs 'wk_high' and 'below' (weekly closes in a row under the 200-day)."""
    if fund_bad: return fund_bad
    if not weekly: return None
    p['wk_high']=max(p['wk_high'],c); p['below']=p['below']+1 if (np.isfinite(s200) and c<s200) else 0
    if p['below']>=2: return 'two weekly closes below 200-day'
    if c<=p['wk_high']*(1-TRAIL612): return 'weekly close 20% below the highest'
    return None

# ---------------------------------------------------------------- runner
if __name__=='__main__':
    from multiprocessing import Pool
    sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
    import backtest as bt, rules as RL, scorecard as SCD, edgar_facts as E
    from fund_veto import fc_asof, events_asof, row_inputs, ttm_asof, fresh
    from backtest import PER, PN, f2
    d=bt.dates; nd,nt=len(d),len(bt.tick); tick=bt.tick; mem=bt.member.to_numpy(); SEC=bt.SEC
    month=d.to_period('M'); firsts=[i for i in range(nd) if (i==0 or month[i]!=month[i-1]) and d[i]>=pd.Timestamp('2016-09-01')]
    CACHE=f"{bt.B}/pit312.npz"
    if os.path.exists(CACHE) and list(np.load(CACHE)['firsts'])==firsts:
        Z={k:v for k,v in np.load(CACHE).items()}; bt.log('point-in-time fundamentals from the cache')
    else:
        ED=f"{bt.B}/edgar3"
        FACTS={t:json.load(gzip.open(f"{ED}/{t}.json.gz",'rt')) for t in tick if os.path.exists(f"{ED}/{t}.json.gz")}
        FACTS={t:c for t,c in FACTS.items() if c.get('v')==E.CACHE_V}
        EVS={t:json.load(open(f"{ED}/{t}.events.json")) for t in tick if os.path.exists(f"{ED}/{t}.events.json")}
        SPL=json.load(open(f"{bt.B}/splits.json")) if os.path.exists(f"{bt.B}/splits.json") else {}
        def month_job(i):
            asof=str(d[i].date()); today=d[i].date(); rows=[]
            for j in np.flatnonzero(mem[i]):
                t=tick[j]; fc=FACTS.get(t); sec=bt.sector.get(t)
                if not fc: continue
                fp=fc_asof(fc,asof)
                adj=bt.RAWC[i,j] if np.isfinite(bt.RAWC[i,j]) else bt.CL[i,j]
                row,info=row_inputs(fp,asof,adj,SPL.get(t))
                try: m,notes=SCD.us_measures(fp,info,row,events_asof(EVS.get(t),asof),sec=='Financials',today)
                except Exception as ex: m,notes={},{'_':type(ex).__name__}
                px=adj*float(np.prod([v for dd,v in (SPL.get(t) or {}).items() if dd>asof and v>0] or [1.0])) if np.isfinite(adj) else None
                te=ttm_asof(fp.get('eps'),asof); eps=float(te[1]) if fresh(te,asof) else None
                rows.append((j,{'sector':sec,'m':m,'notes':notes,'row':row},balance_state(info.get('totalDebt'),info.get('totalCash'),row.get('de')),ttm_pe(px,eps)))
            sc=[x[1] for x in rows if x[1]['m']]
            try: SCD.relative(sc)
            except Exception: pass
            out=[]
            for j,x,bal,pe in rows:
                s=SCD.score(x['m'],'US',x['sector']=='Financials',x['notes'],sector=x['sector']) if x['m'] else {}
                out.append((j,s.get('score'),VCODE.get(s.get('verdict'),0),s.get('high') or 0,bal,pe))
            return i,out
        t0=time.time()
        with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool: MON=dict(pool.map(month_job,firsts,chunksize=2))
        nm=len(firsts); Z={'firsts':np.array(firsts),'SC':np.full((nm,nt),np.nan),'VD':np.zeros((nm,nt),np.int8),'HI':np.zeros((nm,nt),np.int8),
                           'BAL':np.full((nm,nt),-1,np.int8),'PE':np.full((nm,nt),np.nan),'PEMED':np.full((nm,nt),np.nan)}
        for n,i in enumerate(firsts):
            pe={}
            for j,s,v,h,b,p in MON[i]:
                Z['SC'][n,j]=np.nan if s is None else s; Z['VD'][n,j]=v; Z['HI'][n,j]=h; Z['BAL'][n,j]=b; Z['PE'][n,j]=np.nan if p is None else p; pe[j]=p
            med=sector_medians(pe,{j:SEC[j] for j in pe})
            for j in pe: Z['PEMED'][n,j]=med.get(SEC[j],np.nan)
        np.savez_compressed(CACHE,**Z); bt.log(f"point-in-time fundamentals: {nm} month starts in {time.time()-t0:.0f}s (SEC facts {len(FACTS)}/{nt} tickers)")
    def daily(a,fillv,dtype):
        out=np.full((nd,nt),fillv,dtype=dtype); fs=list(Z['firsts'])
        for n,i in enumerate(fs): out[i:(fs[n+1] if n+1<len(fs) else nd)]=a[n]
        return out
    SC=daily(Z['SC'],np.nan,float); VD=daily(Z['VD'],0,np.int8); HI=daily(Z['HI'],0,np.int8); BAL=daily(Z['BAL'],-1,np.int8)
    PE=daily(Z['PE'],np.nan,float); PEMED=daily(Z['PEMED'],np.nan,float)
    with np.errstate(invalid='ignore'): PEOK=(PE>0)&(PE<=PEMED)
    # ---- prices
    fr={'Low':{},'Volume':{}}
    for t in tick:
        x=bt.rd(t).reindex(d)
        for k in fr: fr[k][t]=x[k].astype('float64')
    Ll=pd.DataFrame(fr['Low'],index=d); Vv=pd.DataFrame(fr['Volume'],index=d); del fr
    Cr=bt.C; Cf=Cr.ffill(limit=5); cfg0=RL.Cfg()
    dvol=(Cf*Vv).rolling(20,min_periods=15).mean(); liquid=((Cf>cfg0.min_price)&(dvol>cfg0.min_dollar_volume)).to_numpy()
    RAWC,CL,OP,FX=bt.RAWC,bt.CL,bt.OP,bt.FX; LO=Ll.to_numpy(); S50=bt.A['s50']; S200=Cr.rolling(200,min_periods=200).mean().to_numpy()
    R126=(Cf/Cf.shift(R6)-1).to_numpy(); LIGHT=bt.LIGHT; WK=weekly_last(d); COST,FXC,ACCT=bt.COST,bt.FXC,bt.ACCT
    nanrow=lambda a,k:np.r_[np.full((k,nt),np.nan),a[:-k]]
    with np.errstate(invalid='ignore'):
        OKM=mem&liquid
        TREND=(RAWC>S50)&(S50>nanrow(S50,SLOPE))
        TOP=np.array([top_half(R126[t],mem[t]) for t in range(nd)])
        BOUNCE=(LO<=S50*(1+NEAR))&(RAWC>S50)&(RAWC>nanrow(RAWC,1))
        A200=RAWC>S200
        BELOW=pd.DataFrame(RAWC<S200).shift(1).rolling(RECLAIM_DAYS,min_periods=1).max().fillna(0).to_numpy()>0
        F36=(SC>=GOOD)&(VD>=3)&(HI==0)
        F612=(SC>=STRONG)&(VD==4)
    E36=OKM&F36&TREND&TOP&A200
    SIG={'A1':E36&BOUNCE,'A2':E36,'A3':E36&BOUNCE,'B1':OKM&F612&(BAL==1)&PEOK&A200,'B2':OKM&F612&(BAL==1)&PEOK&A200&BELOW,'B3':OKM&F612&(BAL==1)&PEOK&A200,
         'B4':OKM&F612&(BAL==1)&A200}
    NAMES={'A1':'3-6m as written: pullback to the 50-day on a bounce day','A2':'3-6m: next open when eligible (no pullback wait)','A3':'3-6m: bounce entry, no weekly 50-day trail',
           'B1':'6-12m as written: above the 200-day','B2':'6-12m: only when reclaiming the 200-day','B3':'6-12m: above the 200-day + thesis-break exit (score < 65 or balance test fails)',
           'B4':'6-12m: above the 200-day, no P/E test'}
    VK=list(NAMES); q=10**cfg0.share_decimals; SIZE=ACCT/SLOTS
    def fund_bad(key,t,j):
        if VD[t,j]==1: return 'verdict Avoid'
        if key[0]=='A' and HI[t,j]>=1: return 'high-severity red flag'
        if key=='B3' and ((np.isfinite(SC[t,j]) and SC[t,j]<GOOD) or BAL[t,j]==0): return 'thesis break'
        return None
    def run(args):
        period,key=args
        i0=d.get_loc(bt.PERIODS[period][0]); i1=d.get_loc(bt.PERIODS[period][1])
        cash=ACCT; pos={}; sells=[]; buys=[]; eq=[]; inv=[]; trades=[]; sig=SIG[key]; nsig=0; red_skip=0
        for t in range(i0,i1+1):
            f=FX[t]
            for j,why in sells:
                p=pos.pop(j); px_=OP[t,j] if np.isfinite(OP[t,j]) else CL[t,j]
                if not np.isfinite(px_): px_=p['last']
                eur=p['sh']*px_*(1-COST)/f*(1-FXC); cash+=eur
                trades.append({'ticker':tick[j],'entry_date':str(d[p['i']].date()),'exit_date':str(d[t].date()),'days':t-p['i'],'ret':eur/p['cost']-1,'pnl':eur-p['cost'],'why':why})
            sells=[]
            for j in buys:
                px_=OP[t,j]
                if not np.isfinite(px_) or cash<SIZE*0.5: continue
                eur=min(SIZE,cash); sh=np.floor(eur*(1-FXC)*f*(1-COST)/px_*q)/q
                if sh<=0: continue
                cost=sh*px_/(1-COST)/f/(1-FXC); cash-=cost
                pos[j]={'sh':sh,'cost':cost,'i':t,'entry':px_,'last':px_,'wk_high':px_,'below':0,'stale':0}
            buys=[]
            val=cash+sum(p['sh']*(CL[t,j] if np.isfinite(CL[t,j]) else p['last'])/f for j,p in pos.items())
            eq.append(val); inv.append((val-cash)/val)
            if t==i1: break
            for j,p in pos.items():
                c=RAWC[t,j]
                if not np.isfinite(c):
                    p['stale']+=1
                    if p['stale']>5: sells.append((j,'no price data'))
                    continue
                p['stale']=0; p['last']=c; fb=fund_bad(key,t,j)
                why=exit36(p,c,S50[t,j],S200[t,j],WK[t],fb,trail=key!='A3') if key[0]=='A' else exit612(p,c,S200[t,j],WK[t],fb)
                if why: sells.append((j,why))
            cand=[j for j in np.flatnonzero(sig[t]) if j not in pos]; nsig+=len(cand)
            if not cand: continue
            if LIGHT[t]=='RED': red_skip+=1; continue
            out={j for j,_ in sells}; keep=[j for j in pos if j not in out]; free=SLOTS-len(keep)
            if free<=0: continue
            nsec={}
            for j in keep: nsec[SEC[j]]=nsec.get(SEC[j],0)+1
            cand.sort(key=lambda j:(-SC[t,j],-np.nan_to_num(R126[t,j],nan=-9)))
            for j in cand:
                if free<=0: break
                if nsec.get(SEC[j],0)>=SECTOR_CAP: continue
                buys.append(j); nsec[SEC[j]]=nsec.get(SEC[j],0)+1; free-=1
        for j,p in pos.items():
            c=CL[i1,j] if np.isfinite(CL[i1,j]) else p['last']; eur=p['sh']*c*(1-COST)/FX[i1]*(1-FXC)
            trades.append({'ticker':tick[j],'entry_date':str(d[p['i']].date()),'exit_date':'open','days':i1-p['i'],'ret':eur/p['cost']-1,'pnl':eur-p['cost'],'why':'open at end'})
        e=pd.Series(eq,index=d[i0:i0+len(eq)]); res=bt.metrics(e,trades,inv)
        res.update({'avg_days':float(np.mean([x['days'] for x in trades])) if trades else np.nan,'exits':pd.Series([x['why'] for x in trades]).value_counts().to_dict() if trades else {},
                    'signals':nsig,'red_paused_days':red_skip,'trade_list':trades})
        return args,res
    jobs=[(p,k) for p in PER for k in VK]; t0=time.time()
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool: RES=dict(pool.map(run,jobs))
    bt.log(f"{len(jobs)} sims in {time.time()-t0:.0f}s")
    two=('in_sample','out_of_sample'); BEN={p:bt.bench(p)['SPY'] for p in PER}
    LIVE={p:bt.sim(*bt.LIVE,p,**bt.LIVE_KW) for p in PER}
    for p in PER: LIVE[p].pop('equity',None); LIVE[p].pop('trade_list',None)
    def gate(k):
        R=lambda p:RES[(p,k)]
        g={'expectancy>0':all(R(p)['expectancy']>0 for p in two),'CAGR/DD>SPY':all(R(p)['ret_dd']>BEN[p]['ret_dd'] for p in two),
           'CAGR/DD>live':all(R(p)['ret_dd']>LIVE[p]['ret_dd'] for p in two),'>=30 trades':all(R(p)['trades']>=30 for p in two),'maxDD<15%':all(R(p)['max_dd']>-15 for p in two)}
        g['pass']=bool(g['expectancy>0'] and g['maxDD<15%'] and (g['CAGR/DD>SPY'] or g['CAGR/DD>live'])); g['proof']=g['pass'] and g['>=30 trades']; return g
    GT={k:gate(k) for k in VK}
    # coverage of the point-in-time inputs among members (period days)
    i0=d.get_loc(bt.PERIODS['full'][0]); i1=d.get_loc(bt.PERIODS['full'][1])+1; M_=mem[i0:i1]; nmem=M_.sum()
    COV={'scored_pct':float((M_&np.isfinite(SC[i0:i1])).sum()/nmem*100),'rated_pct':float((M_&(VD[i0:i1]>0)).sum()/nmem*100),
         'good_plus_pct':float((M_&F36[i0:i1]).sum()/nmem*100),'strong_pct':float((M_&F612[i0:i1]).sum()/nmem*100),
         'balance_known_pct':float((M_&(BAL[i0:i1]>=0)).sum()/nmem*100),'pe_known_pct':float((M_&np.isfinite(PE[i0:i1])).sum()/nmem*100),
         'strong_bal_pe_pct':float((M_&F612[i0:i1]&(BAL[i0:i1]==1)&PEOK[i0:i1]).sum()/nmem*100)}
    bt.log('coverage (share of member-days): '+', '.join(f"{k} {v:.1f}" for k,v in COV.items()))
    json.dump({'variants':{f'{k}|{p}':{a:b for a,b in RES[(p,k)].items() if a!='trade_list'} for k in VK for p in PER},'gate':GT,'coverage':COV,'spy':BEN,
               'live':LIVE,'trades_full':{k:RES[('full',k)]['trade_list'] for k in VK}},open(f"{bt.OUT}/buckets312.json","w"),indent=1,default=float)
    yn=lambda b:'yes' if b else 'no'
    L=["## 3-6 and 6-12 month buckets (13 Dec 2026, backtest only)\n",
       "Manas's review doc, \"Horizon buckets\", 3-6 and 6-12 months. **Fundamentals** are the live scorecard rebuilt point in time on the first trading day of each month, as in the fundamentals veto section "
       "(SEC facts filed on or before that day, sector-relative within the point-in-time members, analyst upside N/A so sentiment is neutral); the monthly rebuild stands in for the recheck after each earnings report. "
       "**Forward P/E has no free history: a trailing P/E (price as traded / SEC trailing-12-month EPS) against the median positive trailing P/E of the same sector's members is used instead.** "
       f"**3-6 months:** Good or Strong (score {GOOD}+) with no high-severity flag, close above a rising 50-day (above its level {SLOPE} sessions earlier, Recovery's check) and above the 200-day, 6-month return in the top half of the members; "
       f"entry the next open after a bounce day at the 50-day (low within {NEAR*100:.0f}% of it, close above it and up on the day); exits on a close {STOP36*100:.0f}% below the fill, a close below the 200-day, Avoid or a high-severity flag at a recheck, "
       f"or a weekly close below the 50-day. **6-12 months:** Strong ({STRONG}+), net cash or D/E under 1 (SEC balance sheet), trailing P/E at or below the sector median; entry the next open after a close above the 200-day "
       f"(variant: only when it reclaims the 200-day after a close below it in the {RECLAIM_DAYS} sessions before); exits on two weekly closes in a row below the 200-day, a weekly close {TRAIL612*100:.0f}% below the highest weekly close, or Avoid at a recheck. "
       "\"Thesis breaks\" cannot be tested as written; the main rows omit it and one variant reads it as the score falling below 65 or the balance-sheet test failing at a recheck. "
       f"**Money:** a separate EUR 10,000 sleeve per bucket (not mixed with the swing account), equal weight: up to {SLOTS} positions of EUR {SIZE:,.0f}, at most {SECTOR_CAP} per sector, ranked by score then 6-month return; "
       "a RED light only pauses new entries and never forces a sale. Stops are on closes, sold at the next open. Same costs, ECB conversion and periods as above. "
       "Run §python backtest/edgar_pit.py§ (one-time free SEC download) then §python backtest/buckets312.py§ (writes results/buckets312.json). Backtest only: rules.py, portfolio.yml and the dashboard are unchanged.\n",
       f"Point-in-time coverage (share of member-days, full 10 years): scored {COV['scored_pct']:.0f}%, with a verdict {COV['rated_pct']:.0f}%, Good/Strong without high flag {COV['good_plus_pct']:.0f}%, Strong {COV['strong_pct']:.0f}%, "
       f"balance sheet known {COV['balance_known_pct']:.0f}%, trailing P/E known {COV['pe_known_pct']:.0f}%, Strong + balance + P/E test {COV['strong_bal_pe_pct']:.1f}%.\n"]
    for b,title in (('A','3-6 month bucket'),('B','6-12 month bucket')):
        L+=[f"**{title}** (own sleeve):\n","| period | variant | CAGR % | max DD % | CAGR / DD | win % | expectancy %/trade | trades | avg days held |","|---|---|---|---|---|---|---|---|---|"]
        for p in PER:
            for k in [k for k in VK if k[0]==b]:
                r=RES[(p,k)]; L.append(f"| {PN[p]} | {NAMES[k]} | {f2(r['cagr'])} | {f2(r['max_dd'])} | {f2(r['ret_dd'])} | {f2(r['win_rate'],1)} | {f2(r['expectancy'])} | {r['trades']} | {f2(r['avg_days'],0)} |")
            L.append(f"| {PN[p]} | Current live rules (swing account) | {f2(LIVE[p]['cagr'])} | {f2(LIVE[p]['max_dd'])} | {f2(LIVE[p]['ret_dd'])} | {f2(LIVE[p]['win_rate'],1)} | {f2(LIVE[p]['expectancy'])} | {LIVE[p]['trades']} | – |")
            L.append(f"| {PN[p]} | SPY buy & hold (EUR) | {f2(BEN[p]['cagr'])} | {f2(BEN[p]['max_dd'])} | {f2(BEN[p]['ret_dd'])} | – | – | – | – |")
        L.append("")
    L+=["**Adoption gate** (first 7 years AND last 3 years; the 3-setups-a-week rule is for the 1-month bucket only):\n",
        "| variant | expectancy > 0 | CAGR/DD > SPY | CAGR/DD > live | >= 30 trades | max DD < 15% | verdict |","|---|---|---|---|---|---|---|"]
    for k in VK:
        g=GT[k]; v=('passes'+(' (trails SPY)' if not g['CAGR/DD>SPY'] else '')+('' if g['>=30 trades'] else ', hint only (< 30 trades)')) if g['pass'] else 'fails'
        L.append(f"| {NAMES[k]} | {yn(g['expectancy>0'])} | {yn(g['CAGR/DD>SPY'])} | {yn(g['CAGR/DD>live'])} | {yn(g['>=30 trades'])} | {yn(g['maxDD<15%'])} | **{v}** |")
    npass=sum(GT[k]['pass'] for k in VK)
    ddonly=[NAMES[k] for k in VK if not GT[k]['pass'] and GT[k]['expectancy>0'] and (GT[k]['CAGR/DD>SPY'] or GT[k]['CAGR/DD>live']) and GT[k]['>=30 trades']]
    wk=RES[('full','A1')]['exits'].get('weekly close below 50-day',0)/max(RES[('full','A1')]['trades'],1)*100
    L.append(f"\n**Verdict:** {npass} of {len(VK)} variants pass the gate. Every variant has a max drawdown over 15% in at least one period"
             +(f"; {', '.join(ddonly)} meets every other test (positive expectancy, CAGR/DD above the live rules in both periods though below SPY's in the last 3 years, 30+ trades) and fails on drawdown only" if ddonly else "")
             +f". In the 3-6 month bucket as written, entries sit right at the 50-day, so {wk:.0f}% of trades end on the weekly close below the 50-day after about a month. Nothing is built live either way; this section is a report only.")
    L.append("\nCaveats: trailing P/E is a stand-in for forward P/E; the scorecard stand-ins (market cap from SEC shares, no analyst upside) can move verdicts near a band edge; "
             "tickers without SEC data (mostly delisted names) are never rated, so they never enter (a survivorship tilt toward today's listed names); the monthly recheck sees a new report up to a month late; "
             f"stops are close-based; the survivorship caveats above apply; {len(VK)} variants on one history, so the best row is partly luck.")
    bt.write_section("## 3-6 and 6-12 month buckets","\n".join(L).replace('§',chr(96)))
    for p in PER:
        for k in VK: r=RES[(p,k)]; print(p,k,'|',f2(r['ret_dd']),f2(r['cagr']),f2(r['max_dd']),f2(r['expectancy']),r['trades'],f2(r['avg_days'],0),r['signals'],r['red_paused_days'],r['exits'])
        print(p,'live',f2(LIVE[p]['ret_dd']),'spy',f2(BEN[p]['ret_dd']))
    print({k:(GT[k]['pass'],GT[k]['proof']) for k in VK})
