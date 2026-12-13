"""Exit and stop fixes on the LIVE rules (review doc fixes 9-11, 13 Dec 2026). Backtest only: rules.py and portfolio.yml are not
changed. Run after bt_data.py: python backtest/exit_fixes.py (writes results/exit_fixes.json and a section of results/backtest.md).
- Fix 9: the stop as a resting (GTC) order: the day's low touching it sells at the stop, or at the open if the stock gapped below it,
  instead of waiting for a close at or below the stop and selling at the next open.
- Fix 10: time stop after 45 or 60 trading days instead of 30 (still only if up less than 5%); and an exit on a close below the
  50-day with NO time stop (armed after the first close above it, as in the coded ATR exit style).
- Fix 11 (the light-based part alone): after the half is booked at +15%, the rest trails k x ATR(14) below the highest close,
  k = 2 under a RED light or with VIX over 25, else 3 (GREEN; YELLOW also 3), instead of 10%; a second version trails from entry.
Same engine (backtest.sim with the live entry, ranking, filters and RED mode), data, costs, ECB conversion, fixed EUR 10,000
sizing and periods as the other sections. Nothing here places orders."""
import json, os, sys
from functools import partial
import numpy as np
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import rules as RL

def trail_k(light,vix):
    """Review doc fix 11: 2x ATR under RED or with VIX over 25, otherwise 3x (GREEN; YELLOW also 3x, the doc names no YELLOW value)."""
    return 2.0 if light=='RED' or (vix is not None and np.isfinite(vix) and vix>25) else 3.0

def update_x(p,close,atr_,rsi14,s20,s50,light,vix,earn_soon,cfg,ma50=False,atr_trail=None):
    """rules.update for the live 'baseline' exit style, plus the optional fixes. With ma50=False and atr_trail=None it is
    identical to rules.update (tested). atr_trail: None (10% trail after the half is booked), 'book' (k x ATR after booking),
    'entry' (k x ATR from entry; the initial stop still applies)."""
    p.days+=1; p.high=max(p.high,close)
    if s50 is not None and np.isfinite(s50) and close>s50: p.armed50=True
    if close>=p.entry*(1+RL.BASE_BE_PCT/100): p.stop=max(p.stop,p.entry)
    if atr_trail is None:
        if p.booked: p.stop=max(p.stop,p.high*(1-RL.BASE_TRAIL_PCT/100))
    elif (atr_trail=='entry' or p.booked) and atr_ is not None and np.isfinite(atr_):
        p.stop=max(p.stop,p.high-trail_k(light,vix)*atr_)
    r=close/p.entry-1
    if close<=p.stop: return [(p.left,'stop' if p.stop<p.entry else ('break-even stop' if p.stop==p.entry else 'trailing stop'))]
    if ma50 and p.armed50 and s50 is not None and np.isfinite(s50) and close<s50: return [(p.left,'close below 50-day')]
    if RL.time_stop_due(p.days,r,cfg): return [(p.left,f'time stop ({cfg.time_stop_days} days, < +{cfg.time_stop_min_gain_pct:g}%)')]
    out=[]
    for lvl,frac,name in RL.profit_levels(p,cfg):
        if name not in p.booked and close>=lvl and p.left-frac>1e-9:
            p.booked.append(name); p.left-=frac; out.append((frac,f'book profit {name}'))
    return out

VAR=[('live','Live rules (time stop 30, close-based stop, 10% trail)',{}),
     ('f9','Fix 9: intraday (GTC) stop',{'intraday':True}),
     ('f10_45','Fix 10: time stop 45 days',{'tstop':45}),
     ('f10_60','Fix 10: time stop 60 days',{'tstop':60}),
     ('f10_50d','Fix 10: exit on a close below the 50-day, no time stop',{'ma50':True,'tstop':10**6}),
     ('f11_book','Fix 11: ATR trail 2x (RED or VIX > 25) / 3x after the half is booked',{'atr_trail':'book'}),
     ('f11_entry','Fix 11: ATR trail 2x (RED or VIX > 25) / 3x from entry',{'atr_trail':'entry'})]
GROUPS=(('f9',),('f10_45','f10_60','f10_50d'),('f11_book','f11_entry'))   # the time-stop and 50-day (no time stop) variants exclude each other

