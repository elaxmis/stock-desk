import pandas as pd, numpy as np, json, os, time, glob, requests, io, xml.etree.ElementTree as ET, warnings
import yfinance as yf, pandas_market_calendars as mcal, yaml, zipfile
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from scipy.signal import detrend
from common import log, now, ROOT, label
warnings.filterwarnings("ignore"); t0=time.time(); D=f"{ROOT}/data"; os.makedirs(f"{ROOT}/dashboard",exist_ok=True)
log("analyze start"); P=yaml.safe_load(open(f"{ROOT}/portfolio.yml")); RU=P['rules']; ACCT=P['account']
holds=[h['ticker'] for h in P['holdings']]; watch=[w['ticker'] for w in P.get('watchlist',[])]
uni=pd.read_csv(f"{D}/universe.csv"); sector=dict(zip(uni.Symbol,uni.Sector.fillna('n/a')))
px={}
for f in glob.glob(f"{D}/*.parquet"):
    s=os.path.basename(f)[:-8].replace('_','^'); d=pd.read_parquet(f)
    d.index=pd.to_datetime(d.index).tz_localize(None).normalize(); px[s]=d
C=pd.DataFrame({s:d.Close for s,d in px.items()}).sort_index()
O=pd.DataFrame({s:d.Open for s,d in px.items()}).reindex(C.index)
V=pd.DataFrame({s:d.Volume for s,d in px.items()}).reindex(C.index)
H=pd.DataFrame({s:d.High for s,d in px.items()}).reindex(C.index)
qi=C['QQQ'].dropna().index; extra=C.index.difference(qi); C=C.reindex(qi).ffill(limit=3); V=V.reindex(qi); log(f"dropped {len(extra)} non-QQQ dates, e.g. {list(extra[-3:].date)}")
data_date=C['QQQ'].dropna().index[-1]
stocks=[s for s in uni.Symbol if s in C.columns]
R={'run_at':now(),'data_date':str(data_date.date())}
# ---- traffic light
def sma(x,n): return x.rolling(n).mean()
q,sp=C.QQQ.dropna(),C.SPY.dropna()
def light_at(i):
    qc,q20,q50=q.iloc[i],sma(q,20).iloc[i],sma(q,50).iloc[i]; sc,s50=sp.iloc[i],sma(sp,50).iloc[i]
    if qc<q50: return 'RED'
    if qc>q50 and sc>s50 and q20>q50: return 'GREEN'
    return 'YELLOW'
light=light_at(-1); prev_light=light_at(-2)
R['light']={'today':light,'prev_session':prev_light,'QQQ':round(q.iloc[-1],2),'QQQ_sma50':round(sma(q,50).iloc[-1],2),'QQQ_sma20':round(sma(q,20).iloc[-1],2),
 'SPY':round(sp.iloc[-1],2),'SPY_sma50':round(sma(sp,50).iloc[-1],2),'QQQ_1d_pct':round((q.iloc[-1]/q.iloc[-2]-1)*100,2),'VIX':round(C['^VIX'].dropna().iloc[-1],2) if '^VIX' in C else None}
log(f"traffic light {light}")
# ---- stage A on last 300 days
c=C[stocks].iloc[-300:]; v=V[stocks].iloc[-300:]
s20,s50,s150,s200=[sma(c,n) for n in (20,50,150,200)]
last=c.iloc[-1]; hi52=c.iloc[-252:].max(); lo52=c.iloc[-252:].min()
mom={k:(c.iloc[-1]/c.iloc[-1-n]-1) for k,n in [('m1',21),('m3',63),('m6',126),('m12',252)]}
m6rank=mom['m6'].rank(pct=True)
trend=(last>s50.iloc[-1])&(last>s150.iloc[-1])&(last>s200.iloc[-1])&(s50.iloc[-1]>s150.iloc[-1])&(s150.iloc[-1]>s200.iloc[-1])&(s200.iloc[-1]>s200.iloc[-22])&(last>=0.75*hi52)&(last>=1.3*lo52)&(m6rank>=0.7)
pull=((last/s20.iloc[-1]-1).abs()<=0.01)&(last>s20.iloc[-1])&(last>c.iloc[-2])&(s20.iloc[-1]>s50.iloc[-1])
d=c.diff(); up=d.clip(lower=0).ewm(alpha=1/14).mean(); dn=(-d.clip(upper=0)).ewm(alpha=1/14).mean(); rsi=(100-100/(1+up/dn)).iloc[-1]
vol=c.pct_change().iloc[-63:].std()*np.sqrt(252)
F=pd.DataFrame({**{k:v_.rank(pct=True) for k,v_ in mom.items()},'lowvol':(-vol).rank(pct=True),'rsi':(-(rsi-60).abs()).rank(pct=True),
  'gap50':(last/s50.iloc[-1]).rank(pct=True),'gap200':(last/s200.iloc[-1]).rank(pct=True),'voltrend':(v.iloc[-20:].mean()/v.iloc[-100:].mean()).rank(pct=True),'dd':(last/hi52).rank(pct=True)})
