"""10-year walk-forward backtest of the swing rules (run locally, not in CI). Reads bt_cache/ (see bt_data.py).
Writes results/backtest.md, results/backtest.json and results/equity.png. Nothing here places orders.

Mechanics: signals and exits are decided on the daily close and executed at the next day's open.
Account EUR 10,000; USD trades converted at the ECB reference rate; costs 0.2% per order (each side) + 0.1% FX per conversion."""
import json, os, sys, time, itertools
from multiprocessing import Pool
import numpy as np, pandas as pd
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,ROOT)
import rules as RL
B=f"{ROOT}/bt_cache"; PX=f"{B}/prices"; OUT=f"{ROOT}/results"; os.makedirs(OUT,exist_ok=True)
COST=0.002; FXC=0.001; ACCT=10000.0
def log(m): print(time.strftime('%H:%M:%S'),m,flush=True)
# ------------------------------------------------------------ load
M=json.load(open(f"{B}/members.json")); EARN=json.load(open(f"{B}/earnings.json")) if os.path.exists(f"{B}/earnings.json") else {}; EARN_SRC=EARN.pop('_source',{})
def rd(s):
    f=f"{PX}/{s.replace('^','_')}.parquet"
    return pd.read_parquet(f) if os.path.exists(f) else None
spy=rd('SPY'); dates=spy.index[spy.index>='2014-01-01']
UNIV=os.environ.get('BT_UNIVERSE','pit')   # pit: point-in-time S&P 500 + S&P 400 (+ current NDX); sp500: point-in-time S&P 500 only; current: today's members only
iv={}
for idx,lst in M['intervals'].items():
    if UNIV=='sp500' and idx!='SP500': continue
    for x in lst:
        if UNIV=='current':
            if x['end'] is None: iv.setdefault(x['ticker'],[]).append((idx,'1900-01-01',None))
        else: iv.setdefault(x['ticker'],[]).append((idx,x['start'],x['end']))
tick=sorted(t for t in iv if os.path.exists(f"{PX}/{t.replace('^','_')}.parquet"))
need_member_days=0; have_member_days=0
frames={k:{} for k in 'OHLCV'}
for t in tick:
    d=rd(t).reindex(dates)
    for k,c in zip('OHLCV',['Open','High','Low','Close','Volume']): frames[k][t]=d[c].astype('float64')
O,H,L,C,V=[pd.DataFrame(frames[k],index=dates) for k in 'OHLCV']; del frames
member=pd.DataFrame(False,index=dates,columns=tick)
for t in tick:
    for idx,st,en in iv[t]:
        member.loc[(dates>=st)&((dates<en) if en else True),t]=True
# coverage of point-in-time members: how many member-days have prices
allm=set(iv)
miss=[t for t in allm if t not in tick and any((en is None or en>='2016-01-01') for _,_,en in iv[t])]
log(f"{len(tick)} tickers with prices; {len(miss)} past/present members since 2016 without Yahoo data (survivorship gap)")
sector={t:(M['sectors'].get(t) or f'n/a:{t}') for t in tick}
I=RL.indicators(O,H,L,C.ffill(limit=5),V,member)
I['C']=C   # raw closes for signals (no forward fill)
S,_=RL.entry_signals(I)
light=RL.market_light(rd('QQQ').Close.reindex(dates).ffill(),spy.Close.reindex(dates).ffill())
vix=rd('^VIX').Close.reindex(dates).ffill()
fx=pd.read_csv(f"{B}/ecb_usd.csv",index_col=0,parse_dates=True)['USD'].reindex(dates.union(pd.read_csv(f"{B}/ecb_usd.csv",index_col=0,parse_dates=True).index)).ffill().reindex(dates)  # USD per EUR
# earnings: trading days until the next 8-K item 2.02 filing (0 = today)
nd=len(dates); earn_soon=np.zeros((nd,len(tick)),dtype=bool); has_earn=0
for j,t in enumerate(tick):
    e=EARN.get(t)
    if not e: continue
    has_earn+=1
    pos=np.searchsorted(dates.values,pd.to_datetime(e).values)
    nxt=np.full(nd+1,10**6); 
    for p_ in pos:
        if p_<nd: nxt[p_]=p_
    nxt=np.minimum.accumulate(nxt[::-1])[::-1][:nd]
    earn_soon[:,j]=(nxt-np.arange(nd))<=5
