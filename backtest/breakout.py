"""Daily breakout rule: 10-year backtest (13 Dec 2026). Backtest only: nothing here feeds the dashboard, alerts,
the rules engine (rules.py) or portfolio.yml, and nothing places orders. Run after bt_data.py: python backtest/breakout.py

The rule is Manas's 'Breakout scanner prompt: final version' (13 Dec 2026):
- level = highest CLOSE of the 60 sessions before the breakout day, set at least 5 sessions earlier
- base depth (level - lowest close of those 60) / level <= 30%
- breakout day = first close above the level; volume >= 1.5x the 50-day average volume excluding that day (A-grade >= 2x);
  close > 50-day SMA > 200-day SMA; close no more than 5% above the level; close > $10, 50-day average volume > 1M;
  one signal per base (repeats within 10 sessions ignored)
- confirmation: the next 2 closes stay above level x 0.97 (and not 2 in a row below the level); the entry is decided on
  the 2nd close and filled at the next open (repo convention; Manas filled at that close)
- GAP / big candle (day move > 4x the average absolute daily move of the prior 20 sessions, or open > 5% above the prior
  close): not entered straight away; the 'GAP retest' variant enters after the first pullback within 10 sessions whose low
  comes within 2% of the level while the close holds above it
- failure = a close more than 3% below the level, or 2 closes in a row below it
Simulator: same data (bt_cache), periods, ECB EUR conversion, costs (0.2% per order + 0.1% FX), next-open fills and fixed
EUR 10,000 sizing as backtest.py, with rules.allocate for the caps (1% risk, EUR 2,000 max position, 5 positions, 70%
invested, 5% open risk, 2 per sector). Candidates on a day are taken by breakout volume multiple, highest first."""
import json, os, sys
from dataclasses import dataclass
import numpy as np, pandas as pd

@dataclass
class P:
    look: int=60; min_age: int=5; max_depth: float=0.30; vol_avg: int=50; vol_min: float=1.5; vol_a: float=2.0
    max_ext: float=0.05; min_price: float=10.0; min_avg_vol: float=1e6; dedupe: int=10; tol: float=0.97
    confirm_days: int=2; norm_n: int=20; big_mult: float=4.0; gap_pct: float=0.05; retest_days: int=10; retest_near: float=0.02

# ---------------------------------------------------------------- signals (DataFrames: dates x tickers; pure, tested)
def levels(C,p=P()):
    """level (max of the prior 60 closes), lowest prior close, and whether the level was set >= min_age sessions earlier."""
    prior=C.shift(1); n=p.look-p.min_age+1
    lvl=prior.rolling(p.look,min_periods=p.look).max(); lo=prior.rolling(p.look,min_periods=p.look).min()
    old=C.shift(p.min_age).rolling(n,min_periods=n).max()   # closes t-60 .. t-5
    return lvl,lo,old>=lvl

def dedupe(raw,n):
    """Keep a signal only if no kept signal of the same ticker fired in the previous n sessions."""
    a=raw.to_numpy(dtype=bool).copy()
    for j in range(a.shape[1]):
        last=-10**9
        for t in np.flatnonzero(a[:,j]):
            if t-last<=n: a[t,j]=False
            else: last=t
    return pd.DataFrame(a,index=raw.index,columns=raw.columns)

def signals(O,C,V,p=P()):
    """Breakout days (bool), level, volume multiple, GAP/big-candle flag (on breakout days), 50-day SMA."""
    lvl,lo,aged=levels(C,p)
    avgv=V.shift(1).rolling(p.vol_avg,min_periods=p.vol_avg).mean(); vr=V/avgv
    s50=C.rolling(50,min_periods=50).mean(); s200=C.rolling(200,min_periods=200).mean()
    ret=C/C.shift(1)-1; normal=ret.abs().shift(1).rolling(p.norm_n,min_periods=p.norm_n).mean()
    raw=((C>lvl)&aged&((lvl-lo)/lvl<=p.max_depth)&(vr>=p.vol_min)&(C>s50)&(s50>s200)&(C<=lvl*(1+p.max_ext))
         &(C>p.min_price)&(avgv>p.min_avg_vol)).fillna(False)
    brk=dedupe(raw,p.dedupe)
    gap=((ret.abs()>p.big_mult*normal)|(O/C.shift(1)-1>p.gap_pct)).fillna(False)&brk
    return {'brk':brk,'lvl':lvl,'vr':vr,'gap':gap,'s50':s50}

