"""10-year walk-forward backtest of the swing rules (run locally, not in CI). Reads bt_cache/ (see bt_data.py).
Writes results/backtest.md, results/backtest.json and results/equity.png. Nothing here places orders.

Mechanics: signals and exits are decided on the daily close and executed at the next day's open.
Account EUR 10,000; USD trades converted at the ECB reference rate; costs 0.2% per order (each side) + 0.1% FX per conversion."""
import json, os, sys, time
from multiprocessing import Pool
import numpy as np, pandas as pd
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0,ROOT)
import rules as RL
from common import replace_section
MKT=os.environ.get('BT_MARKET','US')   # 'IN': the India market (india.py; data from backtest/bt_data_in.py, today's Nifty members only)
B=f"{ROOT}/bt_cache"+("/in" if MKT=='IN' else ""); PX=f"{B}/prices"; OUT=f"{ROOT}/results"; os.makedirs(OUT,exist_ok=True)
COST=0.002; FXC=0.001; ACCT=10000.0
def log(m): print(time.strftime('%H:%M:%S'),m,flush=True)
# ------------------------------------------------------------ load
ICFG={}; SIMKW={}   # India: liquidity in INR and whole shares (RULES.md 10); empty for the US = unchanged defaults
if MKT=='IN':
    import yaml as _y, india as INM
    _ic=INM.cfg(_y.safe_load(open(f"{ROOT}/portfolio.yml"))); _u=pd.read_csv(f"{B}/universe.csv")
    if os.environ.get('BT_IN_INDICES'):   # subset of the cached universe, e.g. the 250-stock large+midcap version (india_bt.py)
        _lab={INM.INDEX_FILES[k][1] for k in os.environ['BT_IN_INDICES'].split(',')}
        _u=_u[_u.Index.astype(str).str.split('/').map(lambda x:bool(_lab&set(x)))]
    M={'intervals':{'IN':[{'ticker':t,'start':'1900-01-01','end':None} for t in _u.Symbol]},'sectors':dict(zip(_u.Symbol,_u.Sector))}
    ICFG=dict(min_price=float(_ic['min_price_inr']),min_dollar_volume=float(_ic['min_traded_value_inr'])); SIMKW=dict(share_decimals=int(_ic['share_decimals']))
else: M=json.load(open(f"{B}/members.json"))
EARN=json.load(open(f"{B}/earnings.json")) if os.path.exists(f"{B}/earnings.json") else {}; EARN_SRC=EARN.pop('_source',{})
def rd(s):
    f=f"{PX}/{s.replace('^','_')}.parquet"
    return pd.read_parquet(f) if os.path.exists(f) else None
spy=rd('^NSEI' if MKT=='IN' else 'SPY'); dates=spy.index[spy.index>='2014-01-01']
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
I=RL.indicators(O,H,L,C.ffill(limit=5),V,member,cfg=RL.Cfg(**ICFG))
I['C']=C   # raw closes for signals (no forward fill)
S,_=RL.entry_signals(I)
_SN,_PN=RL.entry_signals(I,RL.Cfg(trend_max_below_high_pct=None))   # trend filter without the 52-week-high condition (RULES.md 4, trend_high.py)
D_NOHI=_SN['D'].fillna(False).to_numpy(dtype=bool); TREND_NOHI=(I['univ']&_PN['relaxed trend']).fillna(False).to_numpy(dtype=bool); del _SN,_PN
if MKT=='IN':   # Nifty 50 in both roles of the light (RULES.md 10); INR per EUR
    _n=spy.Close.reindex(dates).ffill(); light=RL.market_light(_n,_n); vix=rd('^INDIAVIX').Close.reindex(dates).ffill()
    _fx=pd.read_csv(f"{B}/ecb_inr.csv",index_col=0,parse_dates=True)['INR']
else:
    light=RL.market_light(rd('QQQ').Close.reindex(dates).ffill(),spy.Close.reindex(dates).ffill())
    vix=rd('^VIX').Close.reindex(dates).ffill()
    _fx=pd.read_csv(f"{B}/ecb_usd.csv",index_col=0,parse_dates=True)['USD']
fx=_fx.reindex(dates.union(_fx.index)).ffill().reindex(dates)  # USD (India: INR) per EUR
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
    earn_soon[:,j]=(nxt-np.arange(nd))<=RL.Cfg().earnings_block_tdays
