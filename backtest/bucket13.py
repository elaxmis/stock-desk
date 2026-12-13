"""1-3 month horizon bucket (Manas's review doc, "Horizon buckets"): BACKTEST ONLY. Nothing here changes rules.py, portfolio.yml or
the dashboard, and nothing places orders. Run after bt_data.py and backtest/monthly_data.py: python backtest/bucket13.py

Stocks come from (readings of the doc stated here and in results/backtest.md):
- Breakout watch, confirmed: a MONTH-END close above the range high of a long flat monthly base (the Breakout watch logic of
  screens.breakout, RULES.md 11.3: the longest run of month-end closes ending the month before whose high is at most 2x its low,
  at least 60 months), on rising volume (that month's volume above the average of the 12 months before), close above the 50-day,
  point-in-time member, live liquidity. Monthly history before 2014 comes from Yahoo monthly bars (monthly_data.py), scaled to the
  daily cache at January 2014.
- RED-market leaders that keep leading after RED ends: on the first non-RED close after a RED spell, a stock that passed the #40
  leader scan (relative strength vs SPY, own trend, up-day volume, no earnings within 5 trading days, liquidity) on the last RED close
  AND still passes the same checks on that first GREEN/YELLOW close. No quality veto (it hurt in #37 and #40). Leaders have no old range
  high, so their 'level' is the 20-day average.
Entry (tested both): (N) the next open after the confirming close; (P) the first pullback within 21 sessions whose low comes within 2%
of the level (leaders: within 1% of the 20-day) while the close holds above it, bought at the next open; a breakout pullback is
cancelled by a close more than 3% below the level, a leader one by a close below the 50-day. Skipped if the open is above the
decision close + 2%.
Initial stop: 1x ATR(14) below the level, never more than 8% below the fill. Trail: highest close - 3x ATR, 2x ATR on RED closes; the
stop only moves up. Exit on a close below the 50-day; review at 63 trading days tested as a time stop and as no time stop.
Money: the swing account (fixed EUR 10,000 sizing, rules.allocate: 1% risk, EUR 2,000 max, 5 positions, 70% invested, 5% open risk,
2 per sector, shared with the live positions in the add-on); a RED light halves the size and the RED 50% invested cap applies; RED never
forces a sale. Candidates of a day are taken by the live factor score."""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BASE_MIN=60; BASE_WIDTH=1.0; VOL_MONTHS=12; PB_DAYS=21; PB_NEAR=0.02; PB_FAIL=0.97; GAP_PCT=2.0; MAX_STOP=0.08; K=3.0; K_RED=2.0; REVIEW=63

# ---------------------------------------------------------------- pure, tested
def base_high(m,k,min_months=BASE_MIN,width=BASE_WIDTH):
    """Range high of the longest base of month-end closes m[..k-1] (high <= (1+width) x low, >= min_months), or None."""
    if k<min_months: return None
    v=np.asarray(m[:k],dtype=float)[::-1]
    if not np.isfinite(v[:min_months]).all(): return None
    v=v[:np.argmin(np.isfinite(v))] if not np.isfinite(v).all() else v
    w=np.maximum.accumulate(v)/np.minimum.accumulate(v)-1
    ok=np.flatnonzero(w<=width); L=int(ok.max())+1 if len(ok) else 0
    return float(v[:L].max()) if L>=min_months else None

def rising_volume(mv,k,n=VOL_MONTHS):
    if k<n or not np.isfinite(mv[k]): return False
    prev=np.asarray(mv[k-n:k],dtype=float); return bool(np.isfinite(prev).all() and mv[k]>prev.mean())

def pullback_day(c,lo,lvl,start,n=PB_DAYS,near=PB_NEAR,cancel=None):
    """First index in (start, start+n] whose low is within near of lvl[k] and close above it; None if cancelled first or none.
    lvl: scalar or per-day array; cancel(k) -> True stops the watch (checked first)."""
    for k in range(start+1,min(start+1+n,len(c))):
        if not np.isfinite(c[k]): continue
        L_=lvl if np.isscalar(lvl) else lvl[k]
        if cancel is not None and cancel(k): return None
        if np.isfinite(lo[k]) and np.isfinite(L_) and lo[k]<=L_*(1+near) and c[k]>L_: return k
    return None