score=(F.mean(axis=1)*100).round(1)
tab=pd.DataFrame({'close':last.round(2),'trend':trend,'pullback':pull,'factor':score,'factor_top20':score.rank(pct=True)>=0.8,'rsi':rsi.round(1),'m6_pct':(mom['m6']*100).round(1),'sma20':s20.iloc[-1].round(2),'sector':pd.Series(sector)}).dropna(subset=['close','factor'])
tab['agree']=tab[['trend','pullback','factor_top20']].sum(axis=1)
log(f"screened {len(tab)}: trend {int(tab.trend.sum())}, pullback {int(tab.pullback.sum())}, trend+pullback {int((tab.trend&tab.pullback).sum())}")
short=tab[tab.agree>=2].sort_values(['agree','factor'],ascending=False).head(25)
# ---- earnings (shortlist + holdings), trading days
nyse=mcal.get_calendar('NYSE'); sched=nyse.schedule(start_date=data_date,end_date=data_date+pd.Timedelta(days=30)); tdays=list(sched.index.normalize())
def earn(s):
    try:
        cal=yf.Ticker(s).calendar; e=cal.get('Earnings Date') if isinstance(cal,dict) else None
        if e: e=pd.Timestamp(e[0]); n=sum(1 for t in tdays if data_date<t<=e); return str(e.date()), n
    except Exception: pass
    return None,None
E={s:earn(s) for s in list(dict.fromkeys(list(short.index[:15])+holds+watch))}
short['earnings']=[E.get(s,(None,None))[0] for s in short.index]; short['earn_tdays']=[E.get(s,(None,None))[1] for s in short.index]
short['earn_block']=short.earn_tdays.apply(lambda n: n is not None and n<=5)
# ---- cycles
def regimes(s):
    s=s.dropna(); peak=s.iloc[0]; pdate=s.index[0]; inbear=False; out=[]; trough=None
    for t,x in s.items():
        if not inbear:
            if x>peak: peak,pdate=x,t
            elif x<=0.8*peak: inbear=True; trough,tdate=x,t
        else:
            if x<trough: trough,tdate=x,t
            if x>=peak: out.append({'peak':str(pdate.date()),'trough':str(tdate.date()),'depth_pct':round((trough/peak-1)*100,1),'down_days':(tdate-pdate).days,'recovered':str(t.date()),'recovery_days':(t-tdate).days}); inbear=False; peak,pdate=x,t
    cur={'from_peak_pct':round((s.iloc[-1]/s.cummax().iloc[-1]-1)*100,1),'in_bear':inbear}
    if inbear: out.append({'peak':str(pdate.date()),'trough':str(tdate.date()),'depth_pct':round((trough/peak-1)*100,1),'down_days':(tdate-pdate).days,'recovered':None,'recovery_days':None})
    bulls=[]; prev=s.index[0]
    for r in out:
        bulls.append((pd.Timestamp(r['peak'])-prev).days)
        if r['recovered']: prev=pd.Timestamp(r['recovered'])
    cur['days_since_last_bear_end']=(s.index[-1]-prev).days
    return {'bears':out,'avg_bear_days':int(np.mean([r['down_days'] for r in out])) if out else None,'avg_bull_days':int(np.mean(bulls)) if bulls else None,'current':cur}
R['regimes']={k:regimes(px[k].Close) for k in ['SPY','QQQ']}
def fft_cycle(s,years=10):
    s=np.log(s.dropna()); s=(s-s.rolling(252).mean()).dropna().iloc[-252*years:]
    if len(s)<300: return None
    y=detrend(s.values); y=y*np.hanning(len(y)); N=8*len(y); P=np.abs(np.fft.rfft(y,n=N))**2; f=np.fft.rfftfreq(N)
    per=np.where(f>0,1/np.where(f>0,f,1),np.inf); m=(per>=20)&(per<=min(500,len(y)/3))
    return int(round(per[m][np.argmax(P[m])]))
def phase(s):
    s=s.dropna()
    if len(s)<260: return {'phase':'too little history','days':len(s)}
    a50,a200=sma(s,50),sma(s,200); x=s.iloc[-1]; rising=a200.iloc[-1]>a200.iloc[-22]
    above=(a50>a200).astype(int); cross=above.diff().fillna(0)!=0; idx=np.where(cross.values)[0]
    days=len(s)-1-idx[-1] if len(idx) else len(s); runs=np.diff(idx); med=int(np.median(runs)) if len(runs) else None
    if above.iloc[-1]:
        p='topping' if (x<a50.iloc[-1] and a50.iloc[-1]<a50.iloc[-10]) else ('early up' if days<120 else 'late up')
    else:
        p='bottoming' if (x>a50.iloc[-1] or rising) else 'down'
    return {'phase':p,'days':int(days),'median_regime_days':med}
cyc_list=list(dict.fromkeys(list(short.index[:10])+holds+watch+['SPY','QQQ']))
cyc={}
for s in cyc_list:
    if s not in C: continue
    cyc[s]={'fft_days':fft_cycle(px[s].Close),**phase(px[s].Close),'history_since':str(px[s].index[0].date())}
R['cycles']=cyc
def seas(s):
    m=px[s].Close.dropna().resample('ME').last().pct_change().dropna(); g=m.groupby(m.index.month)
    return pd.DataFrame({'avg_pct':(g.mean()*100).round(2),'pos_pct':(g.apply(lambda x:(x>0).mean())*100).round(0)})
