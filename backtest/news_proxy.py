"""News-proxy test (Dec 2026). Free historical headlines are not available, so the news check itself cannot be backtested;
this tests a free price/volume stand-in for news-driven drops instead: skip a setup if, in the 5 sessions before the signal,
a day opened more than 5% below the prior close (gap down) or closed down on more than 3x its 50-day average volume.
Run after bt_data.py: python backtest/news_proxy.py. Same data, costs, periods and live rules as rank_repeat.py.
Writes results/news_proxy.json and a section of results/backtest.md. Nothing here places orders."""
import json, os, sys
from multiprocessing import Pool
import numpy as np
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import backtest as bt
LIVE=('D','baseline',7.0,30)
VAR=[('live','Current live rules (ranking order)',None),('both','Live + skip news-like drops (gap >5% or 3x volume)','both'),
     ('gap','Live + skip gap-down >5% only','gap'),('vol','Live + skip 3x-volume down day only','vol')]
PER=('in_sample','out_of_sample','full'); PN={'in_sample':'First 7 years','out_of_sample':'Last 3 years','full':'Full 10 years'}
def job(a):
    k,per=a; npx=dict((v[0],v[2]) for v in VAR)[k]
    r=bt.sim(*LIVE,per,red='funds_strong',order='rank',npx=npx); r.pop('equity',None); r.pop('trade_list',None)
    return k,per,r
f2=lambda v,d=2: '–' if v is None or (isinstance(v,float) and np.isnan(v)) else f"{v:.{d}f}"
if __name__=='__main__':
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool: res=pool.map(job,[(k,p) for k,_,_ in VAR for p in PER])
    M={}
    for k,p,r in res: M.setdefault(k,{})[p]=r
    base=M['live']; adopt={}
    for k in ('both','gap','vol'):
        ok=all(M[k][p]['cagr']>=base[p]['cagr'] and M[k][p]['ret_dd']>=base[p]['ret_dd'] for p in ('in_sample','out_of_sample'))
        adopt[k]={'on':bool(ok)}
    json.dump({'variants':M,'adopt':adopt,'periods':{k:[str(a.date()),str(b.date())] for k,(a,b) in bt.PERIODS.items()}},open(f"{bt.OUT}/news_proxy.json","w"),indent=1,default=float)
    L=["## News check and the news proxy (6 Dec 2026)\n",
       "**The live news check (RULES.md 4.3) is not backtested:** free historical headlines with reliable timestamps are not available, and making some up would be fake. "
       "It is a judgement rule: material bad news in the last 3 trading days blocks a setup, mildly negative news costs 30 ranking points, clearly positive news adds 10.\n",
       "**News proxy (tested instead):** a news-driven drop usually shows in the prices, so this skips a setup if, in the 5 sessions before the signal, a day opened more than 5% below the prior close or closed down on more than 3x its 50-day average volume. "
       "Same data, costs, periods and live rules as the ranking test above (entry D, baseline exits, ranking order, RED = STRONG only within the 50% cap). Run with `python backtest/news_proxy.py`.\n",
       "| period | variant | CAGR % | max DD % | CAGR / DD | win % | expectancy %/trade | trades/month | setups/week |","|---|---|---|---|---|---|---|---|---|"]
    for p in PER:
        for k,nm,_ in VAR:
            r=M[k][p]; L.append(f"| {PN[p]} | {nm} | {f2(r['cagr'])} | {f2(r['max_dd'])} | {f2(r['ret_dd'])} | {f2(r['win_rate'],1)} | {f2(r['expectancy'])} | {f2(r['trades_per_month'])} | {f2(r['actionable_week'],1)} |")
    L.append("\n**Adoption rule:** the proxy goes live only if it lowers neither CAGR nor CAGR/DD in BOTH the first 7 years and the last 3 years.\n")
    for k,nm,_ in VAR[1:]:
        L.append(f"- **{nm}: {'ON' if adopt[k]['on'] else 'OFF'}.** CAGR first 7 years {f2(M[k]['in_sample']['cagr'])} vs {f2(base['in_sample']['cagr'])}, last 3 years {f2(M[k]['out_of_sample']['cagr'])} vs {f2(base['out_of_sample']['cagr'])}; CAGR/DD {f2(M[k]['in_sample']['ret_dd'])} vs {f2(base['in_sample']['ret_dd'])} and {f2(M[k]['out_of_sample']['ret_dd'])} vs {f2(base['out_of_sample']['ret_dd'])}.")
    nf=int((bt.SIG['D']&bt.NPX['both']).sum()); nt=int(bt.SIG['D'].sum())
    L.append(f"\n**Reading:** {nf:,} of {nt:,} rule-D signals over the whole history ({nf/nt*100:.1f}%) had such a drop. Skipping them lowered return and return/drawdown in every period, so these dips were not traps on average for these rules; the proxy stays off. The news check itself stays on as a judgement rule.")
    md="\n".join(L)+"\n"; f=f"{bt.OUT}/backtest.md"; old=open(f).read(); tag="## News check and the news proxy"
    old=old[:old.index(tag)].rstrip()+"\n" if tag in old else old.rstrip()+"\n"
    open(f,"w").write(old+"\n"+md); print('adopt:',adopt)