log(f"earnings dates for {has_earn}/{len(tick)} tickers")
A={k:I[k].to_numpy(dtype='float64') for k in ('atr','rsi14','s20','s50','factor')}
FTOP=((I['factor'].rank(axis=1,pct=True)>=0.8)&RL.strong_extra(I,S)).to_numpy()   # STRONG: factor top 20% of that day's universe + rule A or RSI oversold (entry signal and earnings checked below)
CL=C.ffill(limit=5).to_numpy(); OP=O.to_numpy(); RAWC=C.to_numpy()
SIG={k:v.fillna(False).to_numpy(dtype=bool) for k,v in S.items()}
LIGHT=light.to_numpy(); VIX=vix.to_numpy(); FX=fx.to_numpy()
SEC=[sector[t] for t in tick]
del I,O,H,L,V
CAND={}
for k,s in SIG.items():
    lst=[]
    for t in range(nd):
        ix=np.where(s[t])[0]
        lst.append(ix[np.argsort(-np.nan_to_num(A['factor'][t,ix],nan=-1))][:40] if len(ix) else ix)
    CAND[k]=lst
log("signals ready: "+", ".join(f"{k}={int(v.sum())}" for k,v in SIG.items()))
end=dates[-1]; start10=dates[dates>=end-pd.DateOffset(years=10)][0]; split=dates[dates>=start10+pd.DateOffset(years=7)][0]
PERIODS={'in_sample':(start10,dates[dates<split][-1]),'out_of_sample':(split,end),'full':(start10,end)}
# ------------------------------------------------------------ simulator
def sim(entry,style,be,tstop,period,keep=False,red='slots'):
    """red='slots': the old RED rule (2 dip trades, unrounded fractional shares). red='funds': RED invests up to 50% of
    equity, STRONG setups first (entry rule + factor top 20% + rule A or RSI oversold + no earnings block), shares rounded down to 3 decimals."""
    cfg=RL.Cfg(entry=entry,exit_style=style,breakeven_pct=be,time_stop_days=tstop,red_mode='slots' if red=='slots' else 'funds')
    q=10**cfg.share_decimals if red!='slots' else None   # red='funds_strong' (comparison only): RED allows STRONG setups only
    i0=dates.get_loc(PERIODS[period][0]); i1=dates.get_loc(PERIODS[period][1])
    cash=ACCT; pos={}; buys=[]; sells=[]; eq=[]; trades=[]; inv=[]; dip=entry in RL.DIP_ENTRIES
    for t in range(i0,i1+1):
        f=FX[t]
        # 1. orders from yesterday's close at today's open
        for j,frac,why in sells:
            p=pos.get(j)
            if p is None: continue
            px_=OP[t,j] if np.isfinite(OP[t,j]) else CL[t,j]
            sh=min(p['sh'],p['sh0']*frac) if why.startswith('book') else p['sh']
            usd=sh*px_*(1-COST); eur=usd/f*(1-FXC); cash+=eur; p['proceeds']+=eur; p['sh']-=sh
            if not why.startswith('book') or p['sh']<=1e-9:
                trades.append({'ticker':tick[j],'entry_date':str(dates[p['i']].date()),'exit_date':str(dates[t].date()),'days':t-p['i'],'ret':p['proceeds']/p['cost']-1,'pnl':p['proceeds']-p['cost'],'why':why}); del pos[j]
        sells=[]
        for j,eur in buys:
            px_=OP[t,j]
            if not np.isfinite(px_) or eur>cash: continue
            usd=eur*(1-FXC)*f; sh=usd*(1-COST)/px_
            if q: sh=np.floor(sh*q)/q; eur=sh*px_/(1-COST)/f/(1-FXC)
            if sh<=0: continue
            cash-=eur
            a_=A['atr'][t-1,j]
            st=RL.entry_stop(px_,a_,cfg)
            pos[j]={'sh':sh,'sh0':sh,'cost':eur,'proceeds':0.0,'i':t,'P':RL.Position(entry=px_,init_stop=st,stop=st,high=px_),'sec':SEC[j],'stale':0}
        buys=[]
        # 2. value at the close
        val=cash; hold=[]
        for j,p in pos.items():
            c=CL[t,j]
            if not np.isfinite(c): c=p['P'].high; p['stale']+=1
            v=p['sh']*c/f; val+=v
            hold.append({'ticker':j,'sector':p['sec'],'value_eur':v,'risk_eur':max(0.0,p['P'].entry-p['P'].stop)*p['sh']/f})
        eq.append(val); inv.append((val-cash)/val)
        if t==i1: break
        # 3. exits decided on today's close
        lt=LIGHT[t]
        for j,p in pos.items():
            c=RAWC[t,j]
            if not np.isfinite(c):
                if p['stale']>5: sells.append((j,p['P'].left,'no price data'))
                continue
            acts=RL.update(p['P'],c,A['atr'][t,j],A['rsi14'][t,j],A['s20'][t,j],A['s50'][t,j],lt,VIX[t],earn_soon[t,j],cfg)
            for frac,why in acts: sells.append((j,frac,why))
        # 4. new entries decided on today's close
        if lt=='RED' and not dip and red=='slots': continue
        cands=[]
        for j in CAND[entry][t]:
            c=RAWC[t,j]; st=RL.entry_stop(c,A['atr'][t,j],cfg)
            eb=bool(earn_soon[t,j])
            cands.append({'ticker':j,'sector':SEC[j],'entry':c,'stop':st,'dip':dip and not (red=='funds_strong' and lt=='RED'),'earn_block':eb,'strong':bool(FTOP[t,j]) and not eb})
        if not cands: continue
        exiting={j for j,frac,why in sells if not why.startswith('book')}
        alloc=RL.allocate(cands,[h for h in hold if h['ticker'] not in exiting],lt,val,cfg)
        room=cash
        for a in alloc:
            if a['status']=='OK' and a['size_eur']<=room: buys.append((a['ticker'],a['size_eur'])); room-=a['size_eur']
    # close anything still open at the last close (marked)
    for j,p in pos.items():
        c=CL[i1,j] if np.isfinite(CL[i1,j]) else p['P'].high
        eur=p['sh']*c*(1-COST)/FX[i1]*(1-FXC)
        trades.append({'ticker':tick[j],'entry_date':str(dates[p['i']].date()),'exit_date':'open','days':i1-p['i'],'ret':(p['proceeds']+eur)/p['cost']-1,'pnl':p['proceeds']+eur-p['cost'],'why':'open at end'})
    e=pd.Series(eq,index=dates[i0:i0+len(eq)])
    res=metrics(e,trades,inv); res.update(signals_per_week(entry,i0,i1))
    res.update({'entry':entry,'exit':style,'be':be,'tstop':tstop,'period':period,'red':red})
    if keep: res['equity']=e; res['trade_list']=trades
    return res
