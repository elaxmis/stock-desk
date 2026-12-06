"""REPEAT filter, 52-week-high exclusion and ranking test (Dec 2026). Run after bt_data.py: python backtest/rank_repeat.py
Same data, costs and periods as backtest.py. Writes results/rank_repeat.json and the markdown section that is appended
to results/backtest.md. Nothing here places orders."""
import json, os, sys
from multiprocessing import Pool
import numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import backtest as bt, rules as RL
from backtest import LIVE, PER, PN, f2
import yaml
LCFG=RL.Cfg.from_yaml(yaml.safe_load(open(f"{bt.ROOT}/portfolio.yml")))   # live settings, for the report text only
VAR=[('live_factor','Factor order, no filters (pre-ranking rules)',dict(order='factor')),
     ('live','Ranking, no filters (live until the 6 Dec combination test)',dict(order='rank')),
     ('rep','Live + ranking + repeat filter',dict(order='rank',rep=True)),
     ('rep_nh','Live + ranking + repeat + 52-week-high exclusion',dict(order='rank',rep=True,nh=True)),
     ('nh','Live + ranking + 52-week-high exclusion only',dict(order='rank',nh=True))]
def job(a):
    k,per=a; kw=dict(VAR[[v[0] for v in VAR].index(k)][2])
    r=bt.sim(*LIVE,per,keep=True,red=bt.LIVE_KW['red'],**kw); tl=r.pop('trade_list'); r.pop('equity')
    r['by_rank']=bucket([(x['rank'],x['ret']) for x in tl if x.get('rank')])
    return k,per,r
BUCKETS=((1,1,'#1'),(2,3,'#2-3'),(4,5,'#4-5'),(6,10,'#6-10'),(11,10**6,'#11+'))
def bucket(pairs):
    out={}
    for lo,hi,nm in BUCKETS:
        r=np.array([x for k,x in pairs if lo<=k<=hi])
        out[nm]={'n':int(len(r)),'avg_ret_pct':float(r.mean()*100) if len(r) else None,'win_pct':float((r>0).mean()*100) if len(r) else None}
    return out
CF=RL.Cfg(entry=LIVE[0],exit_style=LIVE[1],breakeven_pct=LIVE[2],time_stop_days=LIVE[3])
K2=((1-bt.COST)*(1-bt.FXC))**2
def standalone(t,j):
    """One setup traded alone with the live exits: buy the next open, sell at the open after each exit signal (USD return, costs included)."""
    n=len(bt.dates)
    if t+1>=n or not np.isfinite(bt.OP[t+1,j]): return None
    e=bt.OP[t+1,j]; st=RL.entry_stop(e,None,CF); P=RL.Position(entry=e,init_stop=st,stop=st,high=e); got=0.0
    for k in range(t+1,n):
        c=bt.RAWC[k,j]
        if not np.isfinite(c): continue
        acts=RL.update(P,c,bt.A['atr'][k,j],bt.A['rsi14'][k,j],bt.A['s20'][k,j],bt.A['s50'][k,j],bt.LIGHT[k],bt.VIX[k],bt.earn_soon[k,j],CF)
        px=bt.OP[k+1,j] if k+1<n and np.isfinite(bt.OP[k+1,j]) else c
        for f,why in acts:
            if why.startswith('book'): got+=f*px
            else: return (got+P.left*px)/e*K2-1
    return (got+P.left*bt.CL[n-1,j])/e*K2-1
def cand_rows(per):
    i0=bt.dates.get_loc(bt.PERIODS[per][0]); i1=bt.dates.get_loc(bt.PERIODS[per][1]); rows=[]
    for t in range(i0,i1):
        ix=np.where(bt.SIG['D'][t]&~bt.earn_soon[t])[0]
        if not len(ix): continue
        rs=ix[np.argsort(-bt.SCORE[t,ix],kind='stable')]; rf=ix[np.argsort(-np.nan_to_num(bt.A['factor'][t,ix],nan=-1),kind='stable')]
        rk={j:i+1 for i,j in enumerate(rs)}; fk={j:i+1 for i,j in enumerate(rf)}
        for j in ix:
            r=standalone(t,j)
            if r is not None: rows.append((rk[j],fk[j],r,bool(bt.STRONGA[t,j]),int(bt.REP_W[t,j]),bool(bt.NEARHI[t,j])))
    return per,rows