if __name__=='__main__':
    from multiprocessing import Pool
    sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
    import backtest as bt
    from backtest import LIVE, PER, PN, f2
    def run(kw,per):
        kw=dict(kw); ts=kw.pop('tstop',LIVE[3]); intr=kw.pop('intraday',False)
        upd=partial(update_x,**kw) if kw else None
        r=bt.sim(LIVE[0],LIVE[1],LIVE[2],ts,per,keep=True,upd=upd,intraday=intr,**bt.LIVE_KW)
        tl=r.pop('trade_list'); r.pop('equity',None)
        why={}
        for x in tl:
            k=x['why'].split(' (')[0]; why[k]=why.get(k,0)+1
        r['exits']=why; return r
    def job(a): k,kw,per=a; return (k,per),run(kw,per)
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool:
        R=dict(pool.map(job,[(k,kw,p) for k,_,kw in VAR for p in PER]))
        L0=R[('live','in_sample')],R[('live','out_of_sample')]
        weak=lambda k:min(R[(k,'in_sample')]['ret_dd'],R[(k,'out_of_sample')]['ret_dd'])
        pick=[max(g,key=weak) for g in GROUPS]
        good=[k for k in pick if all(R[(k,p)]['ret_dd']>R[('live',p)]['ret_dd'] for p in ('in_sample','out_of_sample'))]
        comb=good if len(good)>=2 else pick   # the fixes that beat live in both periods, else the best of each fix group
        ckw={}
        for k in comb: ckw.update(dict(VAR[[v[0] for v in VAR].index(k)][2]))
        VAR.append(('combo','Combination: '+' + '.join(comb)+('' if comb is good else ' (best of each group; none or one beat live alone)'),ckw))
        R.update(dict(pool.map(job,[('combo',ckw,p) for p in PER])))
    BEN={p:bt.bench(p)['SPY'] for p in PER}
    two=('in_sample','out_of_sample')
    def gate(k):
        g={'expectancy>0':all(R[(k,p)]['expectancy']>0 for p in two),'CAGR/DD>SPY':all(R[(k,p)]['ret_dd']>BEN[p]['ret_dd'] for p in two),
           'CAGR/DD>live':all(R[(k,p)]['ret_dd']>R[('live',p)]['ret_dd'] for p in two) if k!='live' else False,
           '>=30 trades':all(R[(k,p)]['trades']>=30 for p in two),'maxDD<15%':all(R[(k,p)]['max_dd']>-15 for p in two),
           '>=3 setups/wk':all(R[(k,p)]['actionable_week']>=3 for p in two)}
        g['pass']=bool(g['expectancy>0'] and g['maxDD<15%'] and g['>=30 trades'] and g['>=3 setups/wk'] and (g['CAGR/DD>SPY'] or g['CAGR/DD>live']))
        g['trails_spy']=not g['CAGR/DD>SPY']; return g
    GT={k:gate(k) for k,*_ in VAR}
    json.dump({'variants':{f'{k}|{p}':R[(k,p)] for k,*_ in VAR for p in PER},'gate':GT,'combo':comb,'spy':BEN},open(f"{bt.OUT}/exit_fixes.json","w"),indent=1,default=float)
    ex=lambda d:', '.join(f"{k} {v}" for k,v in sorted(d.items(),key=lambda x:-x[1]))
    L=["## Exit and stop fixes on the live rules (13 Dec 2026, re-run to the full review doc)\n",
       f"Review doc fixes 9-11 on the live rules (entry D, baseline exits, {bt.LIVE_DESC}, 3-decimal fractions), same engine, data, costs, ECB conversion, "
       "fixed EUR 10,000 sizing and periods as above. Fix 9: the stop as a resting order (the day's low touching it sells at the stop, or at the open if the stock gapped below it). "
       "Fix 10: time stop at 45 or 60 trading days (still only if up less than 5%); exit on a close below the 50-day once the stock has closed above it, with no time stop. "
       "Fix 11 (light-based part alone, as in the review doc): after the half is booked at +15%, trail the rest k x ATR(14) below the highest close, k = 2 under RED or with VIX over 25, else 3 (GREEN, and YELLOW, which the doc does not name), instead of 10%; also tested trailing from entry. "
       "The combination joins the fixes that beat the live rules on CAGR/DD in both periods (else the best of each group). Run with §python backtest/exit_fixes.py§ (writes results/exit_fixes.json). "
       "Backtest only: the live rules and portfolio.yml are unchanged.\n",
       "| period | variant | CAGR % | max DD % | CAGR / DD | win % | expectancy %/trade | trades | exits |","|---|---|---|---|---|---|---|---|---|"]
    for p in PER:
        for k,nm,_ in VAR:
            r=R[(k,p)]; L.append(f"| {PN[p]} | {nm} | {f2(r['cagr'])} | {f2(r['max_dd'])} | {f2(r['ret_dd'])} | {f2(r['win_rate'],1)} | {f2(r['expectancy'])} | {r['trades']} | {ex(r['exits'])} |")
        L.append(f"| {PN[p]} | SPY buy & hold (EUR) | {f2(BEN[p]['cagr'])} | {f2(BEN[p]['max_dd'])} | {f2(BEN[p]['ret_dd'])} | – | – | – | – |")
    yn=lambda b:'yes' if b else 'no'
    L+=["\n**Adoption gate** (first 7 years AND last 3 years): expectancy > 0 after costs; CAGR/DD above SPY's, or failing that above the live rules' "
        f"({f2(L0[0]['ret_dd'])} / {f2(L0[1]['ret_dd'])} in this run), and then the dashboard must say it trails SPY; at least 30 trades; max DD under 15%; at least 3 actionable setups a week.\n",
        "| variant | expectancy > 0 | CAGR/DD > SPY | CAGR/DD > live | >= 30 trades | max DD < 15% | verdict |","|---|---|---|---|---|---|---|"]
    for k,nm,_ in VAR:
        if k=='live': continue
        g=GT[k]; L.append(f"| {nm} | {yn(g['expectancy>0'])} | {yn(g['CAGR/DD>SPY'])} | {yn(g['CAGR/DD>live'])} | {yn(g['>=30 trades'])} | {yn(g['maxDD<15%'])} | **{('passes'+(' (trails SPY)' if g['trails_spy'] else '')) if g['pass'] else 'fails'}** |")
    L.append("\nCaveats: daily bars only, so fix 9 assumes a stop that is touched fills exactly at the stop (no slippage beyond the cost assumption) and cannot tell whether the "
             "low came before a same-day high; the survivorship caveats above apply; 8 variants on the same history, so the best row is partly luck.")
    bt.write_section("## Exit and stop fixes on the live rules","\n".join(L).replace('§',chr(96)))
    for p in PER: print(p,{k:(round(R[(k,p)]['ret_dd'],2),round(R[(k,p)]['expectancy'],2),round(R[(k,p)]['max_dd'],1),R[(k,p)]['trades']) for k,*_ in VAR})
    print('combo',comb,{k:GT[k]['pass'] for k in GT})