def fail_step(c,lvl,below,p=P()):
    """One close against the failure rule: (failed, new run of closes below the level)."""
    if c<lvl*p.tol: return True,below
    below=below+1 if c<lvl else 0
    return below>=2,below

def confirm(c,b,lvl,p=P()):
    """Confirmation after breakout day b: ('ok', decision index, run below level) / ('fail', index, run) / (None, ...) if data ends."""
    below=0
    for k in range(b+1,b+1+p.confirm_days):
        if k>=len(c) or not np.isfinite(c[k]): return None,k,below
        f,below=fail_step(c[k],lvl,below,p)
        if f: return 'fail',k,below
    return 'ok',b+p.confirm_days,below

def retest(c,l,b,lvl,p=P()):
    """GAP breakouts: index of the first pullback within retest_days whose low is within retest_near of the level and whose close
    holds above it (None if the breakout fails first or no pullback comes). Returns (index, run below level)."""
    below=0
    for k in range(b+1,min(b+1+p.retest_days,len(c))):
        if not np.isfinite(c[k]): continue
        f,below=fail_step(c[k],lvl,below,p)
        if f: return None,below
        if np.isfinite(l[k]) and l[k]<=lvl*(1+p.retest_near) and c[k]>lvl: return k,below
    return None,below

# ---------------------------------------------------------------- exits (one position, one close at a time; pure, tested)
class TargetExit:
    """Manas's exits: +10% close target, the failure rule, time exit after n trading days."""
    def __init__(s,entry,lvl,below=0,target=0.10,days=30,p=P()):
        s.entry,s.lvl,s.below,s.target,s.ndays,s.p,s.days=entry,lvl,below,target,days,p,0
    def stop(s): return s.lvl*s.p.tol
    def update(s,c,atr_=None,s50=None,light='GREEN'):
        s.days+=1
        if c<s.lvl*s.p.tol: return 'fail: close >3% below level'
        f,s.below=fail_step(c,s.lvl,s.below,s.p)
        if f: return 'fail: 2 closes below level'
        if c>=s.entry*(1+s.target): return 'target +10%'
        if s.days>=s.ndays: return f'time ({s.ndays} days)'
        return None

class AtrExit:
    """1-3 month bucket exits (review doc): stop 1x ATR below the level (never more than 8% below entry), trail = highest close
    - 3x ATR (2x under a RED light), exit on a close below the 50-day, review (exit) after 63 trading days."""
    def __init__(s,entry,lvl,atr_,k=3.0,k_red=2.0,max_stop=0.08,days=63):
        a=atr_ if atr_ is not None and np.isfinite(atr_) else 0.0
        s.entry,s.k,s.k_red,s.ndays,s.days,s.high=entry,k,k_red,days,0,entry
        s.init=s.st=max(lvl-a,entry*(1-max_stop))
    def stop(s): return s.st
    def update(s,c,atr_,s50,light='GREEN'):
        s.days+=1; s.high=max(s.high,c)
        if atr_ is not None and np.isfinite(atr_): s.st=max(s.st,s.high-(s.k_red if light=='RED' else s.k)*atr_)
        if c<=s.st: return 'trailing stop' if s.st>s.init else 'stop'
        if s50 is not None and np.isfinite(s50) and c<s50: return 'close below 50-day'
        if s.days>=s.ndays: return f'review ({s.ndays} days)'
        return None

def sizing_stop(kind,close,lvl,atr_):
    return lvl*P().tol if kind=='target' else max(lvl-(atr_ if np.isfinite(atr_) else 0.0),close*0.92)