log(f"earnings dates for {has_earn}/{len(tick)} tickers")
A={k:I[k].to_numpy(dtype='float64') for k in ('atr','rsi14','s20','s50','factor')}
FTOP=((I['factor'].rank(axis=1,pct=True)>=RL.STRONG_FACTOR_PCT)&RL.strong_extra(I,S)).to_numpy()   # STRONG: factor top 20% of that day's universe + rule A or RSI oversold (entry signal and earnings checked below)
CL=C.ffill(limit=5).to_numpy(); OP=O.to_numpy(); RAWC=C.to_numpy()
SIG={k:v.fillna(False).to_numpy(dtype=bool) for k,v in S.items()}
LIGHT=light.to_numpy(); VIX=vix.to_numpy(); FX=fx.to_numpy()
SEC=[sector[t] for t in tick]
# REPEAT filter and ranking inputs for the live entry rule D (RULES.md 4.1 / 4.2): computed once, same functions as live
_t0=time.time(); RCFG=RL.Cfg()
HI52=I['hi52'].to_numpy(); HI20=C.shift(1).rolling(20,min_periods=20).max().to_numpy(); HA,LA=H.to_numpy(),L.to_numpy()
def repeat_counts(sig):
    """REPEAT history for every signal day of a (days x tickers) signal array: (counted, worked), same functions as live."""
    RT=np.zeros(sig.shape,dtype=np.int16); RW=np.zeros(sig.shape,dtype=np.int16)
    for j in range(sig.shape[1]):
        sg=sig[:,j]
        if not sg.any(): continue
        res,wk=RL.setup_outcomes(sg,OP[:,j],HA[:,j],LA[:,j],HI20[:,j],A['atr'][:,j],RCFG)
        for t in np.flatnonzero(sg): RT[t,j],RW[t,j],_=RL.repeat_stats(sg,res,wk,t,RCFG)
    return RT,RW
STRONGA=FTOP&~earn_soon
def score(RT,RW): return RL.rank_score(STRONGA,RW,RT,A['factor'],RAWC,HI52)   # the live ranking score, vectorised
REP_T,REP_W=repeat_counts(SIG['D']); SCORE=score(REP_T,REP_W)
NEARHI=(RAWC>=HI52*(1-RCFG.near_high_pct/100))&np.isfinite(HI52)
REPOK=REP_W>=RCFG.repeat_min_worked
log(f"repeat stats for D in {time.time()-_t0:.0f}s: {int(SIG['D'].sum())} signals, {int((SIG['D']&REPOK).sum())} pass the repeat filter, {int((SIG['D']&NEARHI).sum())} within 3% of the 52-week high")
# news proxy (RULES.md 4.3): gap down >5% or a 3x-volume down day in the 5 sessions before the signal; gap-only and volume-only variants
_Cf=C.ffill(limit=5)
NPX={'both':RL.news_proxy(O,_Cf,V,RL.Cfg()).to_numpy(),'gap':RL.news_proxy(O,_Cf,V,RL.Cfg(news_proxy_vol_mult=1e9)).to_numpy(),
     'vol':RL.news_proxy(O,_Cf,V,RL.Cfg(news_proxy_gap_pct=1e9)).to_numpy()}
log(f"news proxy: {int((SIG['D']&NPX['both']).sum())} of {int(SIG['D'].sum())} rule-D signals had a gap down >5% or 3x-volume down day in the 5 sessions before")
del I,O,H,L,V,_Cf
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
if MKT=='IN':   # the same calendar periods as the US test (results/grid_meta.json), snapped to NSE trading days
    _pm=json.load(open(f"{OUT}/grid_meta.json"))['periods']
    PERIODS={k:(dates[dates>=a][0],dates[dates<=b][-1]) for k,(a,b) in _pm.items()}
# ------------------------------------------------------------ simulator
def day_cands(entry,t,rep,nh,order,npx=None):
    """Candidate indices on day t, best first. order='rank': the ranking score (RULES.md 4.2); 'factor': factor score (old order)."""
    m=SIG[entry][t]
    if rep: m=m&REPOK[t]
    if nh: m=m&~NEARHI[t]
    if npx: m=m&~NPX[npx][t]
    ix=np.where(m)[0]
    if not len(ix): return ix
    key=SCORE[t,ix] if order=='rank' else np.nan_to_num(A['factor'][t,ix],nan=-1)
    return ix[np.argsort(-key,kind='stable')][:40]
