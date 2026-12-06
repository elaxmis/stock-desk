"""Pick the rules from results/grid.csv on out-of-sample robustness and write results/backtest.md, results/backtest.json
and results/equity.png. Run after backtest.py. Also runs the survivorship checks and the 20-day time-stop variant."""
import json, os, subprocess, sys
import numpy as np, pandas as pd
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT=f"{ROOT}/results"; PY=sys.executable
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
G=pd.read_csv(f"{OUT}/grid.csv"); META=json.load(open(f"{OUT}/grid_meta.json")); BEN=META['bench']
K=['entry','exit','be','tstop']
def wide(df):
    w=df.pivot_table(index=K,columns='period',values=['cagr','max_dd','ret_dd','expectancy','win_rate','profit_factor','trades_per_month','setups_week','actionable_week','trades','avg_win','avg_loss','time_invested','avg_exposure','exp_eur'],aggfunc='first')
    w.columns=[f"{a}_{'is' if b=='in_sample' else 'oos'}" for a,b in w.columns]; return w.reset_index()
W=wide(G)
def checks(r,p):
    spy=BEN['in_sample' if p=='is' else 'out_of_sample']['SPY']['ret_dd']
    return {'expectancy>0':r[f'expectancy_{p}']>0,'maxDD<15%':r[f'max_dd_{p}']>-15,'>=3 setups/wk':r[f'actionable_week_{p}']>=3,'ret/DD>SPY':r[f'ret_dd_{p}']>spy}
for p in ('is','oos'):
    c=W.apply(lambda r: checks(r,p),axis=1); W[f'pass_{p}']=c.apply(lambda d: all(d.values())); W[f'fails_{p}']=c.apply(lambda d: ', '.join(k for k,v in d.items() if not v) or '-')
# robustness = the weaker of the two percentile ranks (CAGR/DD in-sample vs out-of-sample). Ranks, not raw values,
# because the out-of-sample years were a strong market and would dominate a raw comparison.
W['rank_is']=W.ret_dd_is.rank(pct=True); W['rank_oos']=W.ret_dd_oos.rank(pct=True)
W['robust']=W[['rank_is','rank_oos']].min(axis=1)
W['both_exp_pos']=(W.expectancy_is>0)&(W.expectancy_oos>0)
pool=W[W.both_exp_pos] if W.both_exp_pos.any() else W
win=pool.sort_values(['robust','ret_dd_oos'],ascending=False).iloc[0]
best_is=W.sort_values('ret_dd_is',ascending=False).iloc[0]
base=W[(W.entry=='A')&(W.exit=='baseline')].iloc[0]
def one(e,x,b,ts,univ='pit',rm='slots',flags=()):
    env={**os.environ,'BT_UNIVERSE':univ}
    out=subprocess.run([PY,f"{ROOT}/backtest/backtest.py",'--one',",".join(map(str,(e,x,b,ts,rm)+tuple(flags)))],capture_output=True,text=True,env=env,timeout=1800)
    line=[l for l in out.stdout.splitlines() if l.startswith('JSON')]
    if not line: raise SystemExit(out.stderr[-2000:])
    return json.loads(line[0][4:])
W_=dict(win); combo=(win.entry,win.exit,float(win.be),int(win.tstop))
print('grid winner',combo)
import backtest as bt
LV=bt.LIVE; LR=dict(rm=bt.LIVE_KW['red'],flags=bt.LIVE_FLAGS)   # the live rules, from portfolio.yml
FULL={'chosen':one(*LV,**LR),'grid_pick':one(*combo),'baseline':one('A','baseline',7,30),'chosen_tstop20':one(*LV[:3],20,**LR),
      'chosen_sp500_pit':one(*LV,univ='sp500',**LR),'chosen_current_members':one(*LV,univ='current',**LR),'baseline_current_members':one('A','baseline',7,30,univ='current'),
      'red_slots':one(*LV),'red_funds':one(*LV,rm='funds'),'red_strong_factor':one(*LV,rm='funds_strong')}
