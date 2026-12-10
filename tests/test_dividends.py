"""Dividends tab (RULES.md 13): growth years / cuts from history, checks, yield-trap flags, buybacks, NSE parsing, rendering."""
import datetime as dt, pandas as pd
import dividends as DV, dividends_view as V
T=dt.date(2026,12,9)
def hist(pay):   # {year: [payments]} -> Series by ex-date
    idx,v=[],[]
    for y,ps in pay.items():
        for k,p in enumerate(ps): idx.append(pd.Timestamp(y,1+2*k,15)); v.append(p)
    return pd.Series(v,index=idx)
INFO={'currentPrice':100.0,'dividendRate':3.0,'dividendYield':3.0,'payoutRatio':0.5,'trailingPE':20.0,'totalCash':50,'totalDebt':80,'marketCap':1000.0,'currency':'USD'}

def test_growth_years_cagr_and_timing_shift_not_a_cut():
    g=DV.growth(hist({y:[0.5+0.05*(y-2015)]*4 for y in range(2015,2027)}),T)
    assert g['years']==10 and g['cagr5']>0 and not g['cut2y']
    shifted={**{y:[1.0+0.01*(y-2018)]*4 for y in range(2018,2026)},2024:[1.06]*3,2025:[1.07]*5}   # 3 then 5 payments: no cut
    assert not DV.growth(hist(shifted),T)['cut2y']

def test_cut_detected():
    assert DV.growth(hist({2022:[1]*4,2023:[1]*4,2024:[1]*4,2025:[0.5]*4,2026:[0.5]*4}),T)['cut2y']

def test_row_checks_hide_bad_yields_and_flag_traps():
    r=DV.row('X',INFO,hist({2024:[0.7]*4,2025:[0.75]*4}),cf_ttm=-50.0,sh_now=95,sh_1y=100,today=T)
    assert r['yield']==3.0 and r['payout']==50.0 and r['net_cash']==-30 and r['buyback_yield']==5.0 and r['shares_chg']==-5.0 and r['shareholder_yield']==8.0 and not r['warn'] and not r['trap']
    assert 'over 25%' in DV.row('X',dict(INFO,dividendYield=30.0,dividendRate=30.0),None,today=T)['warn']
    assert DV.row('X',dict(INFO,payoutRatio=-0.2),None,today=T)['warn']=='negative payout ratio'
    assert 'price missing' in DV.row('X',dict(INFO,currentPrice=None),None,today=T)['warn']
    w=DV.row('X',dict(INFO,dividendYield=4.0),None,today=T)   # 3.0/100 = 3%: 25% apart from 4%
    assert 'apart' in w['warn'] and w['yield'] is None and w['rate'] is None
    t=DV.row('X',dict(INFO,dividendYield=12.0,dividendRate=12.0,payoutRatio=1.4),hist({2023:[1]*4,2024:[1]*4,2025:[0.5]*4}),today=T)
    assert t['trap']==['yield>10%','payout>100%','cut in last 2y']
    assert DV.row('X',dict(INFO,dividendYield=0.03),None,today=T)['yield']==3.0   # old yfinance fraction

def test_parse_nse_offers():
    items=[{'symbol':'TCI','comp':'Transport Corp','subject':'Buy Back','recDate':'09-Oct-2026'},
           {'symbol':'ABC','comp':'ABC Ltd','subject':'Buyback (tender offer) @ Rs 1,500/- per share','recDate':'01-Dec-2026'},
           {'symbol':'OLD','comp':'Old','subject':'Buy Back','recDate':'01-Jan-2025'},{'symbol':'D','comp':'D','subject':'Dividend'}]
    O=DV.parse_nse(items,{'ABC.NS':1200.0}.get,T)
    assert [o['ticker'] for o in O]==['TCI.NS','ABC.NS'] and O[1]['buyback_price']==1500 and O[1]['type']=='tender offer' and O[1]['premium']==25.0 and O[0]['premium'] is None

def tbl(rows,cols,hdr=None,market=None,**kw): return "<table>"+"".join("<tr>"+"".join(f"<td>{r.get(c)}</td>" for c in cols)+"</tr>" for r in rows)+"</table>"
def test_render_guest_hides_holdings_and_warns():
    it={t:DV.row(t,dict(INFO,dividendYield=y,dividendRate=y),None,cf_ttm=-10.0,today=T) for t,y in (('NVDA',3.5),('KO',3.0),('BAD',30.0))}
    D={'items':it,'updated':{'US':'2026-12-09T10:00+00:00'}}
    U=[{'Symbol':t,'Name':t,'Sector':'Consumer Staples'} for t in it]
    g=V.tab(D,U,'US',True,{'NVDA'},tbl)
    assert 'NVDA' not in g and 'KO' in g and 'BAD (yield 30.0% over 25%)' in g and 'warning' in g and 'Buybacks' in g
    assert [r['ticker'] for r in V.rows(D,U,'US',False,{'NVDA'})['div']]==['NVDA','KO']
    s=V.summary_line(D,U,[],True,{'NVDA'},set(),'<button>x</button>'); assert 'KO 3.0%' in s and 'NVDA' not in s
    i=V.tab({'items':{},'india_buybacks':{'status':'limited','offers':[]}},[],'IN',False,set(),tbl); assert 'Limited data' in i

def test_buyback_yield_over_30pct_needs_matching_share_drop():
    r=DV.row('X',INFO,None,cf_ttm=-400.0,sh_now=99,sh_1y=100,today=T)    # 40% buyback yield, shares -1%: hidden
    assert r['buyback_yield'] is None and 'without a matching share-count drop' in r['warn'] and r['yield']==3.0
    assert DV.row('X',INFO,None,cf_ttm=-400.0,sh_now=78,sh_1y=100,today=T)['buyback_yield']==40.0   # shares -22% >= 20%: shown
