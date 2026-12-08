"""India backtest: the live US rules, unchanged, on the India universe (RULES.md 10). Run after backtest/bt_data_in.py:
    python backtest/india_bt.py
Same simulator, costs and calendar periods as backtest.py (first 7 years / last 3 years / full 10 years), fixed EUR 10,000
converted to INR at the ECB rate, whole shares, Nifty 50 light. Writes results/india_backtest.json and the
'India market' section of results/backtest.md. Nothing here places orders."""
import json, os, sys
os.environ['BT_MARKET']='IN'
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import backtest as BT
import numpy as np
PER=BT.PER; PN=BT.PN; f2=BT.f2
def live(p): return BT.sim('D','baseline',7.0,30,p,**BT.LIVE_KW)
def us_live():
    """The published US live-rule numbers (combos.json: rep=on order=rank red=strong), for the side-by-side table."""
    try:
        v=json.load(open(f"{BT.OUT}/combos.json"))['variants']['rep=on order=rank red=strong']
        return {p:v[p] for p in PER}
    except Exception: return None
def verdict(r):
    """Watch only unless return per drawdown is positive in BOTH test periods and the worst drop is at most 15% in each."""
    return all((r[p]['ret_dd'] or -1)>0 and r[p]['max_dd']>=-15 for p in ('in_sample','out_of_sample'))
if __name__=='__main__':
    R={p:live(p) for p in PER}; BEN={p:BT.bench(p) for p in PER}; US=us_live()
    ok=verdict(R)
    out={'periods':{k:[str(a.date()),str(b.date())] for k,(a,b) in BT.PERIODS.items()},'live':{p:{k:v for k,v in R[p].items() if k not in ('equity','trade_list')} for p in PER},
         'bench':BEN,'us_live':US,'tickers_with_prices':len(BT.tick),'live_ok':ok,'liquidity':BT.ICFG,'share_decimals':BT.SIMKW.get('share_decimals')}
    json.dump(out,open(f"{BT.OUT}/india_backtest.json","w"),indent=1,default=float)
    why=[f"{PN[p].lower()}: CAGR/DD {f2(R[p]['ret_dd'])}, worst drop {f2(R[p]['max_dd'])}%" for p in ('in_sample','out_of_sample')]
    VERDICT=(('Return per drawdown is positive and the worst drop is within 15% in both test periods ('+'; '.join(why)+'): India setups may go live; the owner decides (`india.watch_only` in portfolio.yml).') if ok else
             ('**India is WATCH ONLY** ('+'; '.join(why)+'). The adoption bar is positive return per drawdown AND a worst drop within 15% in BOTH test periods, as in the US pass rule; '
              'India misses it, and it also trails the US live rules on CAGR/DD in '+', '.join(PN[p].lower() for p in ('in_sample','out_of_sample') if US and R[p]['ret_dd']<US[p]['ret_dd'])+
              ' while the survivorship bias below flatters it. India setups are ranked and shown with their size for reference, but never counted as signals, capped against the US book or alerted (RULES.md 10).'))
    rows=[]
    for p in PER:
        r=R[p]; a,b=out['periods'][p]
        rows.append(f"| {PN[p]} ({a} to {b}) | India | {f2(r['cagr'])} | {f2(r['max_dd'])} | {f2(r['ret_dd'])} | {r['trades']} | {f2(r['win_rate'],1)} | {f2(r['expectancy'])} |")
        u=(US or {}).get(p)
        if u: rows.append(f"| | US (published live) | {f2(u.get('cagr'))} | {f2(u.get('max_dd'))} | {f2(u.get('ret_dd'))} | {u.get('trades','–')} | {f2(u.get('win_rate'),1)} | {f2(u.get('expectancy'))} |")
        for k,nm in (('^NSEI','Nifty 50 index in EUR (price only, dividends of ~1-1.5% a year not included)'),):
            x=BEN[p].get(k)
            if x: rows.append(f"| | {nm} | {f2(x['cagr'])} | {f2(x['max_dd'])} | {f2(x['ret_dd'])} | – | – | – |")
    md=f"""## India market (8 Dec 2026)

The live rules, unchanged (entry D, baseline exits -7.5% / break-even +7% / half at +15% / trail 10% / 30-day time stop,
ranking order, REPEAT filter, RED = STRONG only within the 50% cap), on **{BT.tick.__len__()} stocks: today's Nifty 50 + Nifty Next 50 +
Nifty Midcap 150** (india/ lists). Market light from the **Nifty 50 index (^NSEI)** in both roles of the US light; India VIX.
Fixed EUR 10,000 converted at the ECB EUR/INR rate, **whole shares** (no fractions on NSE), liquidity: close above
INR {BT.ICFG['min_price']:,.0f} and 20-day average traded value above INR {BT.ICFG['min_dollar_volume']/1e7:,.0f} crore. Same
simulator, costs (0.2% per order + 0.1% FX) and calendar periods as the US test. Earnings dates: Yahoo earnings history.
Run with `python backtest/bt_data_in.py && python backtest/india_bt.py`.

| Period | Market | CAGR % | max DD % | CAGR / DD | trades | win % | expectancy %/trade |
|---|---|---|---|---|---|---|---|
"""+"\n".join(rows)+f"""

**Verdict:** {VERDICT}

**Caveats:** survivorship bias is larger than in the US test: only TODAY's index members are used (no free point-in-time
Nifty membership), so stocks that fell out of the indices since 2016 are missing and the result is flattering. News check
not backtested (no free historical headlines). Whole shares mean very high-priced stocks (e.g. above INR 1 lakh) can be
skipped at half size. Yahoo leaves a few corporate actions unadjusted (one-day drops over 40%: MOTILALOFS 2024-01-01,
PATANJALI 2020-01-27, TMPV 2025-10-14, VEDL 2026-04-30, JSL 2015-11-19; YESBANK 2020-03-06 is a real crash); no
simulated trade was open on any of those days.
"""
    BT.write_section('## India market',md)
    print(json.dumps({p:{k:R[p][k] for k in ('cagr','max_dd','ret_dd','trades','win_rate')} for p in PER},default=float)); print('live_ok',ok)