def sim(entry,style,be,tstop,period,keep=False,red='slots',rep=False,nh=False,order='factor',npx=None,upd=None,intraday=False):
    """red='slots': the old RED rule (2 dip trades, unrounded fractional shares). red='funds': RED invests up to 50% of
    equity, STRONG setups first (entry rule + factor top 20% + rule A or RSI oversold + no earnings block), shares rounded down to 3 decimals.
    upd / intraday (exit_fixes.py only; defaults = the live engine): upd replaces rules.update; intraday=True makes the stop a resting
    order: the day's low touching it sells at the stop, or at the open if the stock opened below it."""
    cfg=RL.Cfg(entry=entry,exit_style=style,breakeven_pct=be,time_stop_days=tstop,red_mode={'slots':'slots','funds':'funds','funds_strong':'strong'}[red],**SIMKW)
    q=10**cfg.share_decimals if red!='slots' else None   # red='funds_strong' = the live 'strong' mode: RED allows STRONG setups only
    i0=dates.get_loc(PERIODS[period][0]); i1=dates.get_loc(PERIODS[period][1])
    cash=ACCT; pos={}; buys=[]; sells=[]; eq=[]; trades=[]; inv=[]; dip=entry in RL.DIP_ENTRIES; RANK={}; NRANK={}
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
                trades.append({'ticker':tick[j],'rank':p.get('rank'),'entry_date':str(dates[p['i']].date()),'exit_date':str(dates[t].date()),'days':t-p['i'],'ret':p['proceeds']/p['cost']-1,'pnl':p['proceeds']-p['cost'],'why':why}); del pos[j]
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
            pos[j]={'sh':sh,'sh0':sh,'cost':eur,'proceeds':0.0,'i':t,'rank':RANK.get(j),'P':RL.Position(entry=px_,init_stop=st,stop=st,high=px_),'sec':SEC[j],'stale':0}
        buys=[]; RANK={}
        if intraday:
            for j in list(pos):
                p=pos[j]; st=p['P'].stop; lo_=LA[t,j]
                if not (np.isfinite(lo_) and 0<lo_<=st): continue   # 0/negative = bad print
                px_=min(OP[t,j],st) if np.isfinite(OP[t,j]) else st
                eur=p['sh']*px_*(1-COST)/f*(1-FXC); cash+=eur; p['proceeds']+=eur
                trades.append({'ticker':tick[j],'rank':p.get('rank'),'entry_date':str(dates[p['i']].date()),'exit_date':str(dates[t].date()),'days':t-p['i'],'ret':p['proceeds']/p['cost']-1,'pnl':p['proceeds']-p['cost'],'why':'intraday stop'}); del pos[j]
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
            acts=(upd or RL.update)(p['P'],c,A['atr'][t,j],A['rsi14'][t,j],A['s20'][t,j],A['s50'][t,j],lt,VIX[t],earn_soon[t,j],cfg)
            for frac,why in acts: sells.append((j,frac,why))
        # 4. new entries decided on today's close
        if lt=='RED' and not dip and red=='slots': continue
        cands=[]
        dc=CAND[entry][t] if (not rep and not nh and not npx and order=='factor') else day_cands(entry,t,rep,nh,order,npx)
        NRANK={j:k+1 for k,j in enumerate(dc)}
        for j in dc:
            c=RAWC[t,j]; st=RL.entry_stop(c,A['atr'][t,j],cfg)
            eb=bool(earn_soon[t,j])
            cands.append({'ticker':j,'sector':SEC[j],'entry':c,'stop':st,'dip':dip,'earn_block':eb,'strong':bool(FTOP[t,j]) and not eb})
        if not cands: continue
        exiting={j for j,frac,why in sells if not why.startswith('book')}
        # sizing base is the fixed account (RULES.md 5), as live: no compounding; profits stay as cash, losses shrink the cash
        # that can be spent (buys never exceed cash), every cap is a share of the fixed EUR 10,000
        alloc=RL.allocate(cands,[h for h in hold if h['ticker'] not in exiting],lt,ACCT,cfg)
        room=cash
        for a in alloc:
            if a['status']=='OK' and a['size_eur']<=room: buys.append((a['ticker'],a['size_eur'])); room-=a['size_eur']; RANK[a['ticker']]=NRANK.get(a['ticker'])
    # close anything still open at the last close (marked)
    for j,p in pos.items():
        c=CL[i1,j] if np.isfinite(CL[i1,j]) else p['P'].high
        eur=p['sh']*c*(1-COST)/FX[i1]*(1-FXC)
        trades.append({'ticker':tick[j],'rank':p.get('rank'),'entry_date':str(dates[p['i']].date()),'exit_date':'open','days':i1-p['i'],'ret':(p['proceeds']+eur)/p['cost']-1,'pnl':p['proceeds']+eur-p['cost'],'why':'open at end'})
    e=pd.Series(eq,index=dates[i0:i0+len(eq)])
    res=metrics(e,trades,inv); res.update(signals_per_week(entry,i0,i1,rep,nh,npx))
    res.update({'entry':entry,'exit':style,'be':be,'tstop':tstop,'period':period,'red':red,'rep':rep,'nh':nh,'order':order})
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
def signals_per_week(entry,i0,i1,rep=False,nh=False,npx=None):
    s=SIG[entry][i0:i1+1]; w=(i1-i0+1)/5
    if npx: s=s&~NPX[npx][i0:i1+1]
    if rep: s=s&REPOK[i0:i1+1]
    if nh: s=s&~NEARHI[i0:i1+1]
    act=s&~earn_soon[i0:i1+1]
    if entry not in RL.DIP_ENTRIES: act=act&(LIGHT[i0:i1+1]!='RED')[:,None]
    return {'setups_week':s.sum()/w,'actionable_week':act.sum()/w}