SE={s:seas(s) for s in ['SPY','QQQ','NVDA','AMD']}
R['seasonality']={s:{int(k):v for k,v in df.to_dict('index').items()} for s,df in SE.items()}
yr=px['SPY'].Close.resample('YE').last().pct_change().dropna()
R['election_cycle_SPY']={['election','post-election','midterm','pre-election'][ (y-2024)%4 ]:None for y in []}
ec=pd.Series(yr.values,index=[['election','post-election','midterm','pre-election'][(t.year-2024)%4] for t in yr.index])
R['election_cycle_SPY']={k:{'avg_pct':round(g.mean()*100,1),'n':len(g)} for k,g in ec.groupby(level=0)}
log("cycles done")
# ---- backtest last 5y
start=data_date-pd.DateOffset(years=5)
cc=C[stocks]; a20,a50_,a150,a200_=[sma(cc,n) for n in (20,50,150,200)]
hh=cc.rolling(252).max(); ll=cc.rolling(252).min(); m6r=(cc/cc.shift(126)-1).rank(axis=1,pct=True)
TT=(cc>a50_)&(cc>a150)&(cc>a200_)&(a50_>a150)&(a150>a200_)&(a200_>a200_.shift(21))&(cc>=0.75*hh)&(cc>=1.3*ll)&(m6r>=0.7)
PB=((cc/a20-1).abs()<=0.01)&(cc>a20)&(cc>cc.shift(1))&(a20>a50_)
SIG=(TT&PB).loc[start:]; rank=m6r.loc[start:]
qq=C.QQQ; L=pd.Series([ 'RED' if qq.iloc[i]<sma(qq,50).iloc[i] else ('GREEN' if (C.SPY.iloc[i]>sma(C.SPY,50).iloc[i] and sma(qq,20).iloc[i]>sma(qq,50).iloc[i]) else 'YELLOW') for i in range(len(qq))],index=qq.index).loc[start:]
def backtest(slot_green=0.14,slot_yellow=0.07,maxpos_g=5,maxpos_y=3,cost=0.001,gate=True):
    dates=SIG.index; px_=cc.loc[start:]; eq=1.0; cash=1.0; pos={}; curve=[]; trades=[]
    for i,t in enumerate(dates):
        row=px_.iloc[i]
        for s in list(pos):
            p=pos[s]; x=row[s]
            if np.isnan(x): continue
            p['days']+=1; r=x/p['entry']-1
            if r>=0.075: p['stop']=max(p['stop'],p['entry'])
            ex=None
            if x<=p['stop']: ex='stop'
            elif r>=0.15: ex='target'
            elif p['days']>=30 and r<0.05: ex='time'
            if ex: cash+=p['sh']*x*(1-cost); trades.append(r-2*cost); del pos[s]
        val=cash+sum(p['sh']*row[s] for s,p in pos.items() if not np.isnan(row[s]))
        lt=L.iloc[i] if gate else 'GREEN'
        if lt!='RED':
            mp,sl=(maxpos_g,slot_green) if lt=='GREEN' else (maxpos_y,slot_yellow)
            cands=[s for s in rank.iloc[i][SIG.iloc[i]].sort_values(ascending=False).index if s not in pos]
            secs=pd.Series([sector.get(s) for s in pos]).value_counts().to_dict()
            for s in cands:
                if len(pos)>=mp: break
                if secs.get(sector.get(s),0)>=2: continue
                amt=val*sl
                if amt>cash: break
                pos[s]={'entry':row[s],'sh':amt*(1-cost)/row[s],'stop':row[s]*0.925,'days':0}; cash-=amt; secs[sector.get(s)]=secs.get(sector.get(s),0)+1
        curve.append(val)
    eqc=pd.Series(curve,index=dates); tr=np.array(trades)
    return eqc,{'total_return_pct':round((eqc.iloc[-1]-1)*100,1),'cagr_pct':round((eqc.iloc[-1]**(365/(dates[-1]-dates[0]).days)-1)*100,1),'max_dd_pct':round((eqc/eqc.cummax()-1).min()*100,1),
      'trades':len(tr),'win_rate_pct':round((tr>0).mean()*100,1) if len(tr) else None,'avg_win_pct':round(tr[tr>0].mean()*100,1) if (tr>0).any() else None,'avg_loss_pct':round(tr[tr<=0].mean()*100,1) if (tr<=0).any() else None,
      'avg_exposure_pct':None}
eq1,b1=backtest(); eq2,b2=backtest(slot_green=0.20,slot_yellow=0.20,maxpos_y=5)
qb=C.QQQ.loc[start:]/C.QQQ.loc[start:].iloc[0]; sb=C.SPY.loc[start:]/C.SPY.loc[start:].iloc[0]
def bh(x): return {'total_return_pct':round((x.iloc[-1]-1)*100,1),'cagr_pct':round((x.iloc[-1]**(365/(x.index[-1]-x.index[0]).days)-1)*100,1),'max_dd_pct':round((x/x.cummax()-1).min()*100,1)}
R['backtest']={'period':f"{SIG.index[0].date()} to {SIG.index[-1].date()}",'v3_plan_sizing(14%/slot, max 70%)':b1,'v3_fully_invested(20%/slot, no yellow cut)':b2,'QQQ_buy_hold':bh(qb),'SPY_buy_hold':bh(sb),
  'caveats':'Current index members only (survivorship bias flatters results); exits on daily closes; 0.1% cost per side; no slippage/taxes; no dividends on cash.'}