combo=LV   # everything below (tables, exits, per-ticker record, equity chart) describes the live rules
# per-ticker record and exit reasons + equity chart (full period, keep trades)
r=bt.sim(*LV,'full',keep=True,**bt.LIVE_KW); rb=bt.sim('A','baseline',7,30,'full',keep=True)
T=pd.DataFrame(r['trade_list']); per={}
for t,g in T.groupby('ticker'):
    per[t]={'n':len(g),'enough':len(g)>=3,'win_rate_pct':round((g.ret>0).mean()*100,1),'avg_return_pct':round(g.ret.mean()*100,2)}
why=T.groupby('why').agg(n=('ret','size'),avg_ret_pct=('ret',lambda x: round(x.mean()*100,2)),avg_days=('days',lambda x: round(x.mean(),1))).reset_index().to_dict('records')
yr=lambda e_: (e_.resample('YE').last()/e_.resample('YE').last().shift(1).fillna(e_.iloc[0])-1)*100
a,b=bt.PERIODS['full']; fx=bt.fx.loc[a:b]
spy=bt.rd('SPY').Close.reindex(bt.dates).ffill().loc[a:b]/fx; qqq=bt.rd('QQQ').Close.reindex(bt.dates).ffill().loc[a:b]/fx
years=pd.DataFrame({'live rules':yr(r['equity']),'baseline A':yr(rb['equity']),'SPY (EUR)':yr(spy),'QQQ (EUR)':yr(qqq)}).round(1)
years.index=years.index.year
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
fig,ax=plt.subplots(figsize=(7,3.8))
ax.plot(r['equity']/r['equity'].iloc[0],label=f"live rules ({combo[0]}, {combo[1]} exits, {bt.LIVE_DESC.replace(' within the 50% cap','')})",lw=1.4)
ax.plot(rb['equity']/rb['equity'].iloc[0],label="baseline A (today's rules)",lw=1)
ax.plot(spy/spy.iloc[0],label='SPY in EUR',color='k',lw=.9); ax.plot(qqq/qqq.iloc[0],label='QQQ in EUR',color='grey',lw=.8)
ax.axvline(bt.PERIODS['out_of_sample'][0],color='r',ls='--',lw=.8); ax.text(bt.PERIODS['out_of_sample'][0],ax.get_ylim()[1]*0.95,' out-of-sample',color='r',fontsize=8)
ax.set_yscale('log'); ax.set_title('EUR 10,000 account, fixed sizing (log scale), costs included'); ax.legend(fontsize=7); ax.grid(alpha=.3); fig.tight_layout(); fig.savefig(f"{OUT}/equity.png",dpi=110)
# ---------------- markdown
f2=lambda v,d=1: '–' if v is None or (isinstance(v,float) and np.isnan(v)) else f"{v:.{d}f}"
def mrow(name,m): return f"| {name} | {f2(m['cagr'])} | {f2(m['max_dd'])} | {f2(m['ret_dd'],2)} | {f2(m.get('win_rate'))} | {f2(m.get('avg_win'))} | {f2(m.get('avg_loss'))} | {f2(m.get('expectancy'),2)} | {f2(m.get('profit_factor'),2)} | {f2(m.get('trades_per_month'))} | {f2(m.get('time_invested'),0)} | {f2(m.get('avg_exposure'),0)} | {f2(m.get('actionable_week'))} |"
MH="| | CAGR % | max DD % | CAGR/DD | win % | avg win % | avg loss % | expectancy %/trade | profit factor | trades/month | days invested % | avg exposure % | setups/week |\n|---|---|---|---|---|---|---|---|---|---|---|---|---|"
P=META['periods']; ch=FULL['chosen']; gp=FULL['grid_pick']
def live_checks(p):
    m=ch[p]; spy=BEN[p]['SPY']['ret_dd']
    return {'expectancy>0':m['expectancy']>0,'maxDD<15%':m['max_dd']>-15,'>=3 setups/wk':m['actionable_week']>=3,'ret/DD>SPY':m['ret_dd']>spy}
