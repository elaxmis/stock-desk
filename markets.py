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
            'below_ath':round(-g('ath_change_percentage'),2) if g('ath_change_percentage') is not None else None,'source':'CoinGecko'}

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

def fetch(old,now,log=print,get_json=None,hist=_hist):
    import requests
    get_json=get_json or (lambda url,params: requests.get(url,params=params,timeout=20,headers={'User-Agent':'stock-desk (free public API)'}).json())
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
    def tbl(name,rows,order=None):
        o=old.get(name) or {}; order=order or [r['id'] for r in rows]+[r['id'] for r in o.get('rows',[]) if r['id'] not in {x['id'] for x in rows}]
        R=merge(o.get('rows'),rows,now,order); return {'updated':now if rows else o.get('updated'),'rows':R}
    return {'usdinr':usdinr,'eurusd':eurusd,'metals':tbl('metals',met,[m[0] for m in METALS]),'fx':tbl('fx',fx,[f[0] for f in FX]),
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