log(f"backtest v3 {b1['total_return_pct']}% dd {b1['max_dd_pct']} | QQQ {R['backtest']['QQQ_buy_hold']['total_return_pct']}%")
# ---- FX + sizing
try:
    x=requests.get("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml",timeout=20).text; root=ET.fromstring(x)
    rates={e.get('currency'):float(e.get('rate')) for e in root.iter() if e.get('currency')}; fxdate=[e.get('time') for e in root.iter() if e.get('time')][0]
    usd_eur=1/rates['USD']; usd_inr=rates['INR']/rates['USD']
except Exception as e: log(f"ECB fail {e}"); usd_eur=usd_inr=None; fxdate=None
R['fx']={'ecb_date':fxdate,'USD_EUR':round(usd_eur,4) if usd_eur else None,'USD_INR':round(usd_inr,2) if usd_inr else None}
ACC=ACCT['size_usd']; RISK=ACCT['risk_per_trade_pct']/100*ACC; MAXPOS=ACCT['max_position_usd']; half=0.5 if light=='YELLOW' else 1.0; nmax={'GREEN':5,'YELLOW':3,'RED':0}[light]
setups=tab[(tab.trend)&(tab.pullback)].copy()
for s_ in setups.index:
    if s_ not in E: E[s_]=earn(s_)
setups['earnings']=[E[s_][0] for s_ in setups.index]; setups['earn_tdays']=[E[s_][1] for s_ in setups.index]; setups['earn_block']=setups.earn_tdays.apply(lambda n: n is not None and n<=5)
setups=setups.sort_values('factor',ascending=False)
rows=[]; secs={}
for s,r in setups.iterrows():
    e=r.close; st=round(min(e*(1+RU['stop_pct']/100), r.sma20*0.99) if r.sma20*0.99<e else e*(1+RU['stop_pct']/100),2); tg=round(e*(1+RU['target_pct']/100),2)
    sh=int(min(RISK/(e-st), MAXPOS/e)*half); val=sh*e
    status='OK'
    if r.earn_block: status='BLOCKED: earnings in %s trading days'%r.earn_tdays
    elif secs.get(r.sector,0)>=2: status='BLOCKED: sector cap'
    elif len([x for x in rows if x['status']=='OK'])>=nmax: status=('WATCH only: light RED, no new entries' if light=='RED' else 'over position limit (%s)'%light)
    if status=='OK': secs[r.sector]=secs.get(r.sector,0)+1
    rows.append({'ticker':s,'sector':r.sector,'entry':round(e,2),'stop':st,'stop_pct':round((st/e-1)*100,1),'target':tg,'shares':sh,'usd':round(val),'eur':round(val*usd_eur) if usd_eur else None,'inr':round(val*usd_inr) if usd_inr else None,'risk_usd':round(sh*(e-st)),'factor':r.factor,'rsi':r.rsi,'earnings':r.earnings,'status':status})
R['setups']=rows
R['shortlist']=short.reset_index().rename(columns={'index':'ticker'})[['ticker','sector','close','trend','pullback','factor','agree','rsi','m6_pct','earnings','earn_tdays']].head(25).astype(object).where(lambda d:d.notna(),None).to_dict('records')
R['sizing']={'account_usd':ACC,'risk_per_trade_usd':RISK,'max_position_usd':MAXPOS,'max_invested_usd':ACCT['max_invested_pct']/100*ACC,'light_multiplier':half,'max_positions':nmax}
# ---- holdings (portfolio.yml)
def ecb_hist(date):
    try:
        z=requests.get("https://www.ecb.europa.eu/stats/eurofxref/eurofxref-hist.zip",timeout=30).content
        df=pd.read_csv(zipfile.ZipFile(io.BytesIO(z)).open('eurofxref-hist.csv'),parse_dates=['Date']).set_index('Date').sort_index()
        r=df['USD'].loc[:pd.Timestamp(date)].dropna(); return float(r.iloc[-1]), str(r.index[-1].date())
    except Exception as e: log(f"ECB hist fail {e}"); return None,None