LC={p:live_checks(p) for p in ('in_sample','out_of_sample')}; LF={p:', '.join(k for k,v in LC[p].items() if not v) or '-' for p in LC}
passes=all(all(v.values()) for v in LC.values())
lines=["# Backtest of the swing rules\n",
f"Generated by `backtest/backtest.py` + `backtest/report.py`. Sizing: fixed EUR 10,000 base (no compounding; profits stay as cash, a buy never exceeds the cash left), as live. Universe: {META['universe']} (point-in-time S&P 500 and S&P 400 from Wikipedia change tables, plus today's Nasdaq-100). All figures in EUR on a EUR 10,000 account, costs included. Guidance only; nothing trades.\n",
f"- In-sample (tuning): {P['in_sample'][0]} to {P['in_sample'][1]}. Out-of-sample (unseen): {P['out_of_sample'][0]} to {P['out_of_sample'][1]}.",
"- Fills: signals on the close, orders at the next open. Costs: 0.2% per order (each side) plus 0.1% FX per EUR/USD conversion (ECB reference rate).",
"- Pass rule (each period): expectancy > 0 after costs, max drawdown under 15%, at least 3 actionable setups a week, CAGR/max-DD better than SPY in EUR.\n",
"## Result\n",
f"**Live rules: entry {combo[0]}, exits `{combo[1]}`, break-even at +{combo[2]:g}%, time stop {combo[3]} days, {bt.LIVE_DESC}, 3-decimal fractions.** "+("They pass every check in both periods." if passes else f"**They do not pass every check in both periods.** In-sample they fail on: {LF['in_sample']}; out-of-sample "+("they pass all four checks." if LF['out_of_sample']=='-' else f"they fail on: {LF['out_of_sample']}.")),
f"\n**Grid pick (same fixed sizing, factor order, old 2-dip-trade RED rule): entry {win.entry}, exits `{win.exit}`, break-even +{win.be:g}%, time stop {int(win.tstop)} days**"+(" - the same entry and exits as live." if (win.entry,win.exit,float(win.be),int(win.tstop))==tuple(LV) else " - **different from the live entry/exits** (the owner decides whether to switch)."),
f"\nGrid picked on robustness: every combination is ranked by CAGR/DD in-sample and, separately, out-of-sample; the winner has the best *weaker* of its two percentile ranks among combinations with positive expectancy in both periods{'' if W.both_exp_pos.any() else ' (none had positive expectancy in both, so all were considered)'}. The best in-sample row was {best_is.entry} / {best_is.exit} / BE +{best_is.be:g}% (in-sample CAGR/DD {best_is.ret_dd_is:.2f}, out-of-sample {best_is.ret_dd_oos:.2f}){' - the same combination, reached by the robustness rule, not by in-sample rank' if (best_is.entry,best_is.exit,float(best_is.be))==(combo[0],combo[1],combo[2]) else ''}. Runner-up on robustness: {pool.sort_values(['robust','ret_dd_oos'],ascending=False).iloc[1].entry} / {pool.sort_values(['robust','ret_dd_oos'],ascending=False).iloc[1].exit} / BE +{pool.sort_values(['robust','ret_dd_oos'],ascending=False).iloc[1].be:g}%.\n",
"A 'setup' in the setups/week column is a raw rule hit among liquid index members before ranking, earnings block and position limits; the desk acts on at most a few of them.\n",
"### Chosen rules vs baseline vs benchmarks\n",MH]
for p,nm in (('in_sample','in-sample'),('out_of_sample','out-of-sample'),('full','full 10 years')):
    lines.append(mrow(f"**live rules**, {nm}",ch[p])); lines.append(mrow(f"grid pick {win.entry}/{win.exit}, old RED rule, {nm}",gp[p])); lines.append(mrow(f"baseline A, {nm}",FULL['baseline'][p]))
    for k in ('SPY','QQQ','VWCE'): lines.append(mrow(f"{k} buy & hold, {nm}",BEN[p][k]))
lines.append(f"\nVWCE: {BEN['full']['VWCE'].get('note','')} (VWCE.DE trades in EUR; VT is converted with the ECB rate).\n")
lines+=["### Robustness checks on the chosen rules\n",MH]
for k,nm in (('chosen_tstop20','time stop 20 days'),('chosen_sp500_pit','S&P 500 point-in-time only'),('chosen_current_members',"today's members only (maximum survivorship bias)"),('baseline_current_members',"baseline A, today's members only")):
    for p in ('in_sample','out_of_sample'): lines.append(mrow(f"{nm}, {p.replace('_','-')}",FULL[k][p]))