def bench(period):
    a,b=PERIODS[period]; out={}
    fxp=fx.loc[a:b]
    if MKT=='IN':   # the Nifty 50 price index in EUR (Yahoo's NIFTYBEES ETF history has an unadjusted 2019 split)
        for k in ('^NSEI',):
            x=rd(k); out[k]=metrics((x.Close.reindex(dates).ffill().loc[a:b]/fxp),None) if x is not None else None
        return out
    for k in ('SPY','QQQ'): out[k]=metrics((rd(k).Close.reindex(dates).ffill().loc[a:b]/fxp),None)
    vt=rd('VT').Close.reindex(dates).ffill()/fx; vw=rd('VWCE.DE'); vw=vw.Close.reindex(dates).ffill() if vw is not None else None
    if vw is not None:
        s0=vw.first_valid_index(); r=vt.pct_change(); r.loc[s0:]=vw.pct_change().loc[s0:]; sp=(1+r.fillna(0)).cumprod()
    else: sp=vt; s0=None
    out['VWCE']=metrics(sp.loc[a:b],None); out['VWCE']['note']=f"VT in EUR before {s0.date() if s0 is not None else 'n/a'}, VWCE.DE after"
    return out
# ------------------------------------------------------------ shared by the variant scripts (rank_repeat.py, news_proxy.py, trend_high.py)
LIVE=('D','baseline',7.0,30)   # live combo: entry, exit style, break-even, time stop; the live filters and RED mode come from portfolio.yml
import yaml
LCFG=RL.Cfg.from_yaml(yaml.safe_load(open(f"{ROOT}/portfolio.yml")))
LIVE_KW=dict(red={'strong':'funds_strong','funds':'funds','slots':'slots'}[LCFG.red_mode],order='rank',rep=LCFG.repeat_filter,nh=LCFG.near_high_exclude,
             npx='both' if LCFG.news_proxy_filter else None)   # sim() keyword arguments for the live rules (live always ranks)
LIVE_FLAGS=('rank',)+(('rep',) if LCFG.repeat_filter else ())+(('nh',) if LCFG.near_high_exclude else ())+(('npx',) if LCFG.news_proxy_filter else ())   # the same, for --one
LIVE_DESC=", ".join(["ranking order"]+(["repeat filter"] if LCFG.repeat_filter else [])+(["52-week-high exclusion"] if LCFG.near_high_exclude else [])
                    +(["news proxy"] if LCFG.news_proxy_filter else [])+[{'strong':'RED = STRONG setups only within the 50% cap','funds':'RED = dip or STRONG within the 50% cap','slots':'RED = 2 dip trades at half size'}[LCFG.red_mode]])
PER=('in_sample','out_of_sample','full'); PN={'in_sample':'First 7 years','out_of_sample':'Last 3 years','full':'Full 10 years'}
f2=lambda v,d=2: '–' if v is None or (isinstance(v,float) and np.isnan(v)) else f"{v:.{d}f}"
def write_section(tag,md): replace_section(f"{OUT}/backtest.md",tag,md)
# ------------------------------------------------------------ grid
ENTRIES=['A','B','C','D','B_rsi2','B_rsi14','C_rsi2','C_rsi14','D_rsi2','D_rsi14']
GRID=[(e,'baseline',7,30) for e in ENTRIES]+[(e,x,b,30) for e in ENTRIES for x in ('thirds','half15','trail') for b in (5,7,10,15)]
def run(args): return sim(*args)
if __name__=='__main__':
    if '--one' in sys.argv:   # used by the survivorship checks: print one combo's metrics as JSON
        a_=sys.argv[sys.argv.index('--one')+1].split(','); e,x,b,ts=a_[:4]; rm=a_[4] if len(a_)>4 else 'slots'; out={}
        flags=a_[5:]   # optional: rep (repeat filter), nh (52-week-high exclusion), npx (news proxy), rank (ranking order instead of factor)
        for p in ('in_sample','out_of_sample','full'): out[p]=sim(e,x,float(b),int(ts),p,red=rm,rep='rep' in flags,nh='nh' in flags,order='rank' if 'rank' in flags else 'factor',npx='both' if 'npx' in flags else None)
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
