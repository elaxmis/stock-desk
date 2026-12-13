"""Fundamentals veto on the LIVE rules (review doc fix 8, 13 Dec 2026): "Backtest a veto only: skip setups rated Avoid or with
a high-severity red flag." Backtest only: rules.py and portfolio.yml are not changed. Run after bt_data.py and backtest/edgar_pit.py
(free SEC download into bt_cache/edgar3/): python backtest/fund_veto.py

The veto uses the live Fundamentals scorecard code (scorecard.us_measures, relative, score; RULES.md 16) rebuilt POINT IN TIME on the
first trading day of each month within that day's point-in-time index members, and carried forward:
- SEC facts are cut to filings dated on or before that day (edgar_facts.compact keeps the first-filed value per period, so later
  restatements are not seen early); governance events (8-K 4.02 / 4.01, NT 10-K/Q, 10-K/A) count over the 3 years up to that day.
- Yahoo inputs of the live scorecard have no free history, so: market cap = split-adjusted close x the latest SEC share count;
  debt and cash from the SEC balance sheet; trailing P/E (price / last fiscal-year EPS) for forward P/E; PEG = trailing P/E / EPS
  growth; analyst upside N/A. The sector-relative measures use the point-in-time members.
Primary veto (Manas): verdict Avoid (score under 50, or two high-severity flags) OR at least one high-severity red flag.
Also shown: Avoid only; high-severity flag only; and two optional extras, trailing-12-month operating income < 0 and trailing-12-month
revenue below a year earlier. No verdict (Incomplete, no SEC data) = no veto; how often that happens is reported.
Same engine (backtest.sim with the live entry, exits, ranking, filters and RED mode), data, costs, ECB conversion, fixed EUR 10,000
sizing and periods as the other sections. Nothing here places orders."""
import datetime as dt, gzip, json, os, sys
import numpy as np
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import edgar_facts as E
STALE_DAYS=200

# ---------------------------------------------------------------- point-in-time inputs (pure, tested)
def fc_asof(fc,asof):
    """Compact SEC facts cut to what was filed on or before asof."""
    out={}
    for k,v in (fc or {}).items():
        if k=='bs': out['bs']={c:[r for r in rows if r[2]<=asof] for c,rows in v.items()}
        elif isinstance(v,list): out[k]=[r for r in v if len(r)>=4 and r[3] is not None and r[3]<=asof]
        else: out[k]=v
    return out

def events_asof(ev,asof,years=3):
    if ev is None: return None
    since=(dt.date.fromisoformat(asof)-dt.timedelta(days=365*years)).isoformat()
    return [x for x in ev if since<=x[0]<=asof]

def veto_state(s):
    """Scorecard result -> 'avoid' / 'high_flag' / 'ok' / 'unknown' (no verdict: Incomplete or no data = no veto)."""
    if not s: return 'unknown'
    if s.get('verdict')=='Avoid': return 'avoid'
    if (s.get('high') or 0)>=1: return 'high_flag'
    return 'unknown' if s.get('verdict') in (None,'Incomplete') else 'ok'

def ttm_asof(rows,asof,end_max=None):
    """Trailing-12-month value known on asof (filed <= asof), optionally for periods ending on or before end_max: (end, value) or None."""
    r=[x for x in rows or [] if x[3]<=asof and (end_max is None or x[1]<=end_max)]
    return E.ttm(r) if r else None
def fresh(t,asof): return t is not None and (dt.date.fromisoformat(asof)-dt.date.fromisoformat(t[0])).days<=STALE_DAYS
def pit(fc,asof):
    """Optional extras: {'op','ni','rev','rev_prev'} trailing-12-month values known on asof (None = unknown or stale)."""
    out={'op':None,'ni':None,'rev':None,'rev_prev':None}
    if not fc: return out
    for k,f in (('op','op_income'),('ni','net_income'),('rev','revenue')):
        t=ttm_asof(fc.get(f),asof)
        if fresh(t,asof): out[k]=float(t[1])
        if k=='rev' and out['rev'] is not None:
            prev_end=(dt.date.fromisoformat(t[0])-dt.timedelta(days=358)).isoformat()
            p=ttm_asof(fc.get(f),asof,end_max=prev_end)
            if p is not None and abs((dt.date.fromisoformat(t[0])-dt.date.fromisoformat(p[0])).days-365)<=15 and p[1]>0: out['rev_prev']=float(p[1])
    return out
def vetoes(m):
    return {'op':None if m['op'] is None else m['op']<0,'ni':None if m['ni'] is None else m['ni']<0,
            'rev':None if m['rev'] is None or m['rev_prev'] is None else m['rev']<m['rev_prev']}

