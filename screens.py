"""Market screens for the dashboard (display only; never used by the rules, the ranking or the alerts). RULES.md 11.
Most traded and Breakout watch from the price cache (data/*.parquet, data/in/*.parquet); Analyst upside from
data/analysts.json (analysts.py). Universes: US = S&P 500 + Nasdaq-100 (deduplicated), India = Nifty 500.
Writes data/screens.json. Pure builders are unit-tested in tests/test_screens.py. Nothing here places orders."""
import datetime as dt, json, os, time
import numpy as np, pandas as pd
ROOT=os.path.dirname(os.path.abspath(__file__)); D=f"{ROOT}/data"; OUT=f"{D}/screens.json"
VOL_DAYS=20          # Most traded: average daily share volume over the last 20 sessions
MIN_ANALYSTS=5       # Analyst upside: at least 5 analysts behind the mean target
# Breakout watch (RULES.md 11.3)
BASE_MIN_MONTHS=60   # base at least 5 years of month-end closes (current month excluded)
BASE_MAX_WIDTH=1.0   # range high at most 2x the range low (width <= 100%)
NEAR_BELOW=15.0      # close at most 15% below the range high ...
NEAR_ABOVE=5.0       # ... or up to 5% above it (a fresh breakout)
TOP_N=50
# Daily breakouts, 60-session base (RULES.md 11.3.1): watchlist only, detection reused from backtest/breakout.py (tested, not adopted)
DAILY_RECENT=10      # breakout day within the last 10 sessions (Manas's rule 1)
DAILY_TOP=30
RE_BREAKOUT_ABOVE=1.03   # tag: level > 3% above every close of the year before it (ending 20 sessions earlier) = re-breakout after a pullback
def tv_url(ticker,market):
    """TradingView chart link (link only; no TradingView data is fetched). India: NSE:SYMBOL; US: symbol page (exchange not stored)."""
    t=str(ticker)
    if market=='IN' or t.endswith('.NS'): return f"https://www.tradingview.com/chart/?symbol=NSE:{t.removesuffix('.NS')}"
    return f"https://www.tradingview.com/symbols/{t.replace('-','.')}/"
DAILY_NOTE=("Watchlist only. Tested 13 Dec 2026, not adopted: over 10 years about 1 in 7 reached +10% and the average trade lost ~0.2% "
            "after costs. Check news and fundamentals first.")
def _load_breakout_rule():
    import importlib.util
    sp=importlib.util.spec_from_file_location('breakout_rule',f"{ROOT}/backtest/breakout.py"); m=importlib.util.module_from_spec(sp); sp.loader.exec_module(m)
    return m
BO=_load_breakout_rule()

def us_universe(root=ROOT):
    u=pd.read_csv(f"{root}/data/universe.csv"); u=u[u.Index.astype(str).str.contains('SP500|NDX')]
    return u.drop_duplicates('Symbol')[['Symbol','Name','Sector']].fillna('').to_dict('records')
def swing_us_universe(root=ROOT):
    """The whole US swing universe (S&P 500 + Nasdaq-100 + S&P 400 index members; portfolio-only names excluded), for the Fundamentals scorecard (review fix 7)."""
    u=pd.read_csv(f"{root}/data/universe.csv"); u=u[u.Index.astype(str).str.contains('SP500|NDX|SP400')]
    return u.drop_duplicates('Symbol')[['Symbol','Name','Sector']].fillna('').to_dict('records')
def in_universe(root=ROOT):
    u=pd.read_csv(f"{root}/data/in/universe.csv"); u=u[u.Index.astype(str)!='Portfolio']
    return u.drop_duplicates('Symbol')[['Symbol','Name','Sector']].fillna('').to_dict('records')

