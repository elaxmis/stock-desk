"""RED-market leaders setup (review doc, "New setup: RED-market leaders"): BACKTEST ONLY. Nothing here changes rules.py,
portfolio.yml or the dashboard, and nothing places orders. Run after bt_data.py and backtest/edgar_pit.py: python backtest/leaders.py

Scan (only on days the light is RED, decided on the finished close), all of:
- relative strength: the stock/SPY ratio is at a 63-day high, OR the stock's change since SPY's last 52-week closing high is better than
  a third of SPY's fall over the same days (down less than 1/3 of SPY's fall, or up);
- own trend: close > 50-day, 50-day higher than 10 sessions ago, close within 10% of the 52-week closing high;
- buyers in control: volume on up days > volume on down days over the last 20 sessions;
- quality veto (variant): not Avoid and no high-severity red flag in the point-in-time scorecard of backtest/fund_veto.py (#37);
  no verdict = no veto. Also run without the veto;
- no earnings within 5 trading days (SEC 8-K item 2.02 dates, as the live backtest); live liquidity and point-in-time members.
Entries (each tested): (a) pullback: the low touched the 10- or 20-day average (within 1%) on a bounce day (up close in the upper half
of the range) and the close is above the 20-day; (b) a new 52-week closing high on volume >= 1.5x the prior 50-day average.
Buy at the next open, skipped if that open is above the signal close + 2%.
Exits: initial stop = the tighter of 2x ATR(14) and -7.5% from the fill; stop to break-even after a close >= +5% (also +7%);
tight mode (from entry, and whenever the light is RED): trail 2x ATR below the highest close, exit on a close below the 20-day;
loose mode (once the light is GREEN; YELLOW keeps the current mode): trail 3x ATR, exit on a close below the 50-day; always exit when the
stock/SPY ratio closes at a 20-day low. The trail ratchets up within a mode and is re-based when the mode changes; the stop never goes
below the initial / break-even floor. No profit booking, no time stop (the review doc lists none).
Size: half size (rules.base_size_eur under RED), at most 3 leaders at once, inside the 50% RED invested cap together with the live
positions, sector cap 2 and the 5% open-risk cap across all positions (rules.allocate). Ranked by the change since SPY's peak.
Add-on = live rules + leaders sharing one EUR 10,000 account; standalone = leaders only. Same data, costs, ECB conversion, fixed sizing,
periods and gate as results/backtest.md."""
import json, os, sys
import numpy as np, pandas as pd
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rules as RL
GAP_PCT=2.0; MAX_LEADERS=3; STOP_PCT=7.5; ATR_STOP=2.0; K_TIGHT=2.0; K_LOOSE=3.0
FALLS=(('Aug-Dec 2018','2018-08-29','2018-12-24'),('Feb-Mar 2020','2020-02-19','2020-03-23'),('Dec 2021-Nov 2022','2021-11-19','2022-11-03'),('Feb-Apr 2025','2025-02-19','2025-04-08'))   # QQQ peak to trough windows (checked below against the data)

# ---------------------------------------------------------------- signals (pure, DataFrames dates x tickers)
def rs_since_peak(C,spy,n=252):
    """(stock change, SPY change) since SPY's last n-day closing high (per day)."""
    s=spy.to_numpy(dtype=float); idx=np.zeros(len(s),dtype=int)
    for t in range(len(s)):
        a=max(0,t-n+1); w=s[a:t+1]; idx[t]=a+int(np.nanargmax(w)) if np.isfinite(w).any() else t
    Cn=C.to_numpy(dtype=float); st=Cn/Cn[idx]-1; sp=s/s[idx]-1
    return pd.DataFrame(st,index=C.index,columns=C.columns),pd.Series(sp,index=C.index)

