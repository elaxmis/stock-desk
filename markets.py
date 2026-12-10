"""Metals & FX tab data (display only; never used by the rules, the ranking or the alerts). RULES.md 12.
Free sources, no keys: Yahoo Finance via yfinance (metal futures, FX pairs, crypto fallback) and the CoinGecko public API
(crypto markets). Runs every pipeline run. A failed item keeps its last good row with its own timestamp ('at'); if it never
had one it is missing ('–'). Writes data/markets.json. Pure builders are unit-tested in tests/test_markets.py."""
import datetime as dt, json, os, time
import pandas as pd
ROOT=os.path.dirname(os.path.abspath(__file__)); OUT=f"{ROOT}/data/markets.json"
OZ_G=31.1035   # grams per troy ounce
METALS=[('gold','Gold','GC=F','troy oz'),('silver','Silver','SI=F','troy oz'),('platinum','Platinum','PL=F','troy oz'),
        ('palladium','Palladium','PA=F','troy oz'),('copper','Copper','HG=F','lb'),('aluminium','Aluminium','ALI=F','metric ton')]
# code, Yahoo pair giving INR per 1 unit (None = derived), units shown (JPY per 100)
FX=[('USD','USDINR=X',1),('EUR','EURINR=X',1),('GBP','GBPINR=X',1),('JPY','JPYINR=X',100),('CNY',None,1),('AED','AEDINR=X',1),
    ('SGD','SGDINR=X',1),('CHF','CHFINR=X',1),('AUD','AUDINR=X',1),('CAD','CADINR=X',1)]
EURX=[('EUR/USD','EURUSD=X'),('EUR/INR','EURINR=X')]
CRYPTO_N=11    # Bitcoin plus the next 10 by market cap, stablecoins and $1-pegged tokens left out
CG="https://api.coingecko.com/api/v3/coins/markets"
# ---- data checks (RULES.md 12.1): nothing is published unless it passes ----
ECB_URL="https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
GOLDAPI="https://api.gold-api.com/price/{}"          # free spot, no key (second source for precious metals)
SPOT={'gold':'XAU','silver':'XAG','platinum':'XPT','palladium':'XPD'}   # copper/aluminium: COMEX vs spot differ by design -> bounds + previous value only
TOL={'metals':1.5,'fx':1.5,'eur':1.5,'crypto':3.0}   # max % gap to the second source
MOVE={'metals':15.0,'fx':15.0,'eur':15.0,'crypto':40.0}   # max 1-day move %
PREV_TOL={'metals':15.0}   # no second source: max % gap to the last good value
UNITS={'gold':(500,20000),'silver':(5,500),'platinum':(200,10000),'palladium':(200,10000),'copper':(1,30),'aluminium':(500,10000)}   # USD per oz / lb / metric ton
STALE_TDAYS=3
AED_PEG=3.6725
STABLE_IDS={'tether','usd-coin','usds','dai','ethena-usde','first-digital-usd','paypal-usd','true-usd','ripple-usd','global-dollar','usd1-wlfi','binance-usd','frax','tether-gold','pax-gold'}

def changes(close,high=None,low=None):
    """Last close, 1-day / 1-week / 1-month / 1-year % change (calendar lookback: last close on or before 7 / 30 / 365 days ago),
    52-week high and low (daily highs/lows when given) and % below the 52-week high. None when there is no data."""
    c=close.dropna(); c=c[c>0]
    if len(c)<2: return None
    t=c.index[-1]; last=float(c.iloc[-1])
    def back(days):
        s=c[c.index<=t-pd.Timedelta(days=days)]
        return round((last/float(s.iloc[-1])-1)*100,2) if len(s) else None
    y=t-pd.Timedelta(days=365)
    hi=(high if high is not None else c).dropna(); lo=(low if low is not None else c).dropna()
    hi=hi[hi.index>y]; lo=lo[(lo.index>y)&(lo>0)]
    h=max(float(hi.max()) if len(hi) else last,last); l=min(float(lo.min()) if len(lo) else last,last)
    return {'price':last,'d1':round((last/float(c.iloc[-2])-1)*100,2),'w1':back(7),'m1':back(30),'y1':back(365),
            'hi52':h,'lo52':l,'below_hi':round((1-last/h)*100,2),'date':str(t.date())}

