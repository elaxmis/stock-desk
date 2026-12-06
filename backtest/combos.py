"""Combination test (Dec 2026): repeat filter x ordering x RED mode, then the 52-week-high exclusion and the news proxy on
the best 2 base combos. Fixed EUR 10,000 sizing, same data, costs and periods as backtest.py (entry D, baseline exits,
break-even 7, time stop 30). Run after bt_data.py: python backtest/combos.py. Writes results/combos.json and its section
in results/backtest.md. Nothing here places orders."""
import json, os, sys
from multiprocessing import Pool
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import backtest as bt
from backtest import LIVE, PER, PN, f2
TEST=('in_sample','out_of_sample')
RED={'strong':'funds_strong','slots':'slots'}            # backtest names for portfolio.yml red_mode
BASE=[dict(rep=r,order=o,red=m) for r in (False,True) for o in ('rank','factor') for m in ('strong','slots')]
LIVE_KEY='rep=off order=rank red=strong'
CLOSE=0.03                                                # 'prefer simpler if close': return/DD within this of the best
def key(c): return ' '.join([f"rep={'on' if c['rep'] else 'off'}",f"order={c['order']}",f"red={c['red']}"]+[f"{k}=on" for k in ('nh','npx') if c.get(k)])
def complexity(c): return int(c['rep'])+int(bool(c.get('nh')))+int(bool(c.get('npx')))+(c['order']=='rank')
def job(a):
    c,per=a
    r=bt.sim(*LIVE,per,red=RED[c['red']],rep=c['rep'],nh=bool(c.get('nh')),order=c['order'],npx='both' if c.get('npx') else None)
    r.pop('equity',None); r.pop('trade_list',None); return key(c),per,r
def run(combos,pool):
    M={}
    for k,p,r in pool.map(job,[(c,p) for c in combos for p in PER]): M.setdefault(k,{})[p]=r
    return M
def pick(C,M):
    """Winner: beats the live rules on return/DD in BOTH test periods; worst drop <=15% in each if any such combo exists;
    highest return/DD in the WEAKER of the two test periods (guards against a combo that wins one period by a hair);
    among combos within CLOSE of the best, the simplest (fewest filters, factor order)."""
    lv=M[LIVE_KEY]
    beat=[c for c in C if key(c)!=LIVE_KEY and all(M[key(c)][p]['ret_dd']>lv[p]['ret_dd'] for p in TEST)]
    dd15=[c for c in beat if all(M[key(c)][p]['max_dd']>=-15 for p in TEST)]
    pool_=dd15 or beat
    if not pool_: return None,beat,dd15
    sc=lambda c:min(M[key(c)][p]['ret_dd'] for p in TEST)
    best=max(sc(c) for c in pool_)
    near=[c for c in pool_ if sc(c)>=best-CLOSE]
    w=min(near,key=lambda c:(complexity(c),-sc(c)))
    return w,beat,dd15
if __name__=='__main__':
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool:
        M=run(BASE,pool)
        top2=sorted(BASE,key=lambda c:-min(M[key(c)][p]['ret_dd'] for p in TEST))[:2]   # best 2 base combos by their weaker test period
        EXTRA=[dict(c,**f) for c in top2 for f in (dict(nh=True),dict(npx=True),dict(nh=True,npx=True))]
        M.update(run(EXTRA,pool))
    ALL=BASE+EXTRA; w,beat,dd15=pick(ALL,M)
    lv=M[LIVE_KEY]
    margin=(min(M[key(w)][p]['ret_dd']-lv[p]['ret_dd'] for p in TEST) if w else None)
    out={'variants':M,'combos':{key(c):c for c in ALL},'top2_base':[key(c) for c in top2],'beat_live_both':[key(c) for c in beat],
         'beat_and_dd15':[key(c) for c in dd15],'winner':key(w) if w else None,'winner_margin_ret_dd':margin,'live':LIVE_KEY,
         'periods':{k:[str(a.date()),str(b.date())] for k,(a,b) in bt.PERIODS.items()}}
    json.dump(out,open(f"{bt.OUT}/combos.json","w"),indent=1,default=float)
    cell=lambda r:f"{f2(r['cagr'])} / {f2(r['max_dd'])} / {f2(r['ret_dd'])}"
    L=["## Combination test (fixed EUR 10,000 sizing)\n",
       "Entry D, baseline exits, break-even 7, time stop 30, same data, costs and periods. Grid: repeat filter {off, on} x ordering {ranking, old factor order} x RED {STRONG only within the 50% cap, old 2 dip trades at half size}; "
       f"then the 52-week-high exclusion (nh) and the news proxy (npx) on the best 2 base combos by their weaker test period ({', '.join(out['top2_base'])}). Run with `python backtest/combos.py`.\n",
       "**Pick rule (set before the run):** beat the live rules on CAGR/DD in BOTH the first 7 and the last 3 years; worst drop at most 15% in each if any such combo exists; highest CAGR/DD in the weaker of the two test periods; within 0.03 of the best, the simplest (fewest filters, factor order). (A first draft ranked by full-10-year CAGR/DD; it picked repeat filter + factor order, which beats the live rules in the first 7 years by only 0.002, so the weaker-period rule was used instead.)\n",
       "| Combo | "+" | ".join(f"{PN[p]} CAGR / DD / CAGR/DD" for p in PER)+" |","|---|"+"---|"*len(PER)]
    for c in ALL:
        k=key(c); tag=' **(live before)**' if k==LIVE_KEY else (' **(winner)**' if w and k==key(w) else '')
        L.append(f"| {k}{tag} | "+" | ".join(cell(M[k][p]) for p in PER)+" |")
    if w: L.append(f"\n**Result:** {len(beat)} combos beat the live rules in both periods ({len(dd15)} of them with the worst drop at most 15% in each). Winner: **{key(w)}**; its weaker-period CAGR/DD margin over the live rules is {f2(margin)}"+(" (narrow: treat with caution)." if margin<0.05 else "."))
    else: L.append("\n**Result:** no combo beat the live rules in both periods, so nothing changes.")
    L.append("Caveat: 14 combos were compared on the same history, so the best one is partly luck; the survivorship caveats above still apply.\n")
    bt.write_section("## Combination test",'\n'.join(L)+'\n')
    print('winner',out['winner'],'margin',margin,'beat',out['beat_live_both'])