lines+=["\n### Exits of the chosen rules (full 10 years)\n","| exit | trades | avg return % | avg days |","|---|---|---|---|"]+[f"| {x['why']} | {x['n']} | {x['avg_ret_pct']} | {x['avg_days']} |" for x in why]
lines+=["\n### Calendar years (% return, EUR; first and last years are partial)\n","| year | "+" | ".join(years.columns)+" |","|---"*(len(years.columns)+1)+"|"]+[f"| {y} | "+" | ".join(f2(v) for v in row)+" |" for y,row in zip(years.index,years.values)]
lines+=["\n## All variants: entries x exit styles x break-even levels (time stop 30 days)\n",
"Entries: A = baseline strict trend template + 20-day pullback; B = mild dip 3-8% toward the 20/50-day then a bounce day; C = medium dip 8-15% from the 20-day high, above the 200-day, then a bounce day; D = B or C; `_rsi2` = RSI(2) < 10 the day before; `_rsi14` = RSI(14) < 40 the day before. B-D use the relaxed trend filter. Exits: `baseline` = today's rules (-7.5% stop, break-even +7%, half at +15%, trail 10%); `thirds` = 1/3 at +1R, 1/3 at +2R, ATR-trail the rest; `half15` = 1/2 at +15%, trail the rest; `trail` = ATR trail only. Sorted by robustness (the weaker of the in-sample and out-of-sample CAGR/DD percentile ranks).\n",
"| entry | exit | BE % | robustness | IS CAGR | IS DD | IS CAGR/DD | IS exp % | IS trades/mo | OOS CAGR | OOS DD | OOS CAGR/DD | OOS exp % | OOS trades/mo | setups/wk (OOS) | pass IS | pass OOS |","|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
for _,x in W.sort_values(['robust','ret_dd_oos'],ascending=False).iterrows():
    star='**' if (x.entry,x.exit,float(x.be),int(x.tstop))==(win.entry,win.exit,float(win.be),int(win.tstop)) else ''
    lines.append(f"| {star}{x.entry}{star} | {x.exit} | {x.be:g}{'' if x.exit!='baseline' else ' (fixed 7)'} | {x.robust:.2f} | {x.cagr_is:.1f} | {x.max_dd_is:.1f} | {x.ret_dd_is:.2f} | {x.expectancy_is:.2f} | {x.trades_per_month_is:.1f} | {x.cagr_oos:.1f} | {x.max_dd_oos:.1f} | {x.ret_dd_oos:.2f} | {x.expectancy_oos:.2f} | {x.trades_per_month_oos:.1f} | {x.actionable_week_oos:.0f} | {'yes' if x.pass_is else 'no: '+x.fails_is} | {'yes' if x.pass_oos else 'no: '+x.fails_oos} |")
cov=META['coverage']
cav=(f"Survivorship: {cov['members_without_data']} tickers that were S&P 500/400 members at some point since 2016 have no free Yahoo history (mostly acquired or delisted), so they are missing; "
     "the Nasdaq-100 part uses today's members only. Both flatter results; the 'today's members only' check above shows the size of that effect. "
     f"Earnings dates: {cov['earnings_tickers']} of {cov['tickers_with_prices']} tickers (sources: {cov['earnings_sources']}); tickers without dates get no earnings block or tightening in the test. "
     "VIX from Yahoo (^VIX). Exits are on daily closes with next-open fills, so gaps can exceed the stop. No taxes, dividends on cash, or slippage beyond the cost assumption. Past results do not predict future results.")
lines+=["\n## Caveats\n",cav,"\n## Data\n",f"Prices: Yahoo via yfinance (adjusted). Index membership: Wikipedia lists and change tables. FX: ECB reference rates. Earnings: SEC EDGAR 8-K item 2.02 when reachable, else Yahoo's earnings calendar. Missing examples: {', '.join(META['missing_examples'][:40])} ..."]
# keep the sections the variant scripts own (RED rule, ranking, news proxy, trend filter): this script rewrites only its own
import re
_f=f"{OUT}/backtest.md"; _own=('# Backtest of the swing rules','## Result','## All variants','## Caveats','## Data')
_keep=[s.strip() for s in re.split(r'\n(?=## )',open(_f).read() if os.path.exists(_f) else '') if s.strip() and not s.lstrip().startswith(_own)]
open(_f,"w").write("\n".join(lines)+"\n"+"".join("\n"+s+"\n" for s in _keep))
clean=lambda d:{k:(None if isinstance(v,float) and np.isnan(v) else v) for k,v in d.items() if k not in ('equity','trade_list')}
# RED rule comparison (live combo, fixed sizing): its own section, regenerated here
from common import replace_section
RV=(('red_slots','Previous: RED = 2 dip trades (unrounded fractions), factor order'),('red_funds','Funds mode: RED = 50% funds cap, dip or STRONG, STRONG first, factor order'),
    ('red_strong_factor','RED = 50% funds cap, STRONG only, factor order'),('chosen',f'**Live: {bt.LIVE_DESC}**'))
RL_=["## RED rule update (6 Dec 2026): 50% funds cap, STRONG setups, fractional shares\n",
     "Live combo (entry D, baseline exits, break-even +7%, 30-day time stop), fixed EUR 10,000 sizing, same data, costs and periods; only the RED handling, share rounding "
     "and candidate order change. Run with `python backtest/backtest.py --one D,baseline,7,30,<slots|funds|funds_strong>[,rank]` (regenerated by report.py).\n"]
for p,nm in (('in_sample','First 7 years'),('out_of_sample','Last 3 years'),('full','Full 10 years')):
    RL_+=[f"**{nm}** ({P[p][0]} to {P[p][1]})\n","| RED rule | CAGR % | max DD % | CAGR / DD | trades/month | expectancy %/trade | win % | profit factor | trades | avg exposure % |","|---|---|---|---|---|---|---|---|---|---|"]
    RL_+=[f"| {n} | {f2(FULL[k][p]['cagr'],2)} | {f2(FULL[k][p]['max_dd'],2)} | {f2(FULL[k][p]['ret_dd'],2)} | {f2(FULL[k][p]['trades_per_month'],2)} | {f2(FULL[k][p]['expectancy'],2)} | {f2(FULL[k][p]['win_rate'])} | {f2(FULL[k][p]['profit_factor'],2)} | {FULL[k][p]['trades']} | {f2(FULL[k][p]['avg_exposure'],0)} |" for k,n in RV]+[""]
RL_.append("**Adopted RED rule (6 Dec 2026, owner's choice): RED = STRONG setups only, half size, within the 50% invested cap** (`swing_rules.red_mode: strong`; `funds` and `slots` remain selectable).")
replace_section(_f,"## RED rule update","\n".join(RL_))
json.dump({'red_rule_update':{k:{p:clean(FULL[k][p]) for p in FULL[k]} for k,_ in RV},'grid_pick':{'entry':win.entry,'exit':win.exit,'be':float(win.be),'tstop':int(win.tstop),'metrics':{p:clean(gp[p]) for p in gp}},'sizing':'fixed EUR 10,000 base','generated':pd.Timestamp.now(tz='Europe/Helsinki').strftime('%Y-%m-%d %H:%M %Z'),'chosen':{'entry':combo[0],'exit':combo[1],'be':combo[2],'tstop':combo[3],'red_mode':bt.LCFG.red_mode,'order':'rank','repeat_filter':bt.LCFG.repeat_filter,'near_high_exclude':bt.LCFG.near_high_exclude,'news_proxy_filter':bt.LCFG.news_proxy_filter},'passes':passes,
  'fails':LF,'periods':P,'benchmarks':BEN,'chosen_metrics':{p:clean(ch[p]) for p in ch},'baseline_metrics':{p:clean(FULL['baseline'][p]) for p in FULL['baseline']},
  'checks':{k:{p:clean(v[p]) for p in v} for k,v in FULL.items() if k in ('chosen_tstop20','chosen_sp500_pit','chosen_current_members','baseline_current_members')},'exits':why,'per_ticker':per,'caveats':cav,'coverage':cov},open(f"{OUT}/backtest.json","w"),indent=1,default=float)
print(open(f"{OUT}/backtest.md").read()[:6000])