def metal_row(key,name,unit,ch,usdinr):
    """USD price in its native unit, then INR; gold INR per 10 g and silver INR per kg (from the troy ounce)."""
    r={'id':key,'item':name,'unit':unit,**ch,'inr':ch['price']*usdinr if usdinr else None}
    if usdinr and key=='gold': r['inr_local']=ch['price']*usdinr/OZ_G*10; r['local_unit']='10 g'
    if usdinr and key=='silver': r['inr_local']=ch['price']*usdinr/OZ_G*1000; r['local_unit']='kg'
    return r

def pick_crypto(coins,n=CRYPTO_N):
    """Top n by market cap from CoinGecko rows, without stablecoins (known ids, or price within $0.90-1.10 that moved < 5% in a year)."""
    out=[]
    for c in sorted(coins,key=lambda x:x.get('market_cap_rank') or 10**9):
        p=c.get('current_price') or 0; y=c.get('price_change_percentage_1y_in_currency')
        if c.get('id') in STABLE_IDS or (0.9<=p<=1.1 and (y is None or abs(y)<5)): continue
        out.append(c)
        if len(out)==n: break
    return out

def crypto_row(c,eurusd,usdinr):
    """One CoinGecko markets row (vs USD) -> prices in EUR / USD / INR, cap, volume, changes, % below the all-time high."""
    p=c['current_price']; g=lambda k:c.get(k)
    return {'id':c['id'],'item':f"{c.get('name')} ({str(c.get('symbol','')).upper()})",'symbol':str(c.get('symbol','')).upper(),'price':p,
            'eur':p/eurusd if eurusd else None,'inr':p*usdinr if usdinr else None,'mcap':g('market_cap'),'vol24':g('total_volume'),
            'd1':g('price_change_percentage_24h_in_currency') if g('price_change_percentage_24h_in_currency') is not None else g('price_change_percentage_24h'),
            'w1':g('price_change_percentage_7d_in_currency'),'m1':g('price_change_percentage_30d_in_currency'),'y1':g('price_change_percentage_1y_in_currency'),
            'below_ath':round(-g('ath_change_percentage'),2) if g('ath_change_percentage') is not None else None,'source':'CoinGecko','date':(g('last_updated') or '')[:10] or None}

def check(r,kind,ref=None,ref_src=None,prev=None,today=None):
    """None when row r may be published, else the reason. Zero/negative/NaN price, wrong unit range (metals), 1-day move over
    MOVE, quote more than STALE_TDAYS trading days old, more than TOL % from the second source (or, without one, PREV_TOL % from the last good value)."""
    p=r.get('price')
    if p is None or not isinstance(p,(int,float)) or p!=p or p<=0: return 'price missing, zero or negative'
    lo,hi=UNITS.get(r.get('id'),(None,None)) if kind=='metals' else (None,None)
    if lo and not lo<=p<=hi: return f"price {p:,.2f} outside {lo:,}-{hi:,} USD per {r.get('unit')} (wrong unit?)"
    d1=r.get('d1')
    if d1 is not None and abs(d1)>MOVE[kind]: return f"1-day move {d1:+.1f}% over the {MOVE[kind]:g}% bound"
    if r.get('date') and today is not None:
        import numpy as np
        n=int(np.busday_count(str(r['date'])[:10],str(today)[:10]))
        if n>STALE_TDAYS: return f"quote from {str(r['date'])[:10]} ({n} trading days old)"
    if ref:
        gap=abs(p/ref-1)*100
        if gap>TOL[kind]: return f"{gap:.1f}% from {ref_src} ({ref:,.4g}), over {TOL[kind]:g}%"
    elif prev and prev.get('price') and kind in PREV_TOL:
        gap=abs(p/prev['price']-1)*100
        if gap>PREV_TOL[kind]: return f"{gap:.1f}% from the last good value, over {PREV_TOL[kind]:g}%"
    return None