def traded(df,days=VOL_DAYS):
    """Volume stats from a daily OHLCV frame: avg share volume (last `days`), latest volume, avg traded value, close."""
    d=df.dropna(subset=['Close']).tail(days)
    if len(d)<min(days,5) or d['Volume'].fillna(0).sum()<=0: return None
    v=d['Volume'].fillna(0)
    return {'avg_vol':int(v.mean()),'last_vol':int(v.iloc[-1]),'avg_value':float((d['Close']*v).mean()),'close':round(float(d['Close'].iloc[-1]),2)}

def breakout(df):
    """Long flat base and price near its top (RULES.md 11.3); None when the stock does not qualify.
    Base = the longest run of month-end closes ending last month whose high/low stays within BASE_MAX_WIDTH (>= 5 years)."""
    c=df['Close'].dropna(); c=c[c>0]   # bad zero/negative prints in old Yahoo history
    if len(c)<260: return None
    m=c.resample('ME').last().dropna()
    if len(m) and m.index[-1].to_period('M')==c.index[-1].to_period('M'): m=m.iloc[:-1]   # current (incomplete) month out
    if len(m)<BASE_MIN_MONTHS: return None
    v=m.values[::-1]; w=np.maximum.accumulate(v)/np.minimum.accumulate(v)-1
    ok=np.where(w<=BASE_MAX_WIDTH)[0]; L=int(ok.max())+1 if len(ok) else 0
    if L<BASE_MIN_MONTHS: return None
    base=m.iloc[-L:]; hi,lo=float(base.max()),float(base.min()); px=float(c.iloc[-1])
    vs_hi=(px/hi-1)*100
    if not (-NEAR_BELOW<=vs_hi<=NEAR_ABOVE): return None
    sma50=float(c.tail(50).mean())
    if px<=sma50: return None
    vol=df['Volume'].dropna()
    v50,v250=float(vol.tail(50).mean() or 0),float(vol.tail(250).mean() or 0)
    vr=v50/v250 if v250>0 else 1.0
    yrs=np.arange(L)/12; drift=float(np.polyfit(yrs,np.log(base.values),1)[0]*100)   # %/year trend of the base (log fit)
    width=(hi/lo-1)*100; years=L/12
    near=40*(1-max(0.0,-vs_hi)/NEAR_BELOW); narrow=25*(1-width/(BASE_MAX_WIDTH*100))
    length=15*min(1.0,(years-5)/5); volp=20*min(1.0,max(0.0,(vr-1)/0.5))
    return {'years':round(years,1),'range_lo':round(lo,2),'range_hi':round(hi,2),'width_pct':round(width,1),'below_hi_pct':round(-vs_hi,1),
            'drift_pct_yr':round(drift,1),'vol_ratio':round(vr,2),'close':round(px,2),'sma50':round(sma50,2),'score':round(near+narrow+length+volp,1)}

def daily(df,recent=DAILY_RECENT,p=None):
    """Latest 60-session base breakout (backtest/breakout.py rules) within the last 'recent' sessions that has not failed since;
    None otherwise. Confirmed = 2 closes after the breakout day held (no failure); pending = fewer than 2 so far. Display only."""
    p=p or BO.P()
    d=df.dropna(subset=['Close']); d=d[d['Close']>0].tail(400)
    if len(d)<p.look+200: return None
    O,C,V=(d[[k]].astype('float64').rename(columns={k:'X'}) for k in ('Open','Close','Volume'))
    sg=BO.signals(O,C,V,p); hits=np.flatnonzero(sg['brk']['X'].to_numpy()); n=len(d)
    if not len(hits) or n-1-hits[-1]>=recent: return None
    b=int(hits[-1]); lvl=float(sg['lvl']['X'].iloc[b]); c=C['X'].to_numpy(); below=0
    for k in range(b+1,n):
        failed,below=BO.fail_step(c[k],lvl,below,p)
        if failed: return None
    after=n-1-b; vr=float(sg['vr']['X'].iloc[b]); px=float(c[-1])
    ld=b-p.look+int(np.argmax(c[b-p.look:b])); prior=c[max(0,ld-250):max(0,ld-20)]   # the level day, and the year before it
    # re-breakout: the level was itself a fresh high (>3% above the prior year's closes) made in an advance, then a pullback/pause;
    # first breakout: the level is the top of a base the stock had already been trading under
    pattern='re-breakout after pullback' if len(prior)>=100 and lvl>RE_BREAKOUT_ABOVE*float(prior.max()) else 'first breakout from base'
    return {'date':str(d.index[b].date()),'level':round(lvl,2),'close':round(px,2),'above_pct':round((px/lvl-1)*100,1),'vol_x':round(vr,2),
            'grade':'A' if vr>=p.vol_a else 'B','gap':bool(sg['gap']['X'].iloc[b]),'confirmed':after>=p.confirm_days,
            'state':'confirmed' if after>=p.confirm_days else f'pending ({after}/{p.confirm_days} closes)','buy_max':round(lvl*(1+p.max_ext),2),
            'fail_level':round(lvl*p.tol,2),'sessions_ago':after,'data_date':str(d.index[-1].date()),'pattern':pattern}