hv={}; tot_cost=tot_val=0
for h in P['holdings']:
    s=h['ticker']; x=C[s].dropna() if s in C else pd.Series(dtype=float)
    if len(x)==0: hv[s]={'note':'no data'}; continue
    cost=float(h['cost']); fxnote=None
    if h.get('cost_currency','USD')=='EUR':
        r,dte=ecb_hist(h.get('purchase_date') or data_date)
        cost_usd=cost*r if r else cost/usd_eur; fxnote=f"EUR {cost} x ECB {r} ({dte}) = USD {cost_usd:.2f}"
    else: cost_usd=cost
    px_=x.iloc[-1]; pnl=px_/cost_usd-1
    since=x.loc[pd.Timestamp(h['purchase_date']):] if h.get('purchase_date') else x.iloc[-1:]
    high=float(max(since.max(),px_))
    stop=cost_usd*(1+RU['stop_pct']/100); target=cost_usd*(1+RU['target_pct']/100); mode='initial stop'
    if pnl>=RU['breakeven_after_pct']/100: stop=cost_usd; mode='break-even stop'
    if px_>=target or high>=target:
        stop=max(cost_usd, high*(1-RU['trail_pct']/100)); mode=f"trailing {RU['trail_pct']}% below high {high:.2f}"
    breach=None
    if h.get('purchase_date') and 'trailing' in mode:
        rh=since.cummax(); act=rh>=target; lvl=np.maximum(cost_usd,rh*(1-RU['trail_pct']/100)); b_=since[act&(since<=lvl)]
        breach=str(b_.index[0].date()) if len(b_) else None
    if px_<=stop: status='STOP HIT (close at/below stop)'+(f'; first breached {breach}' if breach else '')
    elif px_>=target: status='past target: sell-half suggestion, trail the rest'
    else: status='hold'
    lt=None
    if h.get('rule')=='long_term_200dma':
        m200=float(x.rolling(200).mean().iloc[-1]); lt='below' if px_<m200 else 'above'
        stop=m200; target=None; breach=None; mode='long-term: close vs 200-day average (no swing stop/target)'
        status=f"long-term hold: close {px_:.2f} is {(px_/m200-1)*100:+.1f}% vs 200-day {m200:.2f}; alert only when it crosses"
    val=h['shares']*px_; tot_cost+=h['shares']*cost_usd; tot_val+=val
    hh={'ticker':s,'shares':h['shares'],'cost_usd':round(cost_usd,2),'close':round(px_,2),'pnl_pct':round(pnl*100,1),'value_usd':round(val),'value_eur':round(val*usd_eur) if usd_eur else None,'value_inr':round(val*usd_inr) if usd_inr else None,
        'pnl_usd':round(h['shares']*(px_-cost_usd)),'stop':round(stop,2),'to_stop_pct':round((stop/px_-1)*100,1),'target':round(target,2) if target else None,'to_target_pct':round((target/px_-1)*100,1) if target else None,'rule':h.get('rule','swing'),'lt200':lt,'stop_mode':mode,'status':status,'fx_note':fxnote,
        'trend_template':bool(tab.trend.get(s,False)) if s in tab.index else None,'rsi':float(tab.rsi.get(s)) if s in tab.index and not np.isnan(tab.rsi.get(s)) else None,
        'earnings':E.get(s,(None,None))[0],'earn_tdays':E.get(s,(None,None))[1],'cycle':cyc.get(s),'history_days':len(x)}
    if h.get('cost_currency')=='EUR' and usd_eur:
        r0=cost_usd/cost; hh['pnl_eur_pct']=round(((px_*usd_eur)/cost-1)*100,1)
    hv[s]=hh
R['holdings']=hv; R['portfolio_total']={'cost_usd':round(tot_cost),'value_usd':round(tot_val),'pnl_usd':round(tot_val-tot_cost),'value_eur':round(tot_val*usd_eur) if usd_eur else None,'value_inr':round(tot_val*usd_inr) if usd_inr else None,'invested_pct_of_account':round(tot_val/ACC*100,1)}
wv={}
for w in P.get('watchlist',[]):
    s=w['ticker']
    if s not in tab.index: wv[s]={'ticker':s,'note':'no data'}; continue
    t=tab.loc[s]; en=E.get(s,(None,None)); eb=en[1] is not None and en[1]<=5
    valid=bool(t.trend and t.pullback and light!='RED' and not eb)
    e_=float(t.close); st=round(e_*(1+RU['stop_pct']/100),2); sh=int(min(RISK/(e_-st),MAXPOS/e_)*half)
    why=[k for k,v in [('trend template',not t.trend),('pullback entry',not t.pullback),('light RED',light=='RED'),('earnings <=5 days',eb)] if v]
    wv[s]={'ticker':s,'close':round(e_,2),'valid_entry':valid,'blocked_by':', '.join(why) or None,'entry':round(e_,2),'stop':st,'target':round(e_*(1+RU['target_pct']/100),2),'shares':sh,'usd':round(sh*e_),'factor':float(t.factor),'rsi':float(t.rsi),'earnings':en[0],'phase':cyc.get(s,{}).get('phase'),'note':w.get('note')}
R['watchlist']=wv
# ---- alerts (built here; sending is a separate CI step, never from this script)
state_f=f"{ROOT}/data/state.json"; st0=json.load(open(state_f)) if os.path.exists(state_f) else {}
today=R['data_date']; sent=st0.get('alerted',{}); sent={k:v for k,v in sent.items() if v>=str((data_date-pd.Timedelta(days=7)).date())}
al=[]
def add(key,msg,prio,once='day'):
    if once=='day' and sent.get(key)==today: return
    if once=='ever' and key in sent: return
    al.append({'key':key,'msg':msg,'priority':prio}); sent[key]=today
pl=st0.get('light')
if pl and pl!=light and light in ('RED','GREEN'): add(f'light:{light}',f'Traffic light {pl} -> {light}','high')
for s,h in hv.items():
    if 'STOP HIT' in h.get('status',''): add(f'stop:{s}',f"{label(s)} closed {h['close']} at/below stop {h['stop']} ({h['stop_mode']}) - review exit in IBKR",'critical')
    elif h.get('target') and h.get('close',0)>=h['target']: add(f'target:{s}',f"{label(s)} past +{RU['target_pct']}% target ({h['pnl_pct']}%): consider selling half, trail rest, stop now {h['stop']}",'normal',once='ever')
    if h.get('earn_tdays') is not None and h['earn_tdays']<=5: add(f'earn:{s}',f"{label(s)} earnings {h['earnings']} in {h['earn_tdays']} trading days",'normal')