def grp(rows,key,names):
    out={}
    for nm,f in names:
        x=[q[2] for q in rows if f(q)]
        out[nm]={'n':len(x),'avg_ret_pct':float(np.mean(x)*100) if x else None,'win_pct':float(np.mean(np.array(x)>0)*100) if x else None}
    return out
def markdown(M,C,adopt):
    L=["## REPEAT filter, 52-week-high exclusion and ranking (6 Dec 2026)\n",
       "Same combo, data, costs and periods as above (entry D, baseline exits, break-even +7%, 30-day time stop, RED = STRONG only within the 50% cap, 3-decimal fractions). "
       "Run with `python backtest/rank_repeat.py` (writes results/rank_repeat.json). The first row reproduces the published live numbers.\n",
       "- **Repeat filter:** rule D must have fired at least 2 times in the previous 126 trading days (today excluded), counted setups at least 10 trading days apart, and each counted setup must have WORKED: after entry at the next open the High reached +5% or the prior 20-day closing high before the Low touched the stop (the tighter of 2x ATR and -7.5%; a day touching both counts as stopped).",
       "- **52-week-high exclusion:** skip setups closing within 3% of the 52-week closing high.",
       f"- **Ranking score:** {RL.RANK_FORMULA} Capital is allocated in rank order.",
       "- Setups/week = raw rule hits among liquid index members that pass the variant's filters and have no earnings block (before ranking and caps).\n"]
    H="| variant | CAGR % | max DD % | CAGR / DD | win % | expectancy %/trade | trades/month | setups/week |\n|---|---|---|---|---|---|---|---|"
    for p in PER:
        L+=[f"**{PN[p]}** ({bt.PERIODS[p][0].date()} to {bt.PERIODS[p][1].date()})\n",H]
        for k,nm,_ in VAR:
            r=M[k][p]; L.append(f"| {nm} | {f2(r['cagr'])} | {f2(r['max_dd'])} | {f2(r['ret_dd'])} | {f2(r['win_rate'],1)} | {f2(r['expectancy'])} | {f2(r['trades_per_month'])} | {f2(r['actionable_week'],1)} |")
        L.append("")
    L+=["### Does a higher rank do better?\n","Trades actually taken by the live rules + ranking, by the rank the setup had that day (average return per trade, %, n trades):\n",
        "| period | "+" | ".join(nm for *_,nm in BUCKETS)+" |","|---"*(len(BUCKETS)+1)+"|"]
    for p in PER:
        b=M['live'][p]['by_rank']; L.append(f"| {PN[p]} | "+" | ".join(f"{f2(b[nm]['avg_ret_pct'])} ({b[nm]['n']})" for *_,nm in BUCKETS)+" |")
    L+=["\nEvery rule-D setup without an earnings block, each traded alone with the live exits (next open in, USD return after costs), by its rank that day (average %, n):\n",
        "| period | order | "+" | ".join(nm for *_,nm in BUCKETS)+" |","|---|---"+"|---"*len(BUCKETS)+"|"]
    for p in PER:
        for kk,nm in (('by_score_rank','ranking score'),('by_factor_rank','factor score (old order)')):
            b=C[p][kk]; L.append(f"| {PN[p]} | {nm} | "+" | ".join(f"{f2(b[x]['avg_ret_pct'])} ({b[x]['n']})" for *_,x in BUCKETS)+" |")
    L+=["\nSame standalone setups split by one ingredient (average %, n):\n","| period | STRONG | not STRONG | 0 earlier setups worked | 1 worked | 2+ worked (passes repeat) | within 3% of 52-wk high | further below |","|---|---|---|---|---|---|---|---|"]
    for p in PER:
        c=C[p]; g=lambda d,k: f"{f2(d[k]['avg_ret_pct'])} ({d[k]['n']})"
        L.append(f"| {PN[p]} | {g(c['strong'],'yes')} | {g(c['strong'],'no')} | {g(c['repeats_worked'],'0')} | {g(c['repeats_worked'],'1')} | {g(c['repeats_worked'],'2+')} | {g(c['near_high'],'within 3%')} | {g(c['near_high'],'further below')} |")
    L+=["\n**Adoption rule:** a filter qualifies to go live (the owner decides) only if, versus the live rules (with the ranking, which is always adopted), it does not lower CAGR/DD in BOTH periods and still gives at least ~3 setups a week.\n"]
    for k,nm in (('rep','Repeat filter'),('rep_nh','Repeat + 52-week-high exclusion'),('nh','52-week-high exclusion')):
        a=adopt[k]; L.append(f"- **{nm}: {'qualifies' if a['on'] else 'does not qualify'}.** CAGR/DD first 7 years {f2(M[k]['in_sample']['ret_dd'])} vs {f2(M['live']['in_sample']['ret_dd'])}, last 3 years {f2(M[k]['out_of_sample']['ret_dd'])} vs {f2(M['live']['out_of_sample']['ret_dd'])}; setups/week {f2(M[k]['out_of_sample']['actionable_week'],1)}.")
    lv,lf=M['live'],M['live_factor']; cf=C['full']; g=lambda k:f2(cf['repeats_worked'][k]['avg_ret_pct'])
    rr=lambda m:", ".join(f"{PN[p].lower()} {f2(m[p]['ret_dd'])}" for p in PER)
    L.append(f"\n**Reading (fixed EUR 10,000 sizing):** CAGR/DD with the ranking: {rr(lv)}; with the old factor order: {rr(lf)}. "
             f"The rank buckets are not cleanly monotonic, so treat the order as a tie-breaker, not an edge. Standalone, setups whose earlier dips had worked 2+ times "
             f"averaged {g('2+')}% per trade over 10 years vs {g('0')}% for first-time dips, even where the filter helps the portfolio (it changes which setups get the capital). "
             f"Filters are switched in portfolio.yml by the owner; live now: repeat filter {'on' if LCFG.repeat_filter else 'off'}, 52-week-high exclusion {'on' if LCFG.near_high_exclude else 'off'}. Survivorship caveats above still apply.\n")
    return "\n".join(L)