# ---------------------------------------------------------------- runner
if __name__=='__main__':
    from multiprocessing import Pool
    sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
    import backtest as bt, rules as RL
    from backtest import PER, PN, f2
    dates=bt.dates; nd=len(dates); tick=bt.tick
    V=pd.DataFrame({t:bt.rd(t).Volume.reindex(dates).astype('float64') for t in tick},index=dates)
    Odf=pd.DataFrame(bt.OP,index=dates,columns=tick); Cdf=pd.DataFrame(bt.RAWC,index=dates,columns=tick)
    G=signals(Odf,Cdf,V); BRK=G['brk'].to_numpy(); LVL=G['lvl'].to_numpy(); VR=G['vr'].to_numpy(); GAP=G['gap'].to_numpy()
    S50=bt.A['s50']; ATR=bt.A['atr']; RAWC=bt.RAWC; LO=bt.LA; OP=bt.OP; CL=bt.CL; FX=bt.FX; LIGHT=bt.LIGHT; SEC=bt.SEC
    def mask(indices,current=False):
        m=np.zeros((nd,len(tick)),dtype=bool)
        for j,t in enumerate(tick):
            for idx,st,en in bt.iv[t]:
                if idx not in indices or (current and en is not None): continue
                m[:,j]|=((dates>=('1900-01-01' if current else st))&((dates<en) if en else True))
        return m
    UNI={'main':mask({'SP500','NDX'}),'swing':mask({'SP500','SP400','NDX'}),'now':mask({'SP500','NDX'},current=True)}
    def events(u,group):
        """day -> candidates decided on that day's close. group: 'normal' (confirmed, non-GAP) or 'gap' (GAP retest entries)."""
        ev={}; bs,js=np.nonzero(BRK&UNI[u])
        for b,j in zip(bs,js):
            lv=LVL[b,j]; g=bool(GAP[b,j])
            if group=='normal' and not g: st,k,below=confirm(RAWC[:,j],b,lv)
            elif group=='gap' and g: k,below=retest(RAWC[:,j],LO[:,j],b,lv); st='ok' if k is not None else None
            else: continue
            if st=='ok': ev.setdefault(k,[]).append({'j':j,'b':b,'lvl':lv,'vr':VR[b,j],'below':below})
        return ev
    EV={(u,g):events(u,g) for u in UNI for g in ('normal','gap')}
    def sim(u,kind,period,gap=False,agrade=False,light=False,keep=False):
        cfg=RL.Cfg(red_mode='funds'); i0=dates.get_loc(bt.PERIODS[period][0]); i1=dates.get_loc(bt.PERIODS[period][1])
        cash=bt.ACCT; pos={}; buys=[]; sells=[]; eq=[]; inv=[]; trades=[]
        for t in range(i0,i1+1):
            f=FX[t]
            for j,why in sells:
                p=pos.pop(j); px=OP[t,j] if np.isfinite(OP[t,j]) else CL[t,j]; eur=p['sh']*px*(1-bt.COST)/f*(1-bt.FXC); cash+=eur
                trades.append({'ticker':tick[j],'entry_date':str(dates[p['i']].date()),'exit_date':str(dates[t].date()),'days':t-p['i'],'ret':eur/p['cost']-1,'pnl':eur-p['cost'],'why':why,'hit':p['hit']})
            sells=[]
            for j,eur,s in buys:
                px=OP[t,j]
                if not np.isfinite(px) or eur>cash or j in pos: continue
                sh=np.floor(eur*(1-bt.FXC)*f*(1-bt.COST)/px*1000)/1000
                if sh<=0: continue
                eur=sh*px/(1-bt.COST)/f/(1-bt.FXC); cash-=eur
                ex=TargetExit(px,s['lvl'],s['below']) if kind=='target' else AtrExit(px,s['lvl'],ATR[t-1,j])
                pos[j]={'sh':sh,'cost':eur,'i':t,'ex':ex,'stale':0,'hit':False,'last':px}
            buys=[]
            val=cash; hold=[]
            for j,p in pos.items():
                c=CL[t,j]
                if np.isfinite(c): p['last']=c
                v=p['sh']*p['last']/f; val+=v
                hold.append({'ticker':j,'sector':SEC[j],'value_eur':v,'risk_eur':max(0.0,p['ex'].entry-p['ex'].stop())*p['sh']/f})
            eq.append(val); inv.append((val-cash)/val)
            if t==i1: break
            for j,p in pos.items():
                c=RAWC[t,j]
                if not np.isfinite(c):
                    p['stale']+=1
                    if p['stale']>5: sells.append((j,'no price data'))
                    continue
                if c>=p['ex'].entry*1.10: p['hit']=True
                why=p['ex'].update(c,ATR[t,j],S50[t,j],LIGHT[t])
                if why: sells.append((j,why))
            cs=list(EV[(u,'normal')].get(t,[]))+(list(EV[(u,'gap')].get(t,[])) if gap else [])
            if agrade: cs=[s for s in cs if s['vr']>=P().vol_a]
            if not cs: continue
            cs.sort(key=lambda s:-s['vr'])
            cands=[{'ticker':s['j'],'sector':SEC[s['j']],'entry':RAWC[t,s['j']],'stop':sizing_stop(kind,RAWC[t,s['j']],s['lvl'],ATR[t,s['j']]),'dip':True,'strong':True,'earn_block':False} for s in cs]
            by={s['j']:s for s in cs}; exiting={j for j,_ in sells}
            alloc=RL.allocate(cands,[h for h in hold if h['ticker'] not in exiting],LIGHT[t] if light else 'GREEN',bt.ACCT,cfg)
            room=cash
            for a in alloc:
                if a['status']=='OK' and a['size_eur']<=room: buys.append((a['ticker'],a['size_eur'],by[a['ticker']])); room-=a['size_eur']
        for j,p in pos.items():
            eur=p['sh']*p['last']*(1-bt.COST)/FX[i1]*(1-bt.FXC)
            trades.append({'ticker':tick[j],'entry_date':str(dates[p['i']].date()),'exit_date':'open','days':i1-p['i'],'ret':eur/p['cost']-1,'pnl':eur-p['cost'],'why':'open at end','hit':p['hit']})
        e=pd.Series(eq,index=dates[i0:i0+len(eq)]); r=bt.metrics(e,trades,inv)
        r['hit_pct']=float(np.mean([x['hit'] for x in trades])*100) if trades else float('nan')
        why=pd.Series([x['why'].split(':')[0] if x['why'].startswith('fail') else x['why'] for x in trades]).value_counts()
        r['exits']={k:int(v) for k,v in why.items()}
        if keep: r['trade_list']=trades
        return r
    K2=((1-bt.COST)*(1-bt.FXC))**2
    def standalone(u,period,group='normal',agrade=False,fill='open',a=None,b_=None):
        """Every confirmed signal traded alone with Manas's exits (USD return, costs included). fill='close': Manas's entry at the confirmation close."""
        i0=dates.get_loc(a or bt.PERIODS[period][0]) if not a else int(np.searchsorted(dates,pd.Timestamp(a)))
        i1=dates.get_loc(b_ or bt.PERIODS[period][1]); out=[]
        for k,lst in EV[(u,group)].items():
            if not i0<=k<i1: continue
            for s in lst:
                if agrade and s['vr']<P().vol_a: continue
                j=s['j']; e=RAWC[k,j] if fill=='close' else OP[k+1,j]
                if not np.isfinite(e): continue
                ex=TargetExit(e,s['lvl'],s['below']); why=None; c=e
                for t in range(k+1,i1+1):
                    c=RAWC[t,j]
                    if not np.isfinite(c): continue
                    why=ex.update(c)
                    if why: break
                if why is None: px=CL[i1,j]; why='open'
                else: px=c if fill=='close' else (OP[t+1,j] if t+1<nd and np.isfinite(OP[t+1,j]) else c)
                out.append((why,px/e*K2-1))
        if not out: return {'n':0}
        r=np.array([x[1] for x in out]); return {'n':len(out),'hit_pct':float(np.mean([w=='target +10%' for w,_ in out])*100),'avg_pct':float(r.mean()*100)}
    VAR=[('V1','Manas exits: +10% target / failure / 30 days','main','target',{}),
         ('V1g','V1 + GAP breakouts entered on a retest','main','target',{'gap':True}),
         ('V2','V1, A-grade only (volume >= 2x)','main','target',{'agrade':True}),
         ('V3','1-3 month exits: 1x ATR below level (max -8%), trail 3x ATR (2x RED), 50-day exit, 63 days','main','atr',{}),
         ('V1s','V1 on the swing universe (+ S&P 400)','swing','target',{}),
         ('V3s','V3 on the swing universe (+ S&P 400)','swing','atr',{})]
    def job(a): k,u,kind,kw,per=a; return (k,per),sim(u,kind,per,**kw)
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool:
        R=dict(pool.map(job,[(k,u,kind,kw,p) for k,_,u,kind,kw in VAR for p in PER]))
        best=max(('V1','V2','V3'),key=lambda k:min(R[(k,'in_sample')]['ret_dd'],R[(k,'out_of_sample')]['ret_dd']))
        bk=[v for v in VAR if v[0]==best][0]; v4=('V4',f'{best} with market-light sizing (YELLOW/RED half size, RED cap 50%)',bk[2],bk[3],{**bk[4],'light':True})
        R.update(dict(pool.map(job,[(v4[0],v4[2],v4[3],v4[4],p) for p in PER]))); VAR.append(v4)
    BEN={p:bt.bench(p)['SPY'] for p in PER}; LIVE_RD={'in_sample':0.41,'out_of_sample':0.35,'full':0.25}   # results/backtest.md, 'Result'
    ST={p:{'open':standalone('main',p),'close':standalone('main',p,fill='close'),'A':standalone('main',p,agrade=True),'gap':standalone('main',p,group='gap')} for p in PER}
    MAN={'normal':standalone('now','full',a='2026-06-12',fill='close'),'A':standalone('now','full',a='2026-06-12',fill='close',agrade=True),
         'gap':standalone('now','full',a='2026-06-12',fill='close',group='gap')}
    def gate(k):
        two=('in_sample','out_of_sample'); g={}
        g['expectancy>0']=all(R[(k,p)]['expectancy']>0 for p in two)
        g['CAGR/DD>SPY']=all(R[(k,p)]['ret_dd']>BEN[p]['ret_dd'] for p in two)
        g['CAGR/DD>live']=all(R[(k,p)]['ret_dd']>LIVE_RD[p] for p in two)
        g['>=30 trades']=all(R[(k,p)]['trades']>=30 for p in two)
        g['maxDD<15%']=all(R[(k,p)]['max_dd']>-15 for p in two)
        g['pass']=bool(g['expectancy>0'] and g['maxDD<15%'] and (g['CAGR/DD>SPY'] or g['CAGR/DD>live']))
        return g
    GT={k:gate(k) for k,*_ in VAR}
    json.dump({'variants':{f'{k}|{p}':R[(k,p)] for k,*_ in VAR for p in PER},'gate':GT,'standalone':ST,'manas_window':MAN,'best':best,
               'signals':{u:int((BRK&UNI[u]).sum()) for u in UNI}},open(f"{bt.OUT}/breakout.json","w"),indent=1,default=float)
    ex=lambda d:', '.join(f"{k} {v}" for k,v in sorted(d.items(),key=lambda x:-x[1]))
    L=["## Daily breakout rule (13 Dec 2026)\n",
       "Manas's 'Breakout scanner prompt: final version' (60-session closing-high level set >= 5 sessions earlier, base <= 30% deep, volume >= 1.5x the 50-day average, "
       "close > 50-day > 200-day, close <= 5% above the level, 2 closes holding above level x 0.97, failure = a close > 3% below the level or 2 closes below it; GAP/big-candle breakouts "
       "not entered unless the GAP-retest variant). Entry at the next open after the 2nd confirming close. Same data, ECB conversion, costs, periods and fixed EUR 10,000 sizing "
       "as above (1% risk to the sizing stop, EUR 2,000 max, 5 positions, 70% invested, 5% open risk, 2 per sector); V1-V3 ignore the market light (it only tightens the V3 trail), V4 applies it. "
       "Candidates are taken by breakout volume multiple. Universe 'main' = point-in-time S&P 500 + today's Nasdaq-100; 'swing' adds the point-in-time S&P 400. No earnings block (not part of the rule). "
       "Backtest only: not in the dashboard, alerts, rules engine or portfolio.yml. Run with `python backtest/breakout.py` (writes results/breakout.json). "
       "Hit = a close >= +10% above entry while held.\n",
       "| period | variant | trades | hit +10% % | avg %/trade | CAGR % | max DD % | CAGR / DD | exits |","|---|---|---|---|---|---|---|---|---|"]
    for p in PER:
        for k,nm,*_ in VAR:
            r=R[(k,p)]; L.append(f"| {PN[p]} | {k}: {nm} | {r['trades']} | {f2(r['hit_pct'],1)} | {f2(r['expectancy'])} | {f2(r['cagr'])} | {f2(r['max_dd'])} | {f2(r['ret_dd'])} | {ex(r['exits'])} |")
        L.append(f"| {PN[p]} | SPY buy & hold (EUR) | – | – | – | {f2(BEN[p]['cagr'])} | {f2(BEN[p]['max_dd'])} | {f2(BEN[p]['ret_dd'])} | – |")
        L.append(f"| {PN[p]} | current live rules | – | – | – | – | – | {f2(LIVE_RD[p])} | – |")
    L+=["\n**Adoption gate** (first 7 years AND last 3 years): expectancy > 0 after costs; CAGR/DD above SPY's, or failing that above the live rules' (0.41 / 0.35); max DD under 15%; "
        "fewer than 30 trades in a period is only a hint.\n","| variant | expectancy > 0 | CAGR/DD > SPY | CAGR/DD > live | >= 30 trades | max DD < 15% | verdict |","|---|---|---|---|---|---|---|"]
    yn=lambda b:'yes' if b else 'no'
    for k,*_ in VAR:
        g=GT[k]; L.append(f"| {k} | {yn(g['expectancy>0'])} | {yn(g['CAGR/DD>SPY'])} | {yn(g['CAGR/DD>live'])} | {yn(g['>=30 trades'])}{'' if g['>=30 trades'] else ' (hint only)'} | {yn(g['maxDD<15%'])} | **{'passes' if g['pass'] else 'fails'}** |")
    L+=["\nEvery confirmed signal (main universe) traded alone with Manas's exits, no position limits (USD return after costs; n, hit +10% %, avg % per trade):\n",
        "| period | entry next open | entry at confirmation close (Manas) | A-grade only, next open | GAP retest, next open |","|---|---|---|---|---|"]
    fm=lambda d:'–' if not d.get('n') else f"{d['n']}, {d['hit_pct']:.1f}%, {d['avg_pct']:+.2f}%"
    for p in PER: L.append(f"| {PN[p]} | {fm(ST[p]['open'])} | {fm(ST[p]['close'])} | {fm(ST[p]['A'])} | {fm(ST[p]['gap'])} |")
    L.append(f"\nManas's window (12 Jun - {dates[-1].date()}, today's S&P 500 + Nasdaq-100, entry at the confirmation close, costs included): confirmed non-GAP {fm(MAN['normal'])}; A-grade {fm(MAN['A'])}; GAP retest {fm(MAN['gap'])} "
             "(his result, no costs, GAP breakouts included: 70 trades, 20.0% hit, +0.3% per trade; A-grade 24, 29.2%, +1.2%).")
    L+=["\n**Cross-check (13 Dec 2026):** Manas's examples are detected on the same breakout days: HAS 15 Oct 2026 (level 96.17 on dividend-adjusted closes vs his 97.04, "
        "1.52x volume), TRV 22 Jun 2026 (307.68 vs 310.02, 2.21x), ABNB 28 Jul 2026 (148.93, exact; no dividend), MPC 10 Aug 2026 (318.00; flagged GAP/big candle here). "
        "Hand checks against raw cached prices (plain loops, not this module) agree on level, level age, depth, volume multiple, 50/200-day, extension and confirmation: "
        "AAPL 1 May 2017 (level 33.40, 1.51x, big candle so GAP), JPM 15 Oct 2019 (99.17, 2.06x, entry 18 Oct open 99.78), COST 31 May 2023 (475.46, 1.85x, entry 5 Jun open 477.54).",
        "\n**Caveats:** survivorship: 308 past S&P 500/400 members have no free Yahoo history and the Nasdaq-100 part is today's members, which flatters every row; "
        "Yahoo closes are dividend-adjusted, so levels sit slightly below unadjusted ones (signals and returns are unaffected in practice); Yahoo volume is consolidated "
        "(Manas: about 2.4x IBKR's figure), so the 1M-share floor is looser than it looks; no earnings block; 7 variants on the same history, so the best row is partly luck."]
    bt.write_section("## Daily breakout rule","\n".join(L)); print("best",best,{k:GT[k]['pass'] for k in GT})
    for p in PER: print(p,{k:(R[(k,p)]['trades'],round(R[(k,p)]['ret_dd'],2),round(R[(k,p)]['expectancy'],2)) for k,*_ in VAR})
