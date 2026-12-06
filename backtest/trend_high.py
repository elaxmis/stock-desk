"""Trend-filter 52-week-high threshold test (Dec 2026). Run after bt_data.py: python backtest/trend_high.py
Live rules + ranking with the trend condition 'close within X% of the 52-week closing high' at 35% (live), 25%, 50% and off;
the other trend conditions stay. Same data, costs and periods as rank_repeat.py. Writes results/trend_high.json and a
section of results/backtest.md. Nothing here places orders."""
import json, os, sys
from multiprocessing import Pool
import numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import backtest as bt, rules as RL, rank_repeat as rr
LIVE=('D','baseline',7.0,30); PER=('in_sample','out_of_sample','full'); PN=rr.PN; f2=rr.f2
RD='**Reading:** removing the condition adds only about 1-2 stocks a day to the trend filter (the 200-day and 6-month-return conditions already exclude most stocks far below their high), but those few change which setups get the capital. 25% lifted the first 7 years slightly but lowered the last 3 years and the full 10 years; 50% and removed (identical in practice) lowered the first 7 years and the full 10 years. Deep-discount setups (20%+ below the high) did well in the first 7 years but lost money in the last 3 years on few trades, so the edge is not stable. 35% stays.'
VAR=[('35','Live: within 35% of the 52-week high',35.0),('25','Within 25%',25.0),('50','Within 50%',50.0),('off','Condition removed',None)]
D0=bt.SIG['D'].copy()
def hmask(x): return np.ones_like(bt.D_NOHI) if x is None else (bt.RAWC>=(1-x/100)*bt.HI52)&np.isfinite(bt.HI52)
def set_threshold(x):
    """Rebuild rule D and every ranking input that depends on it (repeat counts, score) for threshold x."""
    sg=bt.D_NOHI&hmask(x); bt.SIG['D']=sg; RT=np.zeros_like(bt.REP_T); RW=np.zeros_like(bt.REP_W)
    for j in range(sg.shape[1]):
        s=sg[:,j]
        if not s.any(): continue
        res,wk=RL.setup_outcomes(s,bt.OP[:,j],bt.HA_[:,j],bt.LA_[:,j],bt.HI20[:,j],bt.A['atr'][:,j],bt.RCFG)
        for t in np.flatnonzero(s): RT[t,j],RW[t,j],_=RL.repeat_stats(s,res,wk,t,bt.RCFG)
    rate=np.where(RT>0,RW/np.maximum(RT,1),0.0)
    bt.REP_T,bt.REP_W=RT,RW; bt.SCORE=np.where(bt.STRONGA,100.0,0.0)+40*np.minimum(RW,3)/3+20*rate+30*bt._fac/100+10*bt._room/0.15
def job(per):
    r=bt.sim(*LIVE,per,red='funds_strong',order='rank'); r.pop('equity',None); r.pop('trade_list',None); return per,r
BK=((0,10,'0-10%'),(10,20,'10-20%'),(20,35,'20-35%'),(35,1e9,'35%+'))
def cand(per):
    """Every rule-D setup without the 52-week-high condition and without an earnings block, traded alone with the live exits."""
    i0=bt.dates.get_loc(bt.PERIODS[per][0]); i1=bt.dates.get_loc(bt.PERIODS[per][1]); out=[]
    for t in range(i0,i1):
        for j in np.where(bt.D_NOHI[t]&~bt.earn_soon[t])[0]:
            r=rr.standalone(t,j)
            if r is not None and np.isfinite(bt.HI52[t,j]): out.append(((1-bt.RAWC[t,j]/bt.HI52[t,j])*100,r))
    return per,out