def ecb_refs(xml):
    """ECB daily reference rates XML -> second-source values for our rows: INR per unit (JPY per 100), EUR/USD, EUR/INR."""
    import re
    R={c:float(v) for c,v in re.findall(r"currency='([A-Z]{3})' rate='([\d.]+)'",xml)}; R['EUR']=1.0
    if 'INR' not in R: return {},None
    inr=R['INR']; out={('fx',c):inr/R[c]*(100 if c=='JPY' else 1) for c in ('USD','EUR','GBP','JPY','CNY','SGD','CHF','AUD','CAD') if c in R}
    if 'USD' in R: out[('fx','AED')]=inr/R['USD']/AED_PEG; out[('eur','EUR/USD')]=R['USD']
    out[('eur','EUR/INR')]=inr
    d=re.search(r"time='([\d-]+)'",xml); return out,(d.group(1) if d else None)
def apply_checks(name,rows,old_rows,refs,src,today):
    """(rows that pass, {id: reason}) for one table."""
    prev={r['id']:r for r in old_rows or []}; ok,bad=[],{}
    for r in rows:
        why=check(r,name,refs.get((name,r['id'])),src.get((name,r['id'])),prev.get(r['id']),today)
        (bad.__setitem__(r['id'],why) if why else ok.append(r))
    return ok,bad

def merge(old_rows,new_rows,now,order):
    """New rows stamped now; items that failed keep their last good row (with its old 'at'). Order follows `order` (ids)."""
    old={r['id']:r for r in old_rows or []}; new={r['id']:dict(r,at=now) for r in new_rows}
    out=[new.get(k) or old.get(k) for k in order]; return [r for r in out if r]

def _hist(tickers,period='13mo'):
    import yfinance as yf
    d=None
    for k in range(3):
        try: d=yf.download(tickers,period=period,auto_adjust=False,group_by='ticker',progress=False,threads=True); break
        except Exception: time.sleep(10*(k+1))
    out={}
    for s in tickers:
        try:
            x=d[s].dropna(how='all') if d is not None and s in d.columns.get_level_values(0) else None
            if x is not None and len(x): out[s]=x
        except Exception: pass
    return out
def _ch(H,s): return changes(H[s]['Close'],H[s].get('High'),H[s].get('Low')) if s in H else None