def metrics(e,trades,inv=None):
    yrs=(e.index[-1]-e.index[0]).days/365.25; cagr=(e.iloc[-1]/e.iloc[0])**(1/yrs)-1; dd=(e/e.cummax()-1).min()
    r=np.array([x['ret'] for x in trades]) if trades else np.array([]); pn=np.array([x['pnl'] for x in trades]) if trades else np.array([])
    out={'cagr':cagr*100,'max_dd':dd*100,'ret_dd':cagr/abs(dd) if dd<0 else np.nan,'total':(e.iloc[-1]/e.iloc[0]-1)*100}
    if trades is not None:
        out.update({'trades':len(r),'win_rate':(r>0).mean()*100 if len(r) else np.nan,'avg_win':r[r>0].mean()*100 if (r>0).any() else np.nan,
          'avg_loss':r[r<=0].mean()*100 if (r<=0).any() else np.nan,'expectancy':r.mean()*100 if len(r) else np.nan,'exp_eur':pn.mean() if len(pn) else np.nan,
          'profit_factor':pn[pn>0].sum()/abs(pn[pn<0].sum()) if (pn<0).any() else np.nan,'trades_per_month':len(r)/(yrs*12),
          'time_invested':float(np.mean(np.array(inv)>0.01)*100) if inv else np.nan,'avg_exposure':float(np.mean(inv)*100) if inv else np.nan})
    return out
