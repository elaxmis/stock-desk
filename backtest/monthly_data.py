"""One-time free download of long monthly price history (Yahoo via yfinance, interval 1mo, adjusted) for the backtest tickers,
so 5-year monthly bases (Breakout watch, RULES.md 11.3) can be found from the first backtest year. The daily cache (bt_data.py)
starts in 2014. Writes bt_cache/monthly/close.parquet and volume.parquet (not committed). Run: python backtest/monthly_data.py"""
import json, os, sys, time
import pandas as pd
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); B=f"{ROOT}/bt_cache"; OUT=f"{B}/monthly"
CHUNK=100; PAUSE=3; BACKOFF=(20,60)
if __name__=='__main__':
    import yfinance as yf
    os.makedirs(OUT,exist_ok=True)
    M=json.load(open(f"{B}/members.json")); tick=sorted({x['ticker'] for lst in M['intervals'].values() for x in lst if os.path.exists(f"{B}/prices/{x['ticker']}.parquet")})
    ys=lambda t:t.replace('.','-')
    C,V={},{}
    todo=list(tick)
    for k in range(len(BACKOFF)+1):
        miss=[]
        for i in range(0,len(todo),CHUNK):
            part=todo[i:i+CHUNK]
            try: d=yf.download([ys(t) for t in part],start='1995-01-01',end='2014-03-01',interval='1mo',auto_adjust=True,progress=False,group_by='ticker',threads=True)
            except Exception: miss+=part; continue
            for t in part:
                try: x=d[ys(t)] if len(part)>1 else d
                except KeyError: miss.append(t); continue
                x=x.dropna(subset=['Close'])
                if len(x): C[t]=x['Close']; V[t]=x['Volume']
                else: miss.append(t)
            time.sleep(PAUSE)
        if not miss or k==len(BACKOFF) or len(miss)<0.05*len(tick): break
        print(f"{len(miss)} missing, retry after {BACKOFF[k]}s",flush=True); time.sleep(BACKOFF[k]); todo=miss
    pd.DataFrame(C).to_parquet(f"{OUT}/close.parquet"); pd.DataFrame(V).to_parquet(f"{OUT}/volume.parquet")
    print(f"monthly history: {len(C)}/{len(tick)} tickers")