if __name__=='__main__':
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool:
        res=pool.map(job,[(k,p) for k,_,_ in VAR for p in PER])
        cr=dict(pool.map(cand_rows,PER))
    M={}
    for k,p,r in res: M.setdefault(k,{})[p]=r
    C={}
    for p,rows in cr.items():
        C[p]={'by_score_rank':bucket([(q[0],q[2]) for q in rows]),'by_factor_rank':bucket([(q[1],q[2]) for q in rows]),
              'strong':grp(rows,3,(('yes',lambda q:q[3]),('no',lambda q:not q[3]))),
              'repeats_worked':grp(rows,4,(('0',lambda q:q[4]==0),('1',lambda q:q[4]==1),('2+',lambda q:q[4]>=2))),
              'near_high':grp(rows,5,(('within 3%',lambda q:q[5]),('further below',lambda q:not q[5]))),'n':len(rows)}
    base=M['live']; adopt={}
    for k in ('rep','rep_nh','nh'):
        ok=all(M[k][p]['ret_dd']>=base[p]['ret_dd'] for p in ('in_sample','out_of_sample')) and min(M[k][p]['actionable_week'] for p in ('in_sample','out_of_sample'))>=3
        adopt[k]={'on':bool(ok)}
    json.dump({'variants':M,'candidates':C,'adopt':adopt,'formula':RL.RANK_FORMULA,'periods':{k:[str(a.date()),str(b.date())] for k,(a,b) in bt.PERIODS.items()}},open(f"{bt.OUT}/rank_repeat.json","w"),indent=1,default=float)
    bt.write_section("## REPEAT filter, 52-week-high exclusion and ranking",markdown(M,C,adopt))
    print('saved results/rank_repeat.json and the section in results/backtest.md; adopt:',adopt)