lt_prev=st0.get('lt200',{}); lt_now={}
for s,h in hv.items():
    if h.get('lt200') is None: continue
    lt_now[s]=h['lt200']; p=lt_prev.get(s)
    if p=='above' and h['lt200']=='below': add(f'lt200dn:{s}',f"{label(s)} closed {h['close']} below its 200-day average {h['stop']:.2f} (long-term rule) - review in IBKR",'critical',once='none')
    elif p=='below' and h['lt200']=='above': add(f'lt200up:{s}',f"{label(s)} closed {h['close']} back above its 200-day average {h['stop']:.2f} (info)",'normal',once='none')
for s,w in wv.items():
    if w.get('valid_entry'): add(f'watch:{s}',f"Watchlist {label(s)} valid v3 entry ~{w['entry']} stop {w['stop']} target {w['target']} size {w['shares']} sh",'high')
for r in rows:
    tk=r['ticker']; trow=tab.loc[tk]; votes=int(trow.trend)+int(trow.pullback)+int(trow.factor_top20)+int(cyc.get(tk,{}).get('phase') in ('early up','late up'))
    if r['status']=='OK' and votes>=3: add(f'setup:{tk}',f"A-grade setup {label(tk)} entry {r['entry']} stop {r['stop']} target {r['target']} ({votes} tools agree)",'normal')
if R['light']['QQQ_1d_pct']<=-3: add('bigmove:qqq',f"{label('QQQ')} {R['light']['QQQ_1d_pct']}% today",'high')
if (R['light']['VIX'] or 0)>30: add('bigmove:vix',f"VIX {R['light']['VIX']}",'high')
hel_hour=pd.Timestamp.now(tz='Europe/Helsinki').hour; quiet=hel_hour>=23 or hel_hour<7
send=[a for a in al if (not quiet) or a['priority']=='critical']
order={'critical':0,'high':1,'normal':2}; send=sorted(send,key=lambda a:order[a['priority']])
merged=" | ".join(a['msg'] for a in send[:3])
R['alerts']={'generated':now(),'slot':os.environ.get('RUN_SLOT','local'),'quiet_hours_now':quiet,'merged_message':merged or None,'priority':send[0]['priority'] if send else None,
  'held_for_quiet_hours':[a['msg'] for a in al if a not in send],'dropped_over_cap':[a['msg'] for a in send[3:]],'items':al}
json.dump(R['alerts'],open(f"{ROOT}/alerts.json","w"),indent=1)
json.dump({'light':light,'date':today,'alerted':sent,'lt200':{**lt_prev,**lt_now}},open(state_f,"w"))
# ---- why cards (computed data only)
tw=time.time()
SIGALL=(TT&PB).values; VAL=cc.values; NIDX=cc.index; COLS=list(cc.columns)
def outcomes(j):
    v_=VAL[:,j]; idx=np.where(SIGALL[:,j])[0]; out=[]; free=-1
    for i in idx:
        if i<=free or np.isnan(v_[i]): continue
        en=v_[i]; stp=en*(1+RU['stop_pct']/100); mae=0.0; k=i; r=0.0
        for k in range(i+1,min(i+250,len(v_))):
            x=v_[k]
            if np.isnan(x): continue
            r=x/en-1; mae=min(mae,r)
            if r>=RU['breakeven_after_pct']/100: stp=max(stp,en)
            if x<=stp or r>=RU['target_pct']/100 or (k-i>=RU['time_stop_days'] and r<0.05): break
        if k==i: continue
        out.append((r,k-i,mae)); free=k
    return out
ALLOUT={t:outcomes(j) for j,t in enumerate(COLS)}
def stats(lst,since=None):
    if len(lst)<5: return {'n':len(lst),'enough':False,'since':since}
    a=np.array(lst)
    return {'n':len(a),'enough':True,'win_rate_pct':round((a[:,0]>0).mean()*100,1),'avg_return_pct':round(a[:,0].mean()*100,1),
            'worst_drawdown_pct':round(a[:,2].min()*100,1),'median_hold_days':int(np.median(a[:,1])),'since':since}
UNI=stats([o for l in ALLOUT.values() for o in l],str(NIDX[0].date()))
mon=data_date.month
def month_seas(t):
    try:
        m=px[t].Close.dropna().resample('ME').last().pct_change().dropna(); m=m[m.index.month==mon]
        if len(m)<3: return None
        return {'avg_pct':round(m.mean()*100,2),'hit_pct':round((m>0).mean()*100,0),'years':len(m)}
    except Exception: return None
def tag_light(): return {'GREEN':'supports','YELLOW':'neutral','RED':'against'}[light]
def tag_seas(s_):
    if not s_: return 'neutral'
    return 'supports' if s_['avg_pct']>0 and s_['hit_pct']>=55 else ('against' if s_['avg_pct']<0 and s_['hit_pct']<45 else 'neutral')