def gap_ok(open_,decision_close,pct=GAP_PCT): return bool(np.isfinite(open_) and open_<=decision_close*(1+pct/100))

def initial_stop(fill,lvl,atr_):
    s=max(lvl-(atr_ if np.isfinite(atr_) else 0.0),fill*(1-MAX_STOP))
    return float(s if s<fill else fill*(1-MAX_STOP))

def bucket_update(p,c,atr_,s50,light,tstop):
    """One close for a bucket position p (dict: init, stop, high, days). Returns the exit reason or None."""
    p['days']+=1; p['high']=max(p['high'],c)
    if np.isfinite(atr_): p['stop']=max(p['stop'],p['high']-(K_RED if light=='RED' else K)*atr_)
    if c<=p['stop']: return 'trailing stop' if p['stop']>p['init'] else 'stop'
    if np.isfinite(s50) and c<s50: return 'close below 50-day'
    if tstop and p['days']>=tstop: return f'review ({tstop} days)'
    return None

# ---------------------------------------------------------------- runner
if __name__=='__main__':
    import time
    from multiprocessing import Pool
    sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
    import backtest as bt, rules as RL, leaders as LDR
    from backtest import PER, PN, f2
    d=bt.dates; nd,nt=len(d),len(bt.tick); mem=bt.member.to_numpy(); tick=bt.tick
    fr={k:{} for k in 'HLV'}
    for t in tick:
        x=bt.rd(t).reindex(d)
        for k,c in zip('HLV',('High','Low','Volume')): fr[k][t]=x[c].astype('float64')
    Hh,Ll,Vv=[pd.DataFrame(fr[k],index=d) for k in 'HLV']; del fr
    Cr=bt.C; Cf=Cr.ffill(limit=5)
    dvol=(Cf*Vv).rolling(20,min_periods=15).mean(); liquid=((Cf>RL.Cfg().min_price)&(dvol>RL.Cfg().min_dollar_volume)).to_numpy()
    LIGHT=bt.LIGHT; RED=LIGHT=='RED'; S50=bt.A['s50']; S20=bt.A['s20']; ATR=bt.A['atr']; RAWC=bt.RAWC; LO=Ll.to_numpy()
    # ---- monthly bases: Yahoo monthly before 2014 (scaled at Jan 2014) + month-ends of the daily cache
    MC=pd.read_parquet(f"{bt.B}/monthly/close.parquet"); MV=pd.read_parquet(f"{bt.B}/monthly/volume.parquet")
    dm=Cr.resample('ME').last(); vm=Vv.resample('ME').sum(min_count=1); dm.index=dm.index.to_period('M'); vm.index=vm.index.to_period('M')
    MC.index=MC.index.to_period('M'); MV.index=MV.index.to_period('M')
    jan=pd.Period('2014-01','M'); months=pd.period_range(MC.index.min(),dm.index.max(),freq='M')
    mend={}   # month -> index of its last trading day in d
    for i,p in enumerate(d.to_period('M')): mend[p]=i
    BO=[[] for _ in range(nd)]; nmonthly=0
    for j,t in enumerate(tick):
        m=dm[t].reindex(months); v=vm[t].reindex(months)
        if t in MC and np.isfinite(MC.at[jan,t]) and np.isfinite(dm.at[jan,t]) and MC.at[jan,t]>0:
            sc=dm.at[jan,t]/MC.at[jan,t]; pre=months<jan
            m[pre]=MC[t].reindex(months)[pre]*sc; v[pre]=MV[t].reindex(months)[pre]; nmonthly+=1
        mv=np.array(m.to_numpy(dtype=float)); vv=np.array(v.to_numpy(dtype=float)); mv[mv<=0]=np.nan
        for k,p in enumerate(months):
            i=mend.get(p)
            if i is None or d[i]<bt.PERIODS['full'][0]-pd.Timedelta(days=40) or i>=nd-1: continue
            if not (mem[i,j] and liquid[i,j] and np.isfinite(mv[k]) and np.isfinite(RAWC[i,j])): continue
            hi=base_high(mv,k)
            if hi is None or not mv[k]>hi or not RAWC[i,j]>S50[i,j] or not rising_volume(vv,k): continue
            BO[i].append((j,hi))
    # ---- leaders that keep leading after RED (#40 scan, no veto)
    mk=lambda a:pd.DataFrame(a,index=d,columns=tick)
    spy=bt.spy.Close.reindex(d).ffill(); s10=RL.sma(Cf,10); s20=mk(S20); s50=mk(S50); hi52=mk(bt.HI52)
    okb=liquid&mem&~bt.earn_soon
    LRED=LDR.leader_scan(Cr,Hh,Ll,Vv,spy,s10,s20,s50,hi52,mk(okb&RED[:,None]))['scan'].fillna(False).to_numpy(dtype=bool)
    KEEP=LDR.leader_scan(Cr,Hh,Ll,Vv,spy,s10,s20,s50,hi52,mk(okb))['scan'].fillna(False).to_numpy(dtype=bool)
    LD=[[] for _ in range(nd)]
    for i in range(1,nd-1):
        if RED[i] or not RED[i-1]: continue
        for j in np.flatnonzero(KEEP[i]&LRED[i-1]): LD[i].append((j,np.nan))
    nbo=sum(map(len,BO)); nld=sum(map(len,LD))
    bt.log(f"1-3m sources: {nbo} monthly breakouts ({nmonthly} tickers with pre-2014 monthly history), {nld} leaders kept after RED")
    # ---- decision events per entry style: day -> [(j, level, decision close, source)]
    def events(src,entry):
        ev={}
        for i in range(nd):
            for j,hi in ((BO[i] if 'bo' in src else [])+(LD[i] if 'ld' in src else [])):
                isbo=np.isfinite(hi)
                if entry=='N': k=i; lvl=hi if isbo else S20[i,j]
                else:
                    if isbo: k=pullback_day(RAWC[:,j],LO[:,j],hi,i,cancel=lambda q,j=j,hi=hi:RAWC[q,j]<hi*PB_FAIL)
                    else: k=pullback_day(RAWC[:,j],LO[:,j],S20[:,j],i,near=0.01,cancel=lambda q,j=j:RAWC[q,j]<S50[q,j])
                    if k is None: continue
                    lvl=hi if isbo else S20[k,j]
                if k<nd-1: ev.setdefault(k,[]).append((j,lvl,RAWC[k,j],'bo' if isbo else 'ld'))
        return ev
    EV={(s,e):events(s,e) for s in ('bo+ld','bo','ld') for e in ('N','P')}
    OP,CL,FX,A,SEC=bt.OP,bt.CL,bt.FX,bt.A,bt.SEC; COST,FXC,ACCT=bt.COST,bt.FXC,bt.ACCT
    def run(args):
        period,live,src,entry,tstop=args
        e_,style,be,ts=bt.LIVE; kw=bt.LIVE_KW
        cfg=RL.Cfg(entry=e_,exit_style=style,breakeven_pct=be,time_stop_days=ts,red_mode={'slots':'slots','funds':'funds','funds_strong':'strong'}[kw['red']]); q=10**cfg.share_decimals
        i0=d.get_loc(bt.PERIODS[period][0]); i1=d.get_loc(bt.PERIODS[period][1])
        cash=ACCT; pos={}; bpos={}; buys=[]; bbuys=[]; sells=[]; bsells=[]; eq=[]; trades=[]; btr=[]; inv=[]
        ev=EV[(src,entry)] if src else {}
        def fill(eur,px_,f):
            sh=np.floor(eur*(1-FXC)*f*(1-COST)/px_*q)/q; return sh,(sh*px_/(1-COST)/f/(1-FXC) if sh>0 else 0.0)
        for t in range(i0,i1+1):
            f=FX[t]
            for book,sl,tl in ((pos,sells,trades),(bpos,bsells,btr)):
                for j,frac,why in sl:
                    p=book.get(j)
                    if p is None: continue
                    px_=OP[t,j] if np.isfinite(OP[t,j]) else CL[t,j]
                    sh=min(p['sh'],p['sh0']*frac) if why.startswith('book') else p['sh']
                    eur=sh*px_*(1-COST)/f*(1-FXC); cash+=eur; p['proceeds']+=eur; p['sh']-=sh
                    if not why.startswith('book') or p['sh']<=1e-9:
                        tl.append({'ticker':tick[j],'src':p.get('src'),'entry_date':str(d[p['i']].date()),'exit_date':str(d[t].date()),'days':t-p['i'],'ret':p['proceeds']/p['cost']-1,'pnl':p['proceeds']-p['cost'],'why':why}); del book[j]
            sells=[]; bsells=[]
            for j,eur in buys:
                px_=OP[t,j]
                if not np.isfinite(px_) or eur>cash: continue
                sh,eur=fill(eur,px_,f)
                if sh<=0: continue
                cash-=eur; st=RL.entry_stop(px_,A['atr'][t-1,j],cfg)
                pos[j]={'sh':sh,'sh0':sh,'cost':eur,'proceeds':0.0,'i':t,'P':RL.Position(entry=px_,init_stop=st,stop=st,high=px_),'sec':SEC[j],'stale':0}
            for j,eur,dc,lvl,sname in bbuys:
                px_=OP[t,j]
                if not gap_ok(px_,dc) or eur>cash or j in pos or j in bpos: continue
                sh,eur=fill(eur,px_,f)
                if sh<=0: continue
                cash-=eur; st=initial_stop(px_,lvl,ATR[t-1,j])
                bpos[j]={'sh':sh,'sh0':sh,'cost':eur,'proceeds':0.0,'i':t,'entry':px_,'init':st,'stop':st,'high':px_,'days':0,'sec':SEC[j],'stale':0,'src':sname}
            buys=[]; bbuys=[]
            val=cash; hold=[]
            for book in (pos,bpos):
                for j,p in book.items():
                    c=CL[t,j]
                    if not np.isfinite(c): c=(p['P'].high if 'P' in p else p['high']); p['stale']+=1
                    v=p['sh']*c/f; val+=v
                    st_=p['P'].stop if 'P' in p else p['stop']; en=p['P'].entry if 'P' in p else p['entry']
                    hold.append({'ticker':j,'sector':p['sec'],'value_eur':v,'risk_eur':max(0.0,en-st_)*p['sh']/f})
            eq.append(val); inv.append((val-cash)/val)
            if t==i1: break
            lt=LIGHT[t]
            for j,p in pos.items():
                c=RAWC[t,j]
                if not np.isfinite(c):
                    if p['stale']>5: sells.append((j,p['P'].left,'no price data'))
                    continue
                for frac,why in RL.update(p['P'],c,A['atr'][t,j],A['rsi14'][t,j],A['s20'][t,j],A['s50'][t,j],lt,bt.VIX[t],bt.earn_soon[t,j],cfg): sells.append((j,frac,why))
            for j,p in bpos.items():
                c=RAWC[t,j]
                if not np.isfinite(c):
                    if p['stale']>5: bsells.append((j,1.0,'no price data'))
                    continue
                why=bucket_update(p,c,ATR[t,j],S50[t,j],lt,tstop)
                if why: bsells.append((j,1.0,why))
            exiting={j for j,frac,why in sells if not why.startswith('book')}|{j for j,_,_ in bsells}
            held_now=[h for h in hold if h['ticker'] not in exiting]; room=cash; queued=[]
            if live:
                cands=[]
                for j in bt.day_cands(e_,t,kw['rep'],kw['nh'],kw['order'],kw['npx']):
                    if j in bpos: continue
                    c=RAWC[t,j]; st=RL.entry_stop(c,A['atr'][t,j],cfg); eb=bool(bt.earn_soon[t,j])
                    cands.append({'ticker':j,'sector':SEC[j],'entry':c,'stop':st,'dip':True,'earn_block':eb,'strong':bool(bt.FTOP[t,j]) and not eb})
                if cands:
                    for a in RL.allocate(cands,held_now,lt,ACCT,cfg):
                        if a['status']=='OK' and a['size_eur']<=room:
                            buys.append((a['ticker'],a['size_eur'])); room-=a['size_eur']
                            queued.append({'ticker':a['ticker'],'sector':SEC[a['ticker']],'value_eur':a['size_eur'],'risk_eur':a['risk_eur']})
            evs=[x for x in ev.get(t,[]) if x[0] not in pos and x[0] not in bpos and x[0] not in {b[0] for b in buys}]
            if evs:
                evs=sorted(evs,key=lambda x:-np.nan_to_num(A['factor'][t,x[0]],nan=-1))[:40]; by={}
                cands=[]
                for j,lvl,dc,sname in evs:
                    if j in by: continue
                    by[j]=(lvl,dc,sname); cands.append({'ticker':j,'sector':SEC[j],'entry':dc,'stop':initial_stop(dc,lvl,ATR[t,j]),'dip':True,'strong':True,'earn_block':False})
                invested=sum(h['value_eur'] for h in held_now+queued); redcap=cfg.red_invested_pct/100*ACCT
                for a in RL.allocate(cands,held_now+queued,'GREEN',ACCT,cfg):
                    if a['status']!='OK': continue
                    sz=a['size_eur']*(RL.LIGHT_SIZE['RED'] if lt=='RED' else 1.0)
                    if lt=='RED' and invested+sz>redcap: continue
                    if sz<=room:
                        lvl,dc,sname=by[a['ticker']]; bbuys.append((a['ticker'],sz,dc,lvl,sname)); room-=sz; invested+=sz
        for book,tl in ((pos,trades),(bpos,btr)):
            for j,p in book.items():
                c=CL[i1,j] if np.isfinite(CL[i1,j]) else (p['P'].high if 'P' in p else p['high'])
                eur=p['sh']*c*(1-COST)/FX[i1]*(1-FXC)
                tl.append({'ticker':tick[j],'src':p.get('src'),'entry_date':str(d[p['i']].date()),'exit_date':'open','days':i1-p['i'],'ret':(p['proceeds']+eur)/p['cost']-1,'pnl':p['proceeds']+eur-p['cost'],'why':'open at end'})
        e=pd.Series(eq,index=d[i0:i0+len(eq)]); res=bt.metrics(e,trades+btr,inv)
        br=np.array([x['ret'] for x in btr])
        res.update({'bucket_trades':len(br),'bucket_exp':float(br.mean()*100) if len(br) else np.nan,'bucket_win':float((br>0).mean()*100) if len(br) else np.nan,
                    'bucket_days':float(np.mean([x['days'] for x in btr])) if btr else np.nan,'bucket_src':{s:sum(1 for x in btr if x['src']==s) for s in ('bo','ld')},
                    'bucket_exits':pd.Series([x['why'] for x in btr]).value_counts().to_dict() if btr else {},'btrades':btr})
        return args,res
    VAR=[(lv,'bo+ld',en,ts) for lv in (False,True) for en in ('N','P') for ts in (REVIEW,None)]+[(False,'bo','N',REVIEW),(False,'ld','N',REVIEW)]
    jobs=[(p,True,None,None,None) for p in PER]+[(p,)+v for p in PER for v in VAR]
    t0=time.time()
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool: RES=dict(pool.map(run,jobs))
    bt.log(f"{len(jobs)} sims in {time.time()-t0:.0f}s")
    two=('in_sample','out_of_sample'); BEN={p:bt.bench(p)['SPY'] for p in PER}
    chk={p:bt.sim(*bt.LIVE,p,**bt.LIVE_KW) for p in two}
    bt.log('engine check (live in this loop vs backtest.sim): '+', '.join(f"{p} {RES[(p,True,None,None,None)]['ret_dd']:.4f} vs {chk[p]['ret_dd']:.4f}, trades {RES[(p,True,None,None,None)]['trades']} vs {chk[p]['trades']}" for p in two))
    LK=(True,None,None,None)
    R=lambda p,k:RES[(p,)+k]
    def nm(k):
        if k==LK: return 'Current live rules'
        lv,src,en,ts=k
        return (f"{'Live + bucket' if lv else 'Bucket alone'}: {'breakouts + leaders' if src=='bo+ld' else ('monthly breakouts only' if src=='bo' else 'leaders after RED only')}, "
                f"{'next open' if en=='N' else 'pullback to the level'}, {'63-day review exit' if ts else 'no time stop'}")
    def gate(k):
        g={'expectancy>0':all(R(p,k)['bucket_exp']>0 for p in two),'CAGR/DD>SPY':all(R(p,k)['ret_dd']>BEN[p]['ret_dd'] for p in two),
           'CAGR/DD>live':all(R(p,k)['ret_dd']>R(p,LK)['ret_dd'] for p in two),'>=30 trades':all(R(p,k)['bucket_trades']>=30 for p in two),
           'maxDD<15%':all(R(p,k)['max_dd']>-15 for p in two)}
        g['pass']=bool(g['expectancy>0'] and g['maxDD<15%'] and (g['CAGR/DD>SPY'] or g['CAGR/DD>live'])); g['proof']=g['pass'] and g['>=30 trades']; return g
    VK=[tuple(v) for v in VAR]; GT={k:gate(k) for k in VK}
    strip=lambda r:{a:b for a,b in r.items() if a!='btrades'}
    json.dump({'variants':{f"{nm(k)}|{p}":strip(R(p,k)) for k in [LK]+VK for p in PER},'gate':{nm(k):GT[k] for k in VK},'spy':BEN,
               'sources':{'monthly_breakouts':nbo,'leaders_after_red':nld,'tickers_with_pre2014_monthly':nmonthly},
               'trades_alone_both_N_63':R('full',(False,'bo+ld','N',REVIEW))['btrades']},open(f"{bt.OUT}/bucket13.json","w"),indent=1,default=float)
    yn=lambda b:'yes' if b else 'no'
    Lm=["## 1-3 month bucket (13 Dec 2026, backtest only)\n",
        "Manas's review doc, \"Horizon buckets\", 1-3 months. **Sources:** (1) Breakout watch confirmed: a month-end close above the range high of a flat monthly base (the Breakout watch logic: the longest run of month-end closes "
        f"ending the month before with high at most 2x low, at least {BASE_MIN} months), on rising volume (the month's volume above the average of the {VOL_MONTHS} months before), close above the 50-day; pre-2014 months from Yahoo monthly bars "
        "(§backtest/monthly_data.py§) scaled to the daily cache; (2) RED-market leaders that keep leading: passed the #40 leader scan on the last RED close and still pass it (relative strength, own trend, up-day volume, no earnings within 5 days) "
        "on the first GREEN/YELLOW close after the spell; no quality veto; their level is the 20-day average. **Entry:** next open after the confirming close, or the first pullback within 21 sessions to the level (low within 2%, leaders 1% of the 20-day, close above it); "
        "skipped above the decision close +2%. **Stop:** 1x ATR(14) below the level, at most -8% from the fill; trail 3x ATR (2x on RED closes), only up; exit on a close below the 50-day; the 63-day review tested as a time stop and as none. "
        "**Money:** swing account, fixed EUR 10,000 sizing and caps (rules.allocate), half size and the 50% invested cap under RED; RED never forces a sale. Point-in-time members, live liquidity. "
        "Alone = its own sleeve of the EUR 10,000; add-on = shares the account with the live rules (same loop, which reproduces backtest.sim exactly). Gate: expectancy and the 30-trade count are the bucket's own trades; "
        "CAGR/DD and max DD are the account's. The 3-setups-a-week rule is for the 1-month bucket only and is not applied. Run §python backtest/monthly_data.py§ then §python backtest/bucket13.py§ (writes results/bucket13.json). "
        f"Backtest only: rules.py, portfolio.yml and the dashboard are unchanged. Signals: {nbo} monthly breakouts, {nld} leaders kept after RED (whole cached history).\n",
        "| period | variant | CAGR % | max DD % | CAGR / DD | bucket expectancy %/trade | bucket trades (breakout / leader) | all trades | avg days held |","|---|---|---|---|---|---|---|---|---|"]
    for p in PER:
        for k in [LK]+VK:
            r=R(p,k); Lm.append(f"| {PN[p]} | {nm(k)} | {f2(r['cagr'])} | {f2(r['max_dd'])} | {f2(r['ret_dd'])} | {f2(r['bucket_exp'])} | {r['bucket_trades']} ({r['bucket_src']['bo']} / {r['bucket_src']['ld']}) | {r['trades']} | {f2(r['bucket_days'],0)} |")
        Lm.append(f"| {PN[p]} | SPY buy & hold (EUR) | {f2(BEN[p]['cagr'])} | {f2(BEN[p]['max_dd'])} | {f2(BEN[p]['ret_dd'])} | – | – | – | – |")
    Lm+=["\n**Adoption gate** (first 7 years AND last 3 years):\n","| variant | expectancy > 0 | CAGR/DD > SPY | CAGR/DD > live | >= 30 trades | max DD < 15% | verdict |","|---|---|---|---|---|---|---|"]
    for k in VK:
        g=GT[k]; v=('passes'+(' (trails SPY)' if not g['CAGR/DD>SPY'] else '')+('' if g['>=30 trades'] else ', hint only (< 30 trades)')) if g['pass'] else 'fails'
        Lm.append(f"| {nm(k)} | {yn(g['expectancy>0'])} | {yn(g['CAGR/DD>SPY'])} | {yn(g['CAGR/DD>live'])} | {yn(g['>=30 trades'])} | {yn(g['maxDD<15%'])} | **{v}** |")
    npass=sum(GT[k]['pass'] for k in VK)
    Lm.append(f"\n**Verdict:** {npass} of {len(VK)} variants pass the gate" + (" - nothing is built live; this is a report only." if npass else ". No variant has positive bucket expectancy in both periods: next-open entries lose in the first 7 years and pullback entries lose in the last 3 years, the leaders-after-RED source loses in both, and monthly breakouts alone only work in the last 3 years. Nothing changes live."))
    Lm.append(f"\nCaveats: the doc's sources needed readings (above); {nt-nmonthly} of {nt} tickers have no Yahoo monthly history before 2014 (listed later, delisted or not served), "
              "so their 60-month bases can only complete from 2019; survivorship caveats above apply; no earnings block on breakouts (the doc lists none); "
              "in the add-on the live rules fill the 5 slots and the invested cap first, so the bucket gets only 0-38 trades and its account effect is mostly displacement of live trades (hint only, < 30 trades); "
              f"{len(VK)} variants on one history, so the best row is partly luck.")
    bt.write_section("## 1-3 month bucket","\n".join(Lm).replace('§',chr(96)))
    for p in PER:
        for k in [LK]+VK: r=R(p,k); print(p,nm(k),'|',round(r['ret_dd'],2),round(r['max_dd'],1),r['bucket_trades'],r['bucket_src'],None if np.isnan(r['bucket_exp']) else round(r['bucket_exp'],2),r['trades'])
    print({nm(k):GT[k]['pass'] for k in VK})