if __name__=='__main__':
    M={}; T={}
    for k,nm,x in VAR:
        set_threshold(x)
        if k=='35': assert (bt.SIG['D']==D0).all(), 'the 35% rebuild must reproduce the live rule D'
        tm=bt.TREND_NOHI&hmask(x)
        with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool: M[k]=dict(pool.map(job,PER))
        for p in PER:
            i0=bt.dates.get_loc(bt.PERIODS[p][0]); i1=bt.dates.get_loc(bt.PERIODS[p][1])
            T.setdefault(k,{})[p]=float(tm[i0:i1+1].sum(1).mean())
        print(k,{p:round(M[k][p]['ret_dd'],3) for p in PER},flush=True)
    with Pool(3) as pool: CR=dict(pool.map(cand,PER))
    B={p:{nm:(lambda a:{'n':len(a),'avg_ret_pct':float(np.mean(a)*100) if a else None,'win_pct':float(np.mean(np.array(a)>0)*100) if a else None})([r for d,r in CR[p] if lo<=d<hi]) for lo,hi,nm in BK} for p in PER}
    base=M['35']; ok=[k for k,_,_ in VAR[1:] if all(M[k][p]['ret_dd']>=base[p]['ret_dd'] for p in ('in_sample','out_of_sample'))]
    pick=max(ok,key=lambda k:M[k]['full']['ret_dd']) if ok else '35'
    json.dump({'variants':M,'trend_pass_per_day':T,'buckets':B,'qualify':ok,'live':pick},open(f"{bt.OUT}/trend_high.json","w"),indent=1,default=float)
    L=["## Trend filter: the 'within 35% of the 52-week high' condition (6 Dec 2026)\n",
       "Live rules + ranking (entry D, baseline exits, RED = STRONG only within the 50% cap, 3-decimal fractions), same data, costs and periods as above, "
       "with the trend condition 'close within X% of the 52-week closing high' at 35% (live), 25%, 50% or removed. The other trend conditions stay "
       "(above the 200-day, 50-day above the 200-day, 6-month return in the top half). Repeat counts and ranking scores are rebuilt for each variant. "
       "Run with `python backtest/trend_high.py` (writes results/trend_high.json). Trend pass/day = average number of liquid index members passing the trend filter each day.\n",
       "| period | variant | CAGR % | max DD % | CAGR / DD | win % | expectancy %/trade | trades/month | setups/week | trend pass/day |","|---|---|---|---|---|---|---|---|---|---|"]
    for p in PER:
        for k,nm,_ in VAR:
            r=M[k][p]; L.append(f"| {PN[p]} | {nm} | {f2(r['cagr'])} | {f2(r['max_dd'])} | {f2(r['ret_dd'])} | {f2(r['win_rate'],1)} | {f2(r['expectancy'])} | {f2(r['trades_per_month'])} | {f2(r['actionable_week'],1)} | {T[k][p]:.0f} ({T[k][p]-T['35'][p]:+.0f}) |")
    L+=["\nEvery rule-D setup with the 52-week-high condition removed and no earnings block, each traded alone with the live exits (next open in, USD return after costs), by how far the close was below the 52-week closing high (average % per trade, win %, n):\n",
        "| period | "+" | ".join(nm for *_,nm in BK)+" |","|---"*(len(BK)+1)+"|"]
    for p in PER: L.append(f"| {PN[p]} | "+" | ".join(f"{f2(B[p][nm]['avg_ret_pct'])} ({f2(B[p][nm]['win_pct'],0)}% win, {B[p][nm]['n']})" for *_,nm in BK)+" |")
    L.append(f"\n**Adoption rule:** a threshold replaces 35% only if it does not lower CAGR/DD in BOTH the first 7 years and the last 3 years. "
             f"Qualifying: {', '.join(dict((k,n) for k,n,_ in VAR)[k] for k in ok) if ok else 'none'}. **Live: {'within %g%%'%dict((k,x) for k,_,x in VAR)[pick] if dict((k,x) for k,_,x in VAR)[pick] is not None else 'condition removed'}.**\n")
    L.append(RD)
    md="\n".join(L)+"\n"; f=f"{bt.OUT}/backtest.md"; old=open(f).read(); tag="## Trend filter: the 'within 35% of the 52-week high' condition"
    old=old[:old.index(tag)].rstrip()+"\n" if tag in old else old.rstrip()+"\n"
    open(f,"w").write(old+"\n"+md); print('qualify',ok,'live',pick)