def tag_phase(p): return 'supports' if p in ('early up','late up') else ('against' if p in ('topping','down') else 'neutral')
def f2(x): return None if x is None or (isinstance(x,float) and np.isnan(x)) else round(float(x),2)
def conditions(t):
    if t not in c.columns: return None
    L_=lambda df: f2(df[t].iloc[-1])
    px0=L_(c); a50,a150,a200=L_(s50),L_(s150),L_(s200); a200p=f2(s200[t].iloc[-22]); a20=L_(s20)
    h52,l52=f2(hi52[t]),f2(lo52[t]); rk=f2(m6rank.get(t)); prev=f2(c[t].iloc[-2])
    vol50=f2(v[t].iloc[-50:].mean()); vl=f2(v[t].iloc[-1])
    def cnd(name,val,ok): return {'name':name,'value':val,'pass':None if ok is None else bool(ok)}
    ok=lambda *xs: None if any(x is None for x in xs) else True
    T=[cnd('Price above 50-day MA',f"{px0} vs {a50}",ok(px0,a50) and px0>a50),
       cnd('Price above 150-day MA',f"{px0} vs {a150}",ok(px0,a150) and px0>a150),
       cnd('Price above 200-day MA',f"{px0} vs {a200}",ok(px0,a200) and px0>a200),
       cnd('50-day > 150-day > 200-day',f"{a50} / {a150} / {a200}",ok(a50,a150,a200) and a50>a150>a200),
       cnd('200-day MA rising over 1 month',f"{a200p} -> {a200}" + (f" ({(a200/a200p-1)*100:+.2f}%)" if ok(a200,a200p) else ''),ok(a200,a200p) and a200>a200p),
       cnd('Within 25% of 52-week high',f"{(px0/h52-1)*100:+.1f}% from {h52}" if ok(px0,h52) else None,ok(px0,h52) and px0>=0.75*h52),
       cnd('At least 30% above 52-week low',f"{(px0/l52-1)*100:+.1f}% from {l52}" if ok(px0,l52) else None,ok(px0,l52) and px0>=1.3*l52),
       cnd('6-month return in top 30% of universe',f"percentile {rk*100:.0f}" if rk is not None else None,ok(rk) and rk>=0.7)]
    P=[cnd('Within 1% of 20-day MA',f"{(px0/a20-1)*100:+.2f}% vs {a20}" if ok(px0,a20) else None,ok(px0,a20) and abs(px0/a20-1)<=0.01),
       cnd('Close above 20-day MA',f"{px0} vs {a20}",ok(px0,a20) and px0>a20),
       cnd('Close above prior close',f"{px0} vs {prev}",ok(px0,prev) and px0>prev),
       cnd('20-day MA above 50-day MA',f"{a20} vs {a50}",ok(a20,a50) and a20>a50)]
    info=[{'name':'Distance to 50-day MA (info)','value':f"{(px0/a50-1)*100:+.1f}%" if ok(px0,a50) else None},
          {'name':'Volume vs 50-day average (info)','value':f"{vl/vol50:.2f}x" if ok(vl,vol50) and vol50 else None}]
    return {'trend':T,'pullback':P,'info':info}
def lt200_history(t):
    x=px[t].Close.dropna(); m=x.rolling(200).mean(); below=(x<m)&m.notna()
    cross=np.where((below & ~below.shift(1,fill_value=False)).values)[0]; xv=x.values; bv=below.values; out=[]
    for i in cross[:-1] if len(cross) and bv[-1] else cross:
        j=next((k for k in range(i+1,len(bv)) if not bv[k]),None)
        r60=xv[i+60]/xv[i]-1 if i+60<len(xv) else None
        out.append(((j-i) if j else None, r60))
    if len(out)<5: return {'n':len(out),'enough':False,'since':str(x.index[0].date())}
    d_=[a for a,_ in out if a is not None]; r_=[b for _,b in out if b is not None]
    return {'n':len(out),'enough':True,'median_days_below':int(np.median(d_)) if d_ else None,'avg_60d_return_pct':round(np.mean(r_)*100,1) if r_ else None,
            'pct_60d_positive':round(np.mean(np.array(r_)>0)*100,0) if r_ else None,'since':str(x.index[0].date())}