def signals_per_week(entry,i0,i1):
    s=SIG[entry][i0:i1+1]; w=(i1-i0+1)/5
    act=s&~earn_soon[i0:i1+1]
    if entry not in RL.DIP_ENTRIES: act=act&(LIGHT[i0:i1+1]!='RED')[:,None]
    return {'setups_week':s.sum()/w,'actionable_week':act.sum()/w}
def bench(period):
    a,b=PERIODS[period]; out={}
    fxp=fx.loc[a:b]
    for k in ('SPY','QQQ'): out[k]=metrics((rd(k).Close.reindex(dates).ffill().loc[a:b]/fxp),None)
    vt=rd('VT').Close.reindex(dates).ffill()/fx; vw=rd('VWCE.DE'); vw=vw.Close.reindex(dates).ffill() if vw is not None else None
    if vw is not None:
        s0=vw.first_valid_index(); r=vt.pct_change(); r.loc[s0:]=vw.pct_change().loc[s0:]; sp=(1+r.fillna(0)).cumprod()
    else: sp=vt; s0=None
    out['VWCE']=metrics(sp.loc[a:b],None); out['VWCE']['note']=f"VT in EUR before {s0.date() if s0 is not None else 'n/a'}, VWCE.DE after"
    return out
# ------------------------------------------------------------ grid
ENTRIES=['A','B','C','D','B_rsi2','B_rsi14','C_rsi2','C_rsi14','D_rsi2','D_rsi14']
GRID=[(e,'baseline',7,30) for e in ENTRIES]+[(e,x,b,30) for e in ENTRIES for x in ('thirds','half15','trail') for b in (5,7,10,15)]
def run(args): return sim(*args)
if __name__=='__main__':
    if '--one' in sys.argv:   # used by the survivorship checks: print one combo's metrics as JSON
        a_=sys.argv[sys.argv.index('--one')+1].split(','); e,x,b,ts=a_[:4]; rm=a_[4] if len(a_)>4 else 'slots'; out={}
        for p in ('in_sample','out_of_sample','full'): out[p]=sim(e,x,float(b),int(ts),p,red=rm)
        print('JSON'+json.dumps(out,default=float)); raise SystemExit
    log(f"universe={UNIV}; periods: "+", ".join(f"{k} {a.date()}..{b.date()}" for k,(a,b) in PERIODS.items()))
    jobs=[g+(p,) for g in GRID for p in ('in_sample','out_of_sample')]
    t0=time.time()
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool: res=pool.map(run,jobs,chunksize=4)
    log(f"grid {len(jobs)} sims in {time.time()-t0:.0f}s")
    df=pd.DataFrame(res); df.to_csv(f"{OUT}/grid.csv",index=False)
    BEN={p:bench(p) for p in PERIODS}
    meta={'periods':{k:[str(a.date()),str(b.date())] for k,(a,b) in PERIODS.items()},'bench':BEN,'universe':UNIV,
          'coverage':{'tickers_with_prices':len(tick),'members_without_data':len(miss),'earnings_tickers':has_earn,'earnings_sources':{k:sum(1 for v in EARN_SRC.values() if v==k) for k in ('edgar','yahoo')}},
          'missing_examples':sorted(miss)[:80],'signal_counts':{k:int(v.sum()) for k,v in SIG.items()}}
    json.dump(meta,open(f"{OUT}/grid_meta.json","w"),indent=1,default=float)
    log("saved grid.csv and grid_meta.json; run backtest/report.py next")
