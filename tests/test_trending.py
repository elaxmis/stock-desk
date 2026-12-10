"""Global trending (RULES.md 15): ticker normalising, score, sanity checks, FX vs ECB, held-back rows, guest leak safety."""
import numpy as np, pandas as pd
import trending as T, trending_view as V, guest_view as GV
def frame(c,vol=1000,end='2026-12-09'):
    c=np.asarray(c,float); return pd.DataFrame({'Close':c,'Volume':np.full(len(c),vol,float)},index=pd.bdate_range(end=end,periods=len(c)))

def test_norm_ticker():
    assert T.norm_ticker('SEHK:\xa05','.HK')=='0005.HK' and T.norm_ticker('OSE: DNB','.OL')=='DNB.OL' and T.norm_ticker('MAERSK B','.CO')=='MAERSK-B.CO'
    assert T.norm_ticker('NOVN','.SW')=='NOVN.SW' and T.norm_ticker('ADS.DE','')=='ADS.DE' and T.norm_ticker('No longer listed','.BR') is None
    assert T.currency('LSEG.L')=='GBp' and T.currency('7203.T')=='JPY' and T.currency('NOKIA.HE')=='EUR'

def test_stats_and_checks():
    ok=T.stats(frame(np.linspace(100,120,260)),'2026-12-09'); assert ok['warn'] is None and ok['below_hi']==0 and ok['m1']>0
    assert '1-day move' in T.stats(frame(list(np.linspace(100,101,259))+[140]),'2026-12-09')['warn']
    assert 'stale' in T.stats(frame(np.linspace(100,120,260),end='2026-11-20'),'2026-12-09')['warn']
    assert 'history' in T.stats(frame(np.linspace(1,2,50)),'2026-12-09')['warn']
    assert 'no volume' in T.stats(frame(np.linspace(100,120,260),vol=0),'2026-12-09')['warn']

def test_score_ranks_momentum_volume_and_high():
    R=[{'ticker':'A','m1':20,'vol_surge':2.0,'close_hi':1.0},{'ticker':'B','m1':-5,'vol_surge':0.8,'close_hi':0.7},{'ticker':'C','m1':5,'vol_surge':1.0,'close_hi':0.9}]
    S=T.score_rows(R); assert [r['ticker'] for r in S]==['A','C','B'] and S[0]['score']==100

def test_fx_checked_against_ecb_and_pence():
    H={p:pd.Series([1.0]) for p in T.FXPAIR.values()}; H['EURGBP=X']=pd.Series([0.85]); H['EURJPY=X']=pd.Series([190.0])
    fx,bad=T.fx_checked(H,{'GBP':0.851,'JPY':175.0})
    assert fx['GBp']==85.0 and 'JPY' in bad and 'JPY' not in fx

def test_build_holds_back_and_keeps_last_good():
    U=[{'ticker':'AAA.DE','name':'Aaa'},{'ticker':'BBB.DE','name':'Bbb'},{'ticker':'7203.T','name':'Toyota'}]
    P={'AAA.DE':frame(np.linspace(100,120,260)),'BBB.DE':frame(list(np.linspace(100,101,259))+[160]),'7203.T':frame(np.linspace(1000,1100,260))}
    old=[{'ticker':'BBB.DE','name':'Bbb','score':80.0,'close':100.0}]
    good,held=T.build(U,P,{'EUR':1.0},{'JPY':'Yahoo EURJPY=X 8.6% from ECB'},old,'2026-12-09T08:00+00:00','2026-12-09')
    assert [r['ticker'] for r in good]==['AAA.DE'] and held[0]['ticker']=='BBB.DE' and held[0]['held'] and held[0]['close']==100.0

def tbl(rows,cols,hdr=None,**k): return "<table>"+"".join("<tr>"+"".join(f"<td>{r.get(c)}</td>" for c in cols)+"</tr>" for r in rows)+"</table>"
def test_guest_safe_no_holdings_and_leak_check():
    D={'updated':'2026-12-09T08:00+00:00','rows':[{'ticker':'NVDA.DE','name':'NVIDIA Corp','currency':'EUR','close':150.0,'eur':150.0,'d1':1,'m1':10,'vol_surge':1.2,'below_hi':0,'score':99},
        {'ticker':'ARM.L','name':'Arm Holdings','currency':'GBp','close':900.0,'eur':10.0,'d1':1,'m1':9,'vol_surge':1.1,'below_hi':1,'score':98},
        {'ticker':'SAP.DE','name':'SAP','currency':'EUR','close':200.0,'eur':200.0,'d1':1,'m1':8,'vol_surge':1.1,'below_hi':2,'score':97}],'held':[]}
    held=['NVDA','ARM','ANT']; names=['NVIDIA','Arm Holdings','Anthropic']
    g=V.render(D,tbl,True,held,names)+V.summary_line(D,'',True,held,names)
    assert 'SAP' in g and GV.leak_check(g,{'ARM':{},'ANT':{}},{'NVDA':{}},{'NVDA':'NVIDIA','ARM':'Arm Holdings','ANT':'Anthropic'}.get)==[]
    assert '<td>1</td><td>SAP.DE' in g     # renumbered, no gap
    assert 'NVDA.DE' in V.render(D,tbl,False,held,names)