def fetch(old,now,log=print,get_json=None,hist=_hist,get_text=None):
    import requests
    get_json=get_json or (lambda url,params: requests.get(url,params=params,timeout=20,headers={'User-Agent':'stock-desk (free public API)'}).json())
    get_text=get_text or (lambda url: requests.get(url,timeout=25,headers={'User-Agent':'Mozilla/5.0 (stock-desk; free public data)'}).text)
    H=hist([m[2] for m in METALS]+[f[1] for f in FX if f[1]]+['USDCNY=X','EURUSD=X'])
    usd=_ch(H,'USDINR=X'); usdinr=usd['price'] if usd else (old.get('usdinr'))
    eu=_ch(H,'EURUSD=X'); eurusd=eu['price'] if eu else old.get('eurusd')
    met=[metal_row(k,n,u,_ch(H,s),usdinr) for k,n,s,u in METALS if _ch(H,s)]
    fx=[]
    for code,pair,units in FX:
        if pair: ch=_ch(H,pair)
        else:   # CNY: Yahoo's CNYINR pair has almost no history, so INR per CNY = USDINR / USDCNY
            try: ch=changes(H['USDINR=X']['Close']/H['USDCNY=X']['Close'])
            except Exception: ch=None
        if ch:
            k=units; fx.append({'id':code,'item':f"{code}/INR"+(f" (per {units})" if units>1 else ''),**{a:(v*k if a in('price','hi52','lo52') else v) for a,v in ch.items()},'units':units,'source':pair or 'USDINR=X / USDCNY=X'})
    eur=[{'id':n,'item':n,**_ch(H,s),'source':s} for n,s in EURX if _ch(H,s)]
    cr=[]
    try:
        coins=get_json(CG,{'vs_currency':'usd','order':'market_cap_desc','per_page':40,'page':1,'price_change_percentage':'24h,7d,30d,1y'})
        if not isinstance(coins,list): raise ValueError(str(coins)[:80])
        cr=[crypto_row(c,eurusd,usdinr) for c in pick_crypto(coins)]
    except Exception as ex:
        log(f"markets: CoinGecko failed ({type(ex).__name__}); Yahoo fallback")
        syms=[r['symbol'] for r in (old.get('crypto',{}).get('rows') or [])] or ['BTC','ETH','XRP','BNB','SOL','TRX','DOGE','ADA']
        Y=hist([f"{s}-USD" for s in syms],period='max')
        for r0,s in zip(old.get('crypto',{}).get('rows') or [{'id':s.lower(),'item':s} for s in syms],syms):
            c=Y.get(f"{s}-USD")
            if c is None: continue
            ch=changes(c['Close']); ath=float(c['Close'].max())
            cr.append({'id':r0['id'],'item':r0.get('item',s),'symbol':s,'price':ch['price'],'eur':ch['price']/eurusd if eurusd else None,'inr':ch['price']*usdinr if usdinr else None,
                       'mcap':None,'vol24':None,'d1':ch['d1'],'w1':ch['w1'],'m1':ch['m1'],'y1':ch['y1'],'below_ath':round((1-ch['price']/ath)*100,2),'source':f'Yahoo {s}-USD'})
    # second sources: ECB reference rates (FX), gold-api.com spot (precious metals), Yahoo COIN-USD (crypto from CoinGecko)
    refs,src={},{}
    try:
        xml=get_text(ECB_URL); er,edate=ecb_refs(xml); refs.update(er); src.update({k:f"ECB {edate}" for k in er})
    except Exception as ex: log(f"markets: ECB check source failed ({type(ex).__name__})")
    for k,sym in SPOT.items():
        try: refs[('metals',k)]=float(get_json(GOLDAPI.format(sym),None)['price']); src[('metals',k)]=f"gold-api.com {sym} spot"
        except Exception: pass
    if cr and cr[0].get('source')=='CoinGecko':
        try:
            Y=hist([f"{r['symbol']}-USD" for r in cr],period='5d')
            for r in cr:
                y=Y.get(f"{r['symbol']}-USD")
                if y is not None and len(y['Close'].dropna()): refs[('crypto',r['id'])]=float(y['Close'].dropna().iloc[-1]); src[('crypto',r['id'])]=f"Yahoo {r['symbol']}-USD"
        except Exception: pass
    today=dt.datetime.fromisoformat(now).date()
    def tbl(name,rows,order=None):
        o=old.get(name) or {}; order=order or [r['id'] for r in rows]+[r['id'] for r in o.get('rows',[]) if r['id'] not in {x['id'] for x in rows}]
        good,bad=apply_checks(name,rows,o.get('rows'),refs,src,today)
        R=merge(o.get('rows'),good,now,order); have={r['id'] for r in R}
        R+=[{'id':i,'item':next(r['item'] for r in rows if r['id']==i)} for i in bad if i not in have]   # failed and no last good value: '–'
        R=[dict(r,warn=bad[r['id']]) if r['id'] in bad else {k:v for k,v in r.items() if k!='warn'} for r in R]
        R.sort(key=lambda r:order.index(r['id']) if r['id'] in order else 99)
        checked=sum(1 for r in good if (name,r['id']) in refs)
        for i,w in bad.items(): log(f"markets {name} {i}: not published ({w})")
        return {'updated':now if good else o.get('updated'),'rows':R,'status':'warning' if bad else 'checked','warnings':bad,'cross_checked':checked}
    import euribor as EB
    try: eb=EB.fetch(old.get('euribor'),now,get_text=get_text,log=log)
    except Exception as ex: log(f"markets: euribor failed ({type(ex).__name__})"); eb=old.get('euribor')
    return {'euribor':eb,'usdinr':usdinr,'eurusd':eurusd,'metals':tbl('metals',met,[m[0] for m in METALS]),'fx':tbl('fx',fx,[f[0] for f in FX]),
            'eur':tbl('eur',eur,[n for n,_ in EURX]),'crypto':tbl('crypto',cr,[r['id'] for r in cr] if cr else None)}

if __name__=='__main__':
    from common import log
    t0=time.time()
    try: old=json.load(open(OUT))
    except Exception: old={}
    try:
        now=dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes')
        M=fetch(old,now,log=log); json.dump(M,open(OUT,'w'),indent=0)
        log(f"markets: metals {len(M['metals']['rows'])}, fx {len(M['fx']['rows'])}, eur {len(M['eur']['rows'])}, crypto {len(M['crypto']['rows'])} in {time.time()-t0:.0f}s")
    except Exception as ex: log(f"markets failed: {type(ex).__name__}: {ex}")