def row_inputs(fc_p,asof,adj_close,splits):
    """Point-in-time stand-ins for the Yahoo fields the live scorecard reads: (row, info)."""
    if adj_close is None or not np.isfinite(adj_close): return {'checks':{},'held':[]},{}
    px=adj_close*float(np.prod([v for d,v in (splits or {}).items() if d>asof and v>0] or [1.0]))   # split-adjusted -> as traded then
    sh=[r for r in fc_p.get('shares',[])]; shares=sh[-1][2] if sh else None
    mc=px*shares if shares else None
    b=E.balance(fc_p,asof) or {}; debt,cash=b.get('debt'),b.get('cash')
    eq=E.instant(fc_p.get('equity',[]),asof); eqv=eq[1] if eq else None
    eps=E.annual(fc_p.get('eps',[]),asof); e1=eps[-1][1] if eps else None; e0=eps[-2][1] if len(eps)>=2 else None
    fpe=(px/e1 if e1 and e1>0 else (-1.0 if e1 is not None else None))
    g=(e1/e0-1) if e1 and e0 and e0>0 else None
    row={'mcap':mc,'de':(debt/eqv if debt is not None and eqv and eqv>0 else None),'fpe':fpe,'peg':(fpe/(g*100) if fpe and fpe>0 and g and g>0 else None),
         'upside':None,'checks':{},'held':[]}
    return row,{'totalDebt':debt,'totalCash':cash}

