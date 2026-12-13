"""Review fix 7: the Fundamentals scorecard covers the whole US swing universe (S&P 500 + Nasdaq-100 + S&P 400), politely fetched."""
import json, datetime as dt
import pandas as pd
import fundamentals as FN, screens as SC, analysts as AN

def test_swing_universe_includes_sp400_not_portfolio_only(tmp_path):
    (tmp_path/'data').mkdir()
    pd.DataFrame({'Symbol':['AAPL','ITT','ARMK','ANT','QQQ1','AAPL'],'Name':['Apple','ITT','Aramark','Anthropic','x','Apple'],'Sector':['IT','Ind','CD','IT','',''],
                  'Index':['NDX/SP500','SP400','SP400','Portfolio','NDX','NDX/SP500']}).to_csv(tmp_path/'data'/'universe.csv',index=False)
    s=[u['Symbol'] for u in SC.swing_us_universe(str(tmp_path))]
    assert s==['AAPL','ITT','ARMK','QQQ1']
    assert [u['Symbol'] for u in SC.us_universe(str(tmp_path))]==['AAPL','QQQ1']   # the screens (Most traded, Analyst upside) keep their universe

def test_fetch_all_chunks_pauses_and_backs_off(monkeypatch):
    monkeypatch.setattr(FN,'CHUNK',2); slept=[]; calls={}
    def fetch(t):
        calls[t]=calls.get(t,0)+1
        if t in ('B','C','D') and calls[t]==1: raise RuntimeError('429')   # rate-limited once
        return ({'x':1},{})
    got,failed=FN.fetch_all(list('ABCDE'),fetch,log=lambda m:None,sleep=slept.append)
    assert sorted(got)==list('ABCDE') and failed==[]
    assert slept.count(FN.PAUSE)>=2 and FN.BACKOFF[0] in slept

def test_fetch_all_no_backoff_for_a_few_dead_tickers():
    slept=[]
    def fetch(t):
        if t=='DEAD': raise KeyError(t)
        return ({},{})
    got,failed=FN.fetch_all(['A','B','DEAD']+[f'T{i}' for i in range(97)],fetch,log=lambda m:None,sleep=slept.append)
    assert failed==['DEAD'] and not any(s in FN.BACKOFF for s in slept)

def test_run_scores_sp400_names(tmp_path,monkeypatch):
    monkeypatch.setattr(FN,'OUT',str(tmp_path/'f.json'))
    monkeypatch.setattr(SC,'swing_us_universe',lambda root=None:[{'Symbol':'AAPL','Name':'Apple','Sector':'IT'},{'Symbol':'ITT','Name':'ITT','Sector':'Industrials'}])
    monkeypatch.setattr(SC,'in_universe',lambda root=None:[])
    monkeypatch.setattr(AN,'load',lambda root=None:{})
    info={'forwardPE':15.0,'marketCap':1e10,'operatingMargins':0.2,'returnOnEquity':0.2,'totalCash':1e9,'totalDebt':5e8,'debtToEquity':40.0}
    FN.run(log=lambda m:None,now=dt.datetime(2026,12,13,tzinfo=dt.timezone.utc),fetch=lambda t:(dict(info),{}),edgar={},sleep=lambda s:None)
    d=json.load(open(tmp_path/'f.json'))
    assert set(d['items'])=={'AAPL','ITT'} and d['universe']['US']==2 and 'sc' in d['items']['ITT']