WHY={}
card_t=list(dict.fromkeys([r['ticker'] for r in rows]+list(wv)+list(hv)))
for t in card_t:
    ph=cyc.get(t) or (phase(px[t].Close) if t in px else {}); cyc.setdefault(t,{**ph,'fft_days':fft_cycle(px[t].Close) if t in px else None})
    ms=month_seas(t); kind='holding' if t in hv else ('watchlist' if t in wv else 'setup')
    w={'ticker':t,'kind':kind,'conditions':conditions(t),'track_ticker':stats(ALLOUT.get(t,[]),str(max(px[t].index[0],NIDX[0]).date()) if t in px else None),'track_universe':UNI,
       'context':[{'factor':f'Market traffic light {light}','tag':tag_light()},
                  {'factor':(f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][mon-1]} seasonality: avg {ms['avg_pct']:+.2f}%, up {ms['hit_pct']:.0f}% of {ms['years']} years") if ms else 'Month seasonality: not enough history','tag':tag_seas(ms)},
                  {'factor':f"Cycle phase: {ph.get('phase','n/a')} ({ph.get('days','?')} days; FFT ~{cyc[t].get('fft_days') or 'n/a'} trading days)",'tag':tag_phase(ph.get('phase'))}]}
    if t in hv:
        h=hv[t]; w['holding']={k:h.get(k) for k in ('rule','close','cost_usd','pnl_pct','stop','target','stop_mode','status','to_stop_pct','to_target_pct')}
        if h.get('rule')=='long_term_200dma': w['track_rule']=lt200_history(t)
    ttp=all(x_['pass'] for x_ in (w['conditions'] or {}).get('trend',[{'pass':False}]))
    pbp=all(x_['pass'] for x_ in (w['conditions'] or {}).get('pullback',[{'pass':False}]))
    tr=w['track_ticker']; trs=(f"past v3 signals on {label(t)} won {tr['win_rate_pct']}% (n={tr['n']}, avg {tr['avg_return_pct']:+.1f}%)" if tr['enough'] else f"{label(t)} has too few past v3 signals ({tr['n']}) to judge")
    if kind=='holding':
        h=hv[t]
        if h.get('rule')=='long_term_200dma': summ=f"{label(t)} is held under the long-term rule and is {h['status'].split(' is ')[-1].split(';')[0]}; no swing stop applies."
        else: summ=f"{label(t)} is {h['pnl_pct']:+.1f}% vs cost with stop {h['stop']} ({h['stop_mode']}); status: {h['status']}."
    else:
        gate='the RED market light blocks new entries' if light=='RED' else f"the {light} light allows entries"
        summ=f"{label(t)} {'passes' if ttp else 'fails'} the trend template and {'passes' if pbp else 'fails'} the pullback rule; {gate}; {trs}."
    w['summary']=summ; WHY[t]=w
R['why']=WHY; R['why_universe']=UNI
log(f"why cards {len(WHY)} in {time.time()-tw:.1f}s (universe v3 signals since {UNI.get('since')}: n={UNI['n']})")
# ---- charts
plt.rcParams.update({'figure.dpi':110,'font.size':9})
fig,ax=plt.subplots(2,1,figsize=(7,6),sharex=True)
for a,s in zip(ax,['QQQ','SPY']):
    x=C[s].iloc[-250:]; a.plot(x,label=label(s),color='k',lw=1.2); a.plot(sma(C[s],50).iloc[-250:],label='50d',color='tab:orange'); a.plot(sma(C[s],20).iloc[-250:],label='20d',color='tab:blue',lw=.8); a.plot(sma(C[s],200).iloc[-250:],label='200d',color='tab:red',lw=.8); a.legend(loc='upper left'); a.grid(alpha=.3)
ax[0].set_title(f"Traffic light: {light}  (data {R['data_date']})",color={'GREEN':'green','YELLOW':'#b8860b','RED':'red'}[light],fontweight='bold')
fig.tight_layout(); fig.savefig(f"{ROOT}/dashboard/market.png"); plt.close(fig)
fig,a=plt.subplots(figsize=(7,3.6)); a.plot(eq1,label='v3 (plan sizing)'); a.plot(eq2,label='v3 fully invested'); a.plot(qb,label=label('QQQ')+' buy & hold',color='k'); a.plot(sb,label=label('SPY')+' buy & hold',color='grey',lw=.8)
a.set_title('5-year backtest (growth of $1)'); a.legend(); a.grid(alpha=.3); fig.tight_layout(); fig.savefig(f"{ROOT}/dashboard/backtest.png"); plt.close(fig)
fig,a=plt.subplots(figsize=(7,3)); w=.4; m=np.arange(1,13)
a.bar(m-w/2,SE['SPY'].avg_pct.reindex(m),w,label=label('SPY')); a.bar(m+w/2,SE['QQQ'].avg_pct.reindex(m),w,label=label('QQQ')); a.set_xticks(m); a.set_xticklabels(list('JFMAMJJASOND')); a.axhline(0,color='k',lw=.5)
a.set_title('Average return by month, full history (%)'); a.legend(); fig.tight_layout(); fig.savefig(f"{ROOT}/dashboard/seasonality.png"); plt.close(fig)
fig,axs=plt.subplots(2,2,figsize=(7,5))
for a,s in zip(axs.flat,(holds+watch)[:4]):
    x=C[s].dropna().iloc[-250:]; a.plot(x,color='k',lw=1)
    if len(x)>=50: a.plot(sma(C[s].dropna(),50).iloc[-250:],color='tab:orange',lw=.8)
    a.set_title(label(s),fontsize=9); a.tick_params(labelsize=7); import matplotlib.dates as _md; a.xaxis.set_major_locator(_md.AutoDateLocator(minticks=2,maxticks=4)); a.xaxis.set_major_formatter(_md.ConciseDateFormatter(a.xaxis.get_major_locator())); a.grid(alpha=.3)
fig.tight_layout(); fig.savefig(f"{ROOT}/dashboard/holdings.png"); plt.close(fig)
R['runtime_s']=round(time.time()-t0)
json.dump(R,open(f"{ROOT}/results.json","w"),indent=1,default=str)
for f in (f"{ROOT}/data/heartbeat.json",f"{ROOT}/dashboard/heartbeat.json"): json.dump({'last_run':now(),'slot':os.environ.get('RUN_SLOT','local'),'status':'ok','data_date':R['data_date']},open(f,"w"))
log(f"analyze done in {R['runtime_s']}s")
