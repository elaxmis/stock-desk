"""India backtest: the live US rules, unchanged, on the India universe (RULES.md 10). Run after backtest/bt_data_in.py:
    python backtest/india_bt.py
Main run: the universe in portfolio.yml (india.indices: the Nifty 500 set). Comparison run: the first 250-stock version
(Nifty 50 + Next 50 + Midcap 150), as a subprocess with BT_IN_INDICES. Same simulator, costs and calendar periods as
backtest.py (first 7 years / last 3 years / full 10 years), fixed EUR 10,000 converted to INR at the ECB rate, whole
shares, Nifty 50 light. Writes results/india_backtest.json and the 'India market' section of results/backtest.md.
India stays WATCH ONLY whatever the result (owner, 8 Dec 2026); beating the US in both periods is only reported.
Nothing here places orders."""
import json, os, subprocess, sys
os.environ['BT_MARKET']='IN'
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import backtest as BT
import india as INM
PER=BT.PER; PN=BT.PN; f2=BT.f2; KEYS=('cagr','max_dd','ret_dd','trades','win_rate','expectancy')
def live(p): return BT.sim('D','baseline',7.0,30,p,**BT.LIVE_KW)
def slim(r): return {k:r[k] for k in r if k not in ('equity','trade_list')}
def us_live():
    """The published US live-rule numbers (combos.json: rep=on order=rank red=strong), for the side-by-side table."""
    try:
        v=json.load(open(f"{BT.OUT}/combos.json"))['variants']['rep=on order=rank red=strong']
        return {p:v[p] for p in PER}
    except Exception: return None
def beats_us(r,us):
    """True only if India's CAGR/DD is above the US live rules' in BOTH test periods (reported; India stays watch only)."""
    return bool(us) and all(r[p]['ret_dd']>us[p]['ret_dd'] for p in ('in_sample','out_of_sample'))
def row(p,what,r):
    return f"| | {what} | {f2(r.get('cagr'))} | {f2(r.get('max_dd'))} | {f2(r.get('ret_dd'))} | {r.get('trades','–')} | {f2(r.get('win_rate'),1)} | {f2(r.get('expectancy'))} |"
if __name__=='__main__':
    if '--json' in sys.argv:   # comparison subprocess
        print('JSON'+json.dumps({'n':len(BT.tick),'live':{p:slim(live(p)) for p in PER}},default=float)); raise SystemExit
    R={p:slim(live(p)) for p in PER}; BEN={p:BT.bench(p) for p in PER}; US=us_live()
    env=dict(os.environ,BT_IN_INDICES=','.join(INM.LARGEMID_INDICES))
    o=subprocess.run([sys.executable,os.path.abspath(__file__),'--json'],env=env,capture_output=True,text=True,check=True).stdout
    LM=json.loads(o[o.rindex('JSON')+4:])
    beat=beats_us(R,US); n=len(BT.tick)
    out={'periods':{k:[str(a.date()),str(b.date())] for k,(a,b) in BT.PERIODS.items()},'universe':INM.describe(INM.DEFAULT_INDICES,n),'live':R,'largemid250':LM,
         'bench':BEN,'us_live':US,'tickers_with_prices':n,'beats_us_both':beat,'live_ok':False,'liquidity':BT.ICFG,'share_decimals':BT.SIMKW.get('share_decimals')}
    json.dump(out,open(f"{BT.OUT}/india_backtest.json","w"),indent=1,default=float)
    rows=[]
    for p in PER:
        a,b=out['periods'][p]; r=R[p]
        rows.append(f"| {PN[p]} ({a} to {b}) | India, Nifty 500 set ({n} stocks, live view) | {f2(r['cagr'])} | {f2(r['max_dd'])} | {f2(r['ret_dd'])} | {r['trades']} | {f2(r['win_rate'],1)} | {f2(r['expectancy'])} |")
        rows.append(row(p,f"India, first version: Nifty 50 + Next 50 + Midcap 150 ({LM['n']} stocks)",LM['live'][p]))
        if US: rows.append(row(p,'US (published live rules)',US[p]))
        nb=BEN[p].get('^NSEI')
        if nb: rows.append(f"| | Nifty 50 index in EUR (price only, dividends of ~1-1.5% a year not included) | {f2(nb['cagr'])} | {f2(nb['max_dd'])} | {f2(nb['ret_dd'])} | – | – | – |")
    vs=lambda q:'; '.join(f"{PN[p].lower()}: CAGR/DD {f2(q[p]['ret_dd'])}, worst drop {f2(q[p]['max_dd'])}%" for p in ('in_sample','out_of_sample'))
    md=f"""## India market (8 Dec 2026)

The live rules, unchanged (entry D, baseline exits -7.5% / break-even +7% / half at +15% / trail 10% / 30-day time stop,
ranking order, REPEAT filter, RED = STRONG only within the 50% cap), on **today's Nifty 500 set: Nifty 50 + Nifty Next 50 +
Nifty Midcap 150 + Nifty Smallcap 250 ({n} stocks with prices)** (india/ lists), next to the first 250-stock version without
the smallcaps. Market light from the **Nifty 50 index (^NSEI)** in both roles of the US light; India VIX.
Fixed EUR 10,000 converted at the ECB EUR/INR rate, **whole shares** (no fractions on NSE), liquidity: close above
INR {BT.ICFG['min_price']:,.0f} and 20-day average traded value above INR {BT.ICFG['min_dollar_volume']/1e7:,.0f} crore. Same
simulator, costs (0.2% per order + 0.1% FX) and calendar periods as the US test. Earnings dates: Yahoo earnings history.
Run with `python backtest/bt_data_in.py && python backtest/india_bt.py`.

| Period | Universe | CAGR % | max DD % | CAGR / DD | trades | win % | expectancy %/trade |
|---|---|---|---|---|---|---|---|
"""+"\n".join(rows)+f"""

**Verdict: India stays WATCH ONLY** (owner's decision, 8 Dec 2026: watch only whatever the result; no India alerts).
Nifty 500 set: {vs(R)}. 250-stock version: {vs(LM['live'])}. {'The Nifty 500 set beats the US live rules on CAGR/DD in BOTH test periods (reported only; it stays watch only).' if beat else 'The Nifty 500 set does not beat the US live rules on CAGR/DD in both test periods.'}

**Caveats:** survivorship bias is larger than in the US test: only TODAY's index members are used (no free point-in-time
Nifty membership), so stocks that fell out of the indices since 2016 are missing and the result is flattering; the
smallcap list is the most affected (today's smallcaps include past winners promoted from below the index). News check
not backtested (no free historical headlines). Whole shares mean very high-priced stocks (e.g. above INR 1 lakh) can be
skipped at half size. 13 of the 500 price histories have one-day drops over 40% (checked 8 Dec 2026): some are real
(Yes Bank, March 2020), most look like splits or bonuses Yahoo left unadjusted (e.g. Motilal Oswal, GPIL, Capri Global on
1 Jan 2024); a held position is stopped out at the fake gap, and the 35%-from-high trend filter blocks new entries after it, so these mostly hurt the result.
"""
    BT.write_section('## India market',md)
    print(json.dumps({'n':n,'nifty500':{p:{k:R[p][k] for k in KEYS} for p in PER},'lm250':{p:{k:LM['live'][p][k] for k in KEYS} for p in PER},'beats_us_both':beat},default=float))