# ---------------------------------------------------------------- runner
if __name__=='__main__':
    from multiprocessing import Pool
    sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
    import backtest as bt, scorecard as SCD
    from backtest import LIVE, PER, PN, f2
    ED=f"{bt.B}/edgar3"; nd,nt=len(bt.dates),len(bt.tick); mem=bt.member.to_numpy()
    FACTS={t:json.load(gzip.open(f"{ED}/{t}.json.gz",'rt')) for t in bt.tick if os.path.exists(f"{ED}/{t}.json.gz")}
    FACTS={t:c for t,c in FACTS.items() if c.get('v')==E.CACHE_V}
    EVS={t:json.load(open(f"{ED}/{t}.events.json")) for t in bt.tick if os.path.exists(f"{ED}/{t}.events.json")}
    SPL=json.load(open(f"{bt.B}/splits.json")) if os.path.exists(f"{bt.B}/splits.json") else {}
    month=bt.dates.to_period('M'); firsts=[i for i in range(nd) if i==0 or month[i]!=month[i-1]]
    ST_CODES={'unknown':0,'ok':1,'avoid':2,'high_flag':3}
    def month_job(i):
        asof=str(bt.dates[i].date()); today=bt.dates[i].date(); rows=[]
        for j in np.flatnonzero(mem[i]):
            t=bt.tick[j]; fc=FACTS.get(t); sec=bt.sector.get(t)
            if not fc: rows.append((j,None,None,sec)); continue
            fp=fc_asof(fc,asof); fin=sec=='Financials'
            px=bt.RAWC[i,j] if np.isfinite(bt.RAWC[i,j]) else bt.CL[i,j]
            row,info=row_inputs(fp,asof,px,SPL.get(t))
            try: m,notes=SCD.us_measures(fp,info,row,events_asof(EVS.get(t),asof),fin,today)
            except Exception as ex: m,notes={},{'_':type(ex).__name__}
            rows.append((j,{'sector':sec,'m':m,'notes':notes,'row':row},fp,sec))
        sc=[x[1] for x in rows if x[1] is not None and x[1]['m']]
        try: SCD.relative(sc)
        except Exception: pass
        out=[]
        for j,x,fp,sec in rows:
            st='unknown'
            if x is not None and x['m']:
                s=SCD.score(x['m'],'US',sec=='Financials',x['notes'],sector=sec); st=veto_state(s)
            v=vetoes(pit(fp,asof)) if fp else {'op':None,'rev':None}
            out.append((j,ST_CODES[st],v['op'],v['rev']))
        return i,out
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool: MON=dict(pool.map(month_job,firsts,chunksize=4))
    STATE=np.zeros((nd,nt),dtype=np.int8); OPV=np.zeros((nd,nt),dtype=np.int8)-1; REV=np.zeros((nd,nt),dtype=np.int8)-1   # -1 unknown
    for n,i in enumerate(firsts):
        nxt=firsts[n+1] if n+1<len(firsts) else nd
        for j,s,o,r in MON[i]:
            STATE[i:nxt,j]=s
            if o is not None: OPV[i:nxt,j]=int(o)
            if r is not None: REV[i:nxt,j]=int(r)
    bt.log(f"scorecard veto: SEC facts {len(FACTS)}/{nt} tickers, events {len(EVS)}/{nt}")
    base=bt.NPX[bt.LIVE_KW['npx']] if bt.LIVE_KW.get('npx') else np.zeros((nd,nt),dtype=bool)
    masks={'avhi':(STATE==2)|(STATE==3),'av':STATE==2,'hi':STATE==3,'op':OPV==1,'rev':REV==1}
    NAMES={'live':'Current live rules','avhi':'Veto: scorecard Avoid or a high-severity red flag (fix 8, primary)','av':'Veto: scorecard Avoid only',
           'hi':'Veto: high-severity red flag only','op':'Extra: TTM operating income < 0','rev':'Extra: TTM revenue down vs a year earlier'}
    for k,m in masks.items(): bt.NPX['v_'+k]=base|m
    def job(a):
        k,per=a; npx=bt.LIVE_KW.get('npx') if k=='live' else 'v_'+k
        r=bt.sim(*LIVE,per,**dict(bt.LIVE_KW,npx=npx)); r.pop('equity',None); r.pop('trade_list',None); return (k,per),r
    two=('in_sample','out_of_sample')
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool: R=dict(pool.map(job,[(k,p) for k in ['live']+list(masks) for p in PER]))
    weak=lambda k:min(R[(k,p)]['ret_dd'] for p in two)
    good=[k for k in masks if all(R[(k,p)]['ret_dd']>R[('live',p)]['ret_dd'] for p in two)]
    comb=good if len(good)>=2 else ['avhi',max([k for k in masks if k not in ('avhi','av','hi')],key=weak)]
    masks['combo']=np.logical_or.reduce([masks[k] for k in comb]); bt.NPX['v_combo']=base|masks['combo']
    NAMES['combo']='Combination: '+' or '.join(NAMES[k].split(': ',1)[1].replace(' (fix 8, primary)','') for k in comb)+('' if len(good)>=2 else ' (primary + the better extra)')
    with Pool(int(os.environ.get('BT_WORKERS','4'))) as pool: R.update(dict(pool.map(job,[('combo',p) for p in PER])))
    BEN={p:bt.bench(p)['SPY'] for p in PER}
    def gate(k):
        g={'expectancy>0':all(R[(k,p)]['expectancy']>0 for p in two),'CAGR/DD>SPY':all(R[(k,p)]['ret_dd']>BEN[p]['ret_dd'] for p in two),
           'CAGR/DD>live':all(R[(k,p)]['ret_dd']>R[('live',p)]['ret_dd'] for p in two),'>=30 trades':all(R[(k,p)]['trades']>=30 for p in two),
           'maxDD<15%':all(R[(k,p)]['max_dd']>-15 for p in two),'>=3 setups/wk':all(R[(k,p)]['actionable_week']>=3 for p in two)}
        g['pass']=bool(g['expectancy>0'] and g['maxDD<15%'] and g['>=30 trades'] and g['>=3 setups/wk'] and (g['CAGR/DD>SPY'] or g['CAGR/DD>live'])); return g
    VK=list(masks); GT={k:gate(k) for k in VK}
    sig=bt.SIG['D']; sp4=np.zeros((nd,nt),dtype=bool)
    for j,t in enumerate(bt.tick):
        for idx,st,en in bt.iv[t]:
            if idx=='SP400': sp4[:,j]|=(bt.dates>=st)&((bt.dates<en) if en else True)
    COV={}
    for p in PER:
        i0=bt.dates.get_loc(bt.PERIODS[p][0]); i1=bt.dates.get_loc(bt.PERIODS[p][1])+1; s=sig[i0:i1]; n=int(s.sum()); s4=s&sp4[i0:i1]; n4=int(s4.sum()); S_=STATE[i0:i1]
        c={'signals':n,'sp400_signals':n4}
        for nm,code in ST_CODES.items(): c[f'{nm}_pct']=(s&(S_==code)).sum()/max(n,1)*100; c[f'{nm}_sp400_pct']=(s4&(S_==code)).sum()/max(n4,1)*100
        for k in VK: c[f'{k}_veto_pct']=(masks[k][i0:i1]&s).sum()/max(n,1)*100
        COV[p]=c
    json.dump({'variants':{f'{k}|{p}':R[(k,p)] for k in ['live']+VK for p in PER},'gate':GT,'combo':comb,'coverage':COV,'spy':BEN},open(f"{bt.OUT}/fund_veto.json","w"),indent=1,default=float)
    L=["## Fundamentals veto on the live rules (13 Dec 2026)\n",
       f"Review doc fix 8 on the live rules (entry D, baseline exits, {bt.LIVE_DESC}): skip a rule-D setup that the Fundamentals scorecard (RULES.md 16) rates Avoid or that has a "
       "high-severity red flag. The live scorecard code is rebuilt point in time on the first trading day of each month within the point-in-time members: SEC facts cut to filings dated "
       "on or before that day (first-filed value per period), governance events over the 3 years before it. Stand-ins for Yahoo inputs with no free history: market cap = close x SEC share count, "
       "debt and cash from the SEC balance sheet, trailing P/E for forward P/E, analyst upside N/A. No verdict (Incomplete or no SEC data) = no veto. The two extras use SEC trailing-12-month figures "
       f"(unknown if the period ended more than {STALE_DAYS} days earlier). Same engine, data, costs, ECB conversion, fixed EUR 10,000 sizing and periods as above. "
       "Run with §python backtest/edgar_pit.py§ (one-time free SEC download) then §python backtest/fund_veto.py§ (writes results/fund_veto.json). Backtest only: the live rules and portfolio.yml are unchanged.\n",
       "| period | variant | CAGR % | max DD % | CAGR / DD | win % | expectancy %/trade | trades | setups vetoed % |","|---|---|---|---|---|---|---|---|---|"]
    for p in PER:
        for k in ['live']+VK:
            r=R[(k,p)]; vp='–' if k=='live' else f"{COV[p][f'{k}_veto_pct']:.1f}"
            L.append(f"| {PN[p]} | {NAMES[k]} | {f2(r['cagr'])} | {f2(r['max_dd'])} | {f2(r['ret_dd'])} | {f2(r['win_rate'],1)} | {f2(r['expectancy'])} | {r['trades']} | {vp} |")
        L.append(f"| {PN[p]} | SPY buy & hold (EUR) | {f2(BEN[p]['cagr'])} | {f2(BEN[p]['max_dd'])} | {f2(BEN[p]['ret_dd'])} | – | – | – | – |")
    yn=lambda b:'yes' if b else 'no'
    L+=["\n**Adoption gate** (first 7 years AND last 3 years): expectancy > 0 after costs; CAGR/DD above SPY's, or failing that above the live rules' "
        f"({f2(R[('live','in_sample')]['ret_dd'])} / {f2(R[('live','out_of_sample')]['ret_dd'])}), and then the dashboard must say it trails SPY; at least 30 trades; max DD under 15%; at least 3 actionable setups a week.\n",
        "| variant | expectancy > 0 | CAGR/DD > SPY | CAGR/DD > live | >= 30 trades | max DD < 15% | verdict |","|---|---|---|---|---|---|---|"]
    for k in VK:
        g=GT[k]; L.append(f"| {NAMES[k]} | {yn(g['expectancy>0'])} | {yn(g['CAGR/DD>SPY'])} | {yn(g['CAGR/DD>live'])} | {yn(g['>=30 trades'])} | {yn(g['maxDD<15%'])} | **{('passes'+(' (trails SPY)' if not g['CAGR/DD>SPY'] else '')) if g['pass'] else 'fails'}** |")
    L+=["\n**Coverage** (share of rule-D setups by scorecard state on the setup day; S&P 400 setups in brackets):\n",
        "| period | setups | Avoid % | high flag (not Avoid) % | rated, no veto % | no verdict (no veto) % |","|---|---|---|---|---|---|"]
    for p in PER:
        c=COV[p]; L.append(f"| {PN[p]} | {c['signals']:,} ({c['sp400_signals']:,}) | {c['avoid_pct']:.1f} ({c['avoid_sp400_pct']:.1f}) | {c['high_flag_pct']:.1f} ({c['high_flag_sp400_pct']:.1f}) | {c['ok_pct']:.1f} ({c['ok_sp400_pct']:.1f}) | {c['unknown_pct']:.1f} ({c['unknown_sp400_pct']:.1f}) |")
    L.append("\nCaveats: tickers without SEC data (mostly delisted names missing from today's SEC ticker map) are never vetoed; the Yahoo stand-ins differ from the live scorecard "
             "(trailing not forward P/E, no analyst upside), so verdicts near a band edge can differ; going-concern and material-weakness flags are off in the live config and stay off; "
             "the survivorship caveats above apply; several variants on the same history, so the best row is partly luck.")
    bt.write_section("## Fundamentals veto on the live rules","\n".join(L).replace('§',chr(96)))
    for p in PER: print(p,{k:(round(R[(k,p)]['ret_dd'],2),round(R[(k,p)]['expectancy'],2),round(R[(k,p)]['max_dd'],1),R[(k,p)]['trades']) for k in ['live']+VK})
    print('combo',comb,{k:GT[k]['pass'] for k in VK}); print(json.dumps({p:{k:round(v,1) for k,v in c.items()} for p,c in COV.items()}))