def leader_scan(C,H,L,V,spy,s10,s20,s50,hi52,ok):
    """Masks: 'scan' (relative strength + own trend + buyers in control, inside ok), entries 'a' (pullback) and 'b' (52-week high on volume),
    'rs_low' (ratio at a 20-day low: exit), 'rs' (change since SPY's peak, the ranking key). ok: liquid members, light RED, no earnings, (veto)."""
    R=C.div(spy,axis=0)
    st,sp=rs_since_peak(C,spy)
    rs=(R>=R.rolling(63,min_periods=63).max())|(st.gt(sp/3,axis=0))
    trend=(C>s50)&(s50>s50.shift(10))&(C>=0.9*hi52)
    up=C>C.shift(1); dn=C<C.shift(1)
    buyers=(V.where(up,0).rolling(20,min_periods=20).sum())>(V.where(dn,0).rolling(20,min_periods=20).sum())
    scan=ok&rs&trend&buyers
    rng=H-L; bounce=(C>C.shift(1))&(rng>0)&((C-L)>=0.5*rng)
    a=scan&bounce&((L<=s10*1.01)|(L<=s20*1.01))&(C>s20)
    b=scan&(C>=hi52)&(V>=1.5*V.shift(1).rolling(50,min_periods=50).mean())
    rs_low=R<R.shift(1).rolling(19,min_periods=19).min()
    return {'scan':scan,'a':a,'b':b,'rs_low':rs_low,'rs':st}

def gap_ok(open_,signal_close,pct=GAP_PCT): return bool(np.isfinite(open_) and open_<=signal_close*(1+pct/100))
def leader_stop(fill,atr_): return float(max(fill-ATR_STOP*atr_ if np.isfinite(atr_) else -np.inf,fill*(1-STOP_PCT/100)))

def leader_update(p,c,atr_,s20,s50,light,rs_low,be_pct):
    """One close for a leader position p (dict: entry, floor, trail, high, mode). Mutates p; returns the exit reason or None."""
    p['high']=max(p['high'],c)
    if c>=p['entry']*(1+be_pct/100): p['floor']=max(p['floor'],p['entry'])
    mode='loose' if light=='GREEN' else ('tight' if light=='RED' else p['mode'])
    if mode!=p['mode']: p['mode']=mode; p['trail']=-np.inf
    k=K_TIGHT if p['mode']=='tight' else K_LOOSE
    if np.isfinite(atr_): p['trail']=max(p['trail'],p['high']-k*atr_)
    stop=max(p['floor'],p['trail'])
    if c<=stop: return 'trailing stop' if p['trail']>p['floor'] else ('break-even stop' if p['floor']>=p['entry'] else 'stop')
    if p['mode']=='tight' and np.isfinite(s20) and c<s20: return 'close below 20-day'
    if p['mode']=='loose' and np.isfinite(s50) and c<s50: return 'close below 50-day'
    if rs_low: return 'stock/SPY ratio 20-day low'
    return None

def spells(red):
    """[(start, end)] index ranges of consecutive RED days."""
    out=[]; s=None
    for i,v in enumerate(red):
        if v and s is None: s=i
        if not v and s is not None: out.append((s,i-1)); s=None
    if s is not None: out.append((s,len(red)-1))
    return out