def daily_key(r): return (not r['confirmed'],r['grade']!='A',-r['vol_x'])   # confirmed first, then A-grade, then volume multiple

def upside_rows(universe,A,min_n=MIN_ANALYSTS):
    """Universe names with a mean target from >= min_n analysts, best % upside first."""
    out=[]
    for u in universe:
        a=(A or {}).get(u['Symbol'])
        if a and a.get('upside_pct') is not None and (a.get('n') or 0)>=min_n:
            out.append({'ticker':u['Symbol'],'name':u.get('Name'),'sector':u.get('Sector'),'close':a.get('close'),'upside_pct':a['upside_pct'],'n':a['n'],'mean':a.get('mean')})
    return sorted(out,key=lambda r:-r['upside_pct'])

def build(universe,load,market):
    """{'traded': all names by avg volume, 'breakout': top TOP_N by score, 'n': universe size, 'missing': no price data}."""
    tr,bo,dy,miss=[],[],[],[]
    for u in universe:
        s=u['Symbol']
        try: df=load(s)
        except Exception: df=None
        if df is None or len(df)==0: miss.append(s); continue
        base={'ticker':s,'name':u.get('Name') or None,'sector':u.get('Sector') or None}
        t=traded(df)
        if t: tr.append({**base,**t})
        b=breakout(df)
        if b: bo.append({**base,**b})
        try: dd=daily(df)
        except Exception: dd=None
        if dd: dy.append({**base,**dd})
    tr.sort(key=lambda r:-r['avg_vol']); bo.sort(key=lambda r:-r['score']); dy.sort(key=daily_key)
    return {'market':market,'n':len(universe),'missing':miss,'traded':tr,'breakout':bo[:TOP_N],'breakout_qualified':len(bo),
            'daily':dy[:DAILY_TOP],'daily_found':len(dy)}

def _loader(folder):
    def f(s):
        p=f"{folder}/{s.replace('^','_')}.parquet"
        return pd.read_parquet(p) if os.path.exists(p) else None
    return f

if __name__=='__main__':
    from common import log
    t0=time.time(); res={'built_local':dt.datetime.now().strftime('%Y-%m-%d %H:%M')}
    for mk,uni,folder in (('US',us_universe,D),('IN',in_universe,f"{D}/in")):
        try: res[mk]=build(uni(),_loader(folder),mk); r=res[mk]; log(f"screens {mk}: {len(r['traded'])}/{r['n']} traded, {r['breakout_qualified']} breakout bases, {r['daily_found']} daily breakouts, {len(r['missing'])} no data")
        except Exception as ex: log(f"screens {mk} failed: {type(ex).__name__}: {ex}")
    json.dump(res,open(OUT,'w')); log(f"screens written in {time.time()-t0:.0f}s")