# ---------------------------------------------------------------- runner
if __name__=='__main__':
    import gzip, time
    from multiprocessing import Pool
    sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
    import backtest as bt, scorecard as SCD, edgar_facts as E, fund_veto as FV
    from backtest import PER, PN, f2
    nd,nt=len(bt.dates),len(bt.tick); mem=bt.member.to_numpy()
    # ---- point-in-time scorecard state (#37 method), cached in bt_cache (not committed)
    SF=f"{bt.B}/leaders_state.npz"
    if os.path.exists(SF) and np.load(SF)['STATE'].shape==(nd,nt): STATE=np.load(SF)['STATE']
    else:
        ED=f"{bt.B}/edgar3"
        FACTS={t:json.load(gzip.open(f"{ED}/{t}.json.gz",'rt')) for t in bt.tick if os.path.exists(f"{ED}/{t}.json.gz")}
        FACTS={t:c for t,c in FACTS.items() if c.get('v')==E.CACHE_V}
        EVS={t:json.load(open(f"{ED}/{t}.events.json")) for t in bt.tick if os.path.exists(f"{ED}/{t}.events.json")}
        SPL=json.load(open(f"{bt.B}/splits.json")) if os.path.exists(f"{bt.B}/splits.json") else {}
        month=bt.dates.to_period('M'); firsts=[i for i in range(nd) if i==0 or month[i]!=month[i-1]]
        CODES={'unknown':0,'ok':1,'avoid':2,'high_flag':3}
        def month_job(i):
            asof=str(bt.dates[i].date()); today=bt.dates[i].date(); rows=[]
            for j in np.flatnonzero(mem[i]):
                t=bt.tick[j]; fc=FACTS.get(t); sec=bt.sector.get(t)
                if not fc: continue
                fp=FV.fc_asof(fc,asof); px=bt.RAWC[i,j] if np.isfinite(bt.RAWC[i,j]) else bt.CL[i,j]
                row,info=FV.row_inputs(fp,asof,px,SPL.get(t))
                try: m,notes=SCD.us_measures(fp,info,row,FV.events_asof(EVS.get(t),asof),sec=='Financials',today)
                except Exception as ex: m,notes={},{'_':type(ex).__name__}
                rows.append((j,{'sector':sec,'m':m,'notes':notes,'row':row},sec))
            sc=[x[1] for x in rows if x[1]['m']]
            try: SCD.relative(sc)
            except Exception: pass
            return i,[(j,CODES[FV.veto_state(SCD.score(x['m'],'US',sec=='Financials',x['notes'],sector=sec)) if x['m'] else 'unknown']) for j,x,sec in rows]
        with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool: MON=dict(pool.map(month_job,firsts,chunksize=4))
        STATE=np.zeros((nd,nt),dtype=np.int8)
        for n,i in enumerate(firsts):
            nxt=firsts[n+1] if n+1<len(firsts) else nd
            for j,s in MON[i]: STATE[i:nxt,j]=s
        np.savez_compressed(SF,STATE=STATE)
    VETO=(STATE==2)|(STATE==3)
    # ---- extra price fields (High, Low, Volume were dropped by backtest.py after its indicators)
    fr={k:{} for k in 'HLV'}
    for t in bt.tick:
        d=bt.rd(t).reindex(bt.dates)
        for k,c in zip('HLV',('High','Low','Volume')): fr[k][t]=d[c].astype('float64')
    Hh,Ll,Vv=[pd.DataFrame(fr[k],index=bt.dates) for k in 'HLV']; del fr
    Cr=bt.C; Cf=Cr.ffill(limit=5); spy=bt.spy.Close.reindex(bt.dates).ffill()
    dvol=(Cf*Vv).rolling(20,min_periods=15).mean(); liquid=((Cf>RL.Cfg().min_price)&(dvol>RL.Cfg().min_dollar_volume)).to_numpy()
    RED=(bt.LIGHT=='RED')
    base_ok=liquid&mem&RED[:,None]&~bt.earn_soon
    mk=lambda a:pd.DataFrame(a,index=bt.dates,columns=bt.tick)
    s10=RL.sma(Cf,10); s20=mk(bt.A['s20']); s50=mk(bt.A['s50']); hi52=mk(bt.HI52)
    SCN={}
    for vk,okm in (('noveto',base_ok),('veto',base_ok&~VETO)):
        m=leader_scan(Cr,Hh,Ll,Vv,spy,s10,s20,s50,hi52,mk(okm))
        SCN[vk]={k:(v.fillna(False).to_numpy(dtype=bool) if k!='rs' else v.to_numpy(dtype=float)) for k,v in m.items()}
    RSLOW=SCN['noveto']['rs_low']; RSK=SCN['noveto']['rs']
    bt.log("leader scan: "+", ".join(f"{vk} {k}={int(SCN[vk][k].sum())}" for vk in SCN for k in ('scan','a','b'))+f"; RED days {int(RED.sum())}")
    OP,CL,RAWC,FX,LIGHT,A,SEC=bt.OP,bt.CL,bt.RAWC,bt.FX,bt.LIGHT,bt.A,bt.SEC
    COST,FXC,ACCT=bt.COST,bt.FXC,bt.ACCT
    def run(args):
        """args: (period, live, leaders) with leaders None or (entry 'a'/'b', be_pct, 'veto'/'noveto'). backtest.sim's live loop plus a leader sleeve."""
        period,live,ld=args
        entry,style,be,tstop=bt.LIVE; kw=bt.LIVE_KW
        cfg=RL.Cfg(entry=entry,exit_style=style,breakeven_pct=be,time_stop_days=tstop,red_mode={'slots':'slots','funds':'funds','funds_strong':'strong'}[kw['red']])
        q=10**cfg.share_decimals
        i0=bt.dates.get_loc(bt.PERIODS[period][0]); i1=bt.dates.get_loc(bt.PERIODS[period][1])
        cash=ACCT; pos={}; lpos={}; buys=[]; lbuys=[]; sells=[]; lsells=[]; eq=[]; trades=[]; ltrades=[]; inv=[]; RANK={}; NRANK={}
        LS=SCN[ld[2]] if ld else None
        def fill(eur,px_,f):
            usd=eur*(1-FXC)*f; sh=np.floor(usd*(1-COST)/px_*q)/q; return sh,(sh*px_/(1-COST)/f/(1-FXC) if sh>0 else 0.0)
        for t in range(i0,i1+1):
            f=FX[t]
            for book,sl,tl in ((pos,sells,trades),(lpos,lsells,ltrades)):
                for j,frac,why in sl:
                    p=book.get(j)
                    if p is None: continue
                    px_=OP[t,j] if np.isfinite(OP[t,j]) else CL[t,j]
                    sh=min(p['sh'],p['sh0']*frac) if why.startswith('book') else p['sh']
                    eur=sh*px_*(1-COST)/f*(1-FXC); cash+=eur; p['proceeds']+=eur; p['sh']-=sh
                    if not why.startswith('book') or p['sh']<=1e-9:
                        tl.append({'ticker':bt.tick[j],'entry_date':str(bt.dates[p['i']].date()),'exit_date':str(bt.dates[t].date()),'i':p['i'],'days':t-p['i'],'ret':p['proceeds']/p['cost']-1,'pnl':p['proceeds']-p['cost'],'why':why}); del book[j]
            sells=[]; lsells=[]
            for j,eur in buys:
                px_=OP[t,j]
                if not np.isfinite(px_) or eur>cash: continue
                sh,eur=fill(eur,px_,f)
                if sh<=0: continue
                cash-=eur; st=RL.entry_stop(px_,A['atr'][t-1,j],cfg)
                pos[j]={'sh':sh,'sh0':sh,'cost':eur,'proceeds':0.0,'i':t,'P':RL.Position(entry=px_,init_stop=st,stop=st,high=px_),'sec':SEC[j],'stale':0}
            for j,eur,sc in lbuys:
                px_=OP[t,j]
                if not gap_ok(px_,sc) or eur>cash or j in pos: continue
                sh,eur=fill(eur,px_,f)
                if sh<=0: continue
                cash-=eur; st=leader_stop(px_,A['atr'][t-1,j])
                lpos[j]={'sh':sh,'sh0':sh,'cost':eur,'proceeds':0.0,'i':t,'entry':px_,'floor':st,'trail':-np.inf,'high':px_,'mode':'tight','sec':SEC[j],'stale':0}
            buys=[]; lbuys=[]
            val=cash; hold=[]
            for book in (pos,lpos):
                for j,p in book.items():
                    c=CL[t,j]
                    if not np.isfinite(c): c=(p['P'].high if 'P' in p else p['high']); p['stale']+=1
                    v=p['sh']*c/f; val+=v
                    stop=p['P'].stop if 'P' in p else max(p['floor'],p['trail']); ent=p['P'].entry if 'P' in p else p['entry']
                    hold.append({'ticker':j,'sector':p['sec'],'value_eur':v,'risk_eur':max(0.0,ent-stop)*p['sh']/f})
            eq.append(val); inv.append((val-cash)/val)
            if t==i1: break
            lt=LIGHT[t]
            for j,p in pos.items():
                c=RAWC[t,j]
                if not np.isfinite(c):
                    if p['stale']>5: sells.append((j,p['P'].left,'no price data'))
                    continue
                for frac,why in RL.update(p['P'],c,A['atr'][t,j],A['rsi14'][t,j],A['s20'][t,j],A['s50'][t,j],lt,bt.VIX[t],bt.earn_soon[t,j],cfg): sells.append((j,frac,why))
            for j,p in lpos.items():
                c=RAWC[t,j]
                if not np.isfinite(c):
                    if p['stale']>5: lsells.append((j,1.0,'no price data'))
                    continue
                why=leader_update(p,c,A['atr'][t,j],A['s20'][t,j],A['s50'][t,j],lt,bool(RSLOW[t,j]),ld[1])
                if why: lsells.append((j,1.0,why))
            exiting={j for j,frac,why in sells if not why.startswith('book')}|{j for j,_,_ in lsells}
            held_now=[h for h in hold if h['ticker'] not in exiting]
            room=cash; queued=[]
            if live:
                dc=bt.day_cands(entry,t,kw['rep'],kw['nh'],kw['order'],kw['npx'])
                cands=[]
                for j in dc:
                    if j in lpos: continue
                    c=RAWC[t,j]; st=RL.entry_stop(c,A['atr'][t,j],cfg); eb=bool(bt.earn_soon[t,j])
                    cands.append({'ticker':j,'sector':SEC[j],'entry':c,'stop':st,'dip':True,'earn_block':eb,'strong':bool(bt.FTOP[t,j]) and not eb})
                if cands:
                    for a in RL.allocate(cands,held_now,lt,ACCT,cfg):
                        if a['status']=='OK' and a['size_eur']<=room:
                            buys.append((a['ticker'],a['size_eur'])); room-=a['size_eur']
                            queued.append({'ticker':a['ticker'],'sector':SEC[a['ticker']],'value_eur':a['size_eur'],'risk_eur':a['risk_eur']})
            if ld and lt=='RED':
                slots=MAX_LEADERS-len([j for j in lpos if j not in exiting])
                if slots>0:
                    ix=np.flatnonzero(LS[ld[0]][t]); ix=[j for j in ix[np.argsort(-np.nan_to_num(RSK[t,ix],nan=-9),kind='stable')] if j not in pos and j not in lpos and j not in {b[0] for b in buys}][:40]
                    cands=[{'ticker':j,'sector':SEC[j],'entry':RAWC[t,j],'stop':leader_stop(RAWC[t,j],A['atr'][t,j]),'dip':True,'earn_block':False,'strong':True} for j in ix]
                    if cands:
                        for a in RL.allocate(cands,held_now+queued,'RED',ACCT,cfg):
                            if slots>0 and a['status']=='OK' and a['size_eur']<=room:
                                lbuys.append((a['ticker'],a['size_eur'],RAWC[t,a['ticker']])); room-=a['size_eur']; slots-=1
        for book,tl in ((pos,trades),(lpos,ltrades)):
            for j,p in book.items():
                c=CL[i1,j] if np.isfinite(CL[i1,j]) else (p['P'].high if 'P' in p else p['high'])
                eur=p['sh']*c*(1-COST)/FX[i1]*(1-FXC)
                tl.append({'ticker':bt.tick[j],'entry_date':str(bt.dates[p['i']].date()),'exit_date':'open','i':p['i'],'days':i1-p['i'],'ret':(p['proceeds']+eur)/p['cost']-1,'pnl':p['proceeds']+eur-p['cost'],'why':'open at end'})
        e=pd.Series(eq,index=bt.dates[i0:i0+len(eq)])
        res=bt.metrics(e,trades+ltrades,inv)
        lr=np.array([x['ret'] for x in ltrades]); rr=np.array([x['ret'] for x in trades if LIGHT[x['i']-1]=='RED'])   # live trades bought after a RED close = the live RED rule
        res.update({'leader_trades':len(lr),'leader_exp':float(lr.mean()*100) if len(lr) else np.nan,'leader_win':float((lr>0).mean()*100) if len(lr) else np.nan,
                    'live_red_trades':len(rr),'live_red_exp':float(rr.mean()*100) if len(rr) else np.nan,'equity':e,'ltrades':ltrades,'trades_all':trades,
                    'leader_signals_week':float(LS[ld[0]][i0:i1+1].sum()/((i1-i0+1)/5)) if ld else np.nan})
        if live: res.update(bt.signals_per_week(entry,i0,i1,kw['rep'],kw['nh'],kw['npx']))
        else: res['actionable_week']=res['leader_signals_week']
        return args,res
    VAR=[(e_,b_,v_) for e_ in ('a','b') for b_ in (5.0,7.0) for v_ in ('veto','noveto')]
    jobs=[(p,True,None) for p in PER]+[(p,lv,ld) for p in PER for lv in (True,False) for ld in VAR]
    t0=time.time()
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool: RES=dict(pool.map(run,jobs))
    bt.log(f"{len(jobs)} sims in {time.time()-t0:.0f}s")
    BEN={p:bt.bench(p)['SPY'] for p in PER}; two=('in_sample','out_of_sample')
    chk={p:bt.sim(*bt.LIVE,p,**bt.LIVE_KW) for p in two}
    bt.log('engine check (live in this loop vs backtest.sim): '+', '.join(f"{p} {RES[(p,True,None)]['ret_dd']:.4f} vs {chk[p]['ret_dd']:.4f}, trades {RES[(p,True,None)]['trades']} vs {chk[p]['trades']}" for p in two))
    key=lambda lv,ld:(lv,ld); LIVEK=(True,None)
    def R(p,lv,ld): return RES[(p,lv,ld)]
    def gate(lv,ld):
        g={'expectancy>0':all(R(p,lv,ld)['expectancy']>0 for p in two),'CAGR/DD>SPY':all(R(p,lv,ld)['ret_dd']>BEN[p]['ret_dd'] for p in two),
           'CAGR/DD>live':all(R(p,lv,ld)['ret_dd']>R(p,True,None)['ret_dd'] for p in two),'>=30 trades':all(R(p,lv,ld)['trades']>=30 for p in two),
           'maxDD<15%':all(R(p,lv,ld)['max_dd']>-15 for p in two),'>=3 setups/wk':all(R(p,lv,ld)['actionable_week']>=3 for p in two)}
        g['pass']=bool(g['expectancy>0'] and g['maxDD<15%'] and g['>=30 trades'] and g['>=3 setups/wk'] and (g['CAGR/DD>SPY'] or g['CAGR/DD>live'])); return g
    ALL=[(True,ld) for ld in VAR]+[(False,ld) for ld in VAR]
    GT={k:gate(*k) for k in ALL}
    def nm(lv,ld):
        if ld is None: return 'Current live rules (RED = STRONG only)'
        return f"{'Live + leaders' if lv else 'Leaders alone'}: entry {'(a) pullback to 10/20-day' if ld[0]=='a' else '(b) 52-week high on 1.5x volume'}, break-even +{ld[1]:g}%, {'quality veto' if ld[2]=='veto' else 'no veto'}"
    # ---- windows on the full-period equity curves
    d=bt.dates; fi0=d.get_loc(bt.PERIODS['full'][0]); fi1=d.get_loc(bt.PERIODS['full'][1])
    red_f=RED[fi0:fi1+1]; sp=spells(red_f)
    after=np.zeros(len(red_f),dtype=bool)
    for s_,e_ in sp: after[e_+1:e_+61]=True
    after&=~red_f
    qqq=bt.rd('QQQ').Close.reindex(d).ffill()
    FW=[]
    for lab,a,b in FALLS:
        a_=pd.Timestamp(a); b_=pd.Timestamp(b)
        if a_<d[fi0] or b_>d[fi1]: continue
        w=qqq.loc[a_:b_]; FW.append((lab,a_,b_,round((w.min()/w.iloc[0]-1)*100,1)))
    def window_stats(lv,ld):
        e=R('full',lv,ld)['equity']; r=e.pct_change().fillna(0).to_numpy()
        out={'red_days_ret':float((np.prod(1+r[red_f])-1)*100),'after_red_ret':float((np.prod(1+r[after])-1)*100)}
        lt_=R('full',lv,ld)['ltrades']; lv_t=R('full',lv,ld)['trades_all']
        for lab,a_,b_,_ in FW:
            w=e.loc[a_:b_]; dd=float((w/w.cummax()-1).min()*100)
            ins=[x for x in lt_ if a_<=pd.Timestamp(x['entry_date'])<=b_]; lred=[x for x in lv_t if a_<=pd.Timestamp(x['entry_date'])<=b_ and LIGHT[x['i']-1]=='RED']
            out[lab]={'ret':float((w.iloc[-1]/w.iloc[0]-1)*100),'max_dd':dd,'leader_trades':len(ins),'leader_exp':float(np.mean([x['ret'] for x in ins])*100) if ins else None,
                      'live_red_trades':len(lred),'live_red_exp':float(np.mean([x['ret'] for x in lred])*100) if lred else None}
        return out
    WS={k:window_stats(*k) for k in [LIVEK]+ALL}
    # best add-on and best standalone by the weaker CAGR/DD of the two periods
    weak=lambda k:min(R(p,*k)['ret_dd'] for p in two)
    best_add=max([k for k in ALL if k[0]],key=weak); best_alone=max([k for k in ALL if not k[0]],key=weak)
    strip=lambda r:{k:v for k,v in r.items() if k not in ('equity','ltrades','trades_all')}
    json.dump({'variants':{f"{nm(*k)}|{p}":strip(R(p,*k)) for k in [LIVEK]+ALL for p in PER},'gate':{nm(*k):GT[k] for k in ALL},'windows':{nm(*k):WS[k] for k in [LIVEK]+ALL},
               'falls':[(l,str(a.date()),str(b.date()),q) for l,a,b,q in FW],'red_spells':len(sp),'red_days':int(red_f.sum()),'spy':BEN,'best_addon':nm(*best_add),'best_alone':nm(*best_alone),
               'leader_trade_list_best_addon':R('full',*best_add)['ltrades']},open(f"{bt.OUT}/leaders.json","w"),indent=1,default=float)
    # ---- markdown
    yn=lambda b:'yes' if b else 'no'
    Lm=["## RED-market leaders setup (13 Dec 2026, backtest only)\n",
        "Review doc \"New setup: RED-market leaders\". Scan only on RED closes: stock/SPY ratio at a 63-day high or down less than a third of SPY's fall since SPY's last 52-week high (or up); "
        "close above a rising 50-day (higher than 10 sessions ago) and within 10% of the 52-week closing high; up-day volume above down-day volume over 20 sessions; no earnings within 5 trading days (SEC 8-K 2.02 dates); "
        "live liquidity and point-in-time members; quality veto (not Avoid, no high-severity flag; the point-in-time scorecard of §backtest/fund_veto.py§, no verdict = no veto) tested on and off. "
        "Entries: (a) low touched the 10- or 20-day (within 1%) on a bounce day with the close above the 20-day; (b) new 52-week closing high on volume >= 1.5x the prior 50-day average. Next open, skipped above signal close +2%. "
        "Exits: initial stop the tighter of 2x ATR(14) and -7.5%; break-even after +5% (also +7%); while RED (and until the light turns GREEN) trail 2x ATR below the highest close or exit on a close below the 20-day; "
        "once GREEN 3x ATR or a close below the 50-day; always exit when the stock/SPY ratio closes at a 20-day low; no profit booking or time stop. Half size, at most 3 leaders, inside the 50% RED cap with the live positions, "
        "sector cap 2, 5% open-risk cap. **Add-on** = live rules + leaders in one EUR 10,000 account; **alone** = leaders only. Same engine loop, costs, ECB conversion, fixed sizing and periods as above. "
        "Run §python backtest/leaders.py§ (after §backtest/edgar_pit.py§); writes results/leaders.json. Backtest only: the live rules, portfolio.yml and the dashboard are unchanged.\n",
        "| period | variant | CAGR % | max DD % | CAGR / DD | expectancy %/trade (all) | trades (leader trades) | leader expectancy % |","|---|---|---|---|---|---|---|---|"]
    for p in PER:
        for k in [LIVEK]+ALL:
            r=R(p,*k); Lm.append(f"| {PN[p]} | {nm(*k)} | {f2(r['cagr'])} | {f2(r['max_dd'])} | {f2(r['ret_dd'])} | {f2(r['expectancy'])} | {r['trades']} ({r['leader_trades']}) | {f2(r['leader_exp'])} |")
        Lm.append(f"| {PN[p]} | SPY buy & hold (EUR) | {f2(BEN[p]['cagr'])} | {f2(BEN[p]['max_dd'])} | {f2(BEN[p]['ret_dd'])} | – | – | – |")
    Lm+=["\n**Adoption gate** (first 7 years AND last 3 years; for leaders alone the setups/week test counts leader signals):\n",
         "| variant | expectancy > 0 | CAGR/DD > SPY | CAGR/DD > live | >= 30 trades | max DD < 15% | >= 3 setups/wk | verdict |","|---|---|---|---|---|---|---|---|"]
    for k in ALL:
        g=GT[k]; Lm.append(f"| {nm(*k)} | {yn(g['expectancy>0'])} | {yn(g['CAGR/DD>SPY'])} | {yn(g['CAGR/DD>live'])} | {yn(g['>=30 trades'])} | {yn(g['maxDD<15%'])} | {yn(g['>=3 setups/wk'])} | **{('passes'+(' (trails SPY)' if not g['CAGR/DD>SPY'] else '')) if g['pass'] else 'fails'}** |")
    show=[LIVEK,best_add,best_alone]
    Lm+=[f"\n**RED windows** (full 10 years: {int(red_f.sum())} RED days in {len(sp)} spells). Equity return % of the whole account on RED days only and on the 60 trading days after each RED spell; then each QQQ fall "
         "(peak to trough in this data): account return % / max DD % in the window, and trades entered in it (leaders; the live rule's trades bought after a RED close = STRONG only) with their average return %. "
         f"Shown: the live rules, the best add-on ({nm(*best_add)}) and the best stand-alone ({nm(*best_alone)}) by the weaker period's CAGR/DD. Under 30 trades = a hint, not proof.\n",
         "| window | live rules | best add-on | best leaders alone |","|---|---|---|---|"]
    Lm.append("| RED days only, return % | "+" | ".join(f2(WS[k]['red_days_ret']) for k in show)+" |")
    Lm.append("| 60 days after each RED spell, return % | "+" | ".join(f2(WS[k]['after_red_ret']) for k in show)+" |")
    for lab,a_,b_,qd in FW:
        cell=lambda k:(f"{f2(WS[k][lab]['ret'])} / {f2(WS[k][lab]['max_dd'])}; "+(f"live RED trades {WS[k][lab]['live_red_trades']} ({f2(WS[k][lab]['live_red_exp'])}%)" if k==LIVEK else f"leader trades {WS[k][lab]['leader_trades']} ({f2(WS[k][lab]['leader_exp'])}%)"))
        Lm.append(f"| {lab} ({a_.date()} to {b_.date()}, QQQ {qd:+.1f}%) | "+" | ".join(cell(k) for k in show)+" |")
    Lm.append("\nThe live RED rule over each period (trades bought after a RED close, STRONG only): "+"; ".join(f"{PN[p]} {R(p,*LIVEK)['live_red_trades']} trades, avg {f2(R(p,*LIVEK)['live_red_exp'])}%" for p in PER)+".")
    Lm.append("\nCaveats: RED spells are few, so leader trade counts are small (see the table: under 30 = hint, not proof); the pullback and volume definitions are this test's reading of the doc's words; the scorecard veto uses Yahoo stand-ins (#37) and "
              "no verdict = no veto; earnings dates are SEC 8-K 2.02 filings (missing for some delisted names); survivorship caveats above apply; 16 variants on one history, so the best row is partly luck.")
    bt.write_section("## RED-market leaders setup","\n".join(Lm).replace('§',chr(96)))
    for p in PER: print(p,{nm(*k)[:60]:(round(R(p,*k)['ret_dd'],2),round(R(p,*k)['expectancy'],2),round(R(p,*k)['max_dd'],1),R(p,*k)['trades'],R(p,*k)['leader_trades'],None if np.isnan(R(p,*k)['leader_exp']) else round(R(p,*k)['leader_exp'],2)) for k in [LIVEK]+ALL})
    print('pass',{nm(*k)[:60]:GT[k]['pass'] for k in ALL}); print('best',nm(*best_add),'|',nm(*best_alone))
    print(json.dumps({nm(*k)[:40]:WS[k] for k in show},default=float)[:3000])
