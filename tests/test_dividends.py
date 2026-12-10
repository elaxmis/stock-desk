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
    r=DV.row('X',INFO,hist({2024:[0.7]*4,2025:[0.75]*4,2026:[0.75]*4}),cf_ttm=-50.0,sh_now=95,sh_1y=100,today=T)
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

def _pay(*rows): return [(dt.date.fromisoformat(d),v) for d,v in rows]
def test_india_style_payments_are_not_cuts():
    # interim + final of different sizes (Sun Pharma), a one-off extra (HDFC Bank), a special folded into an interim (HUL),
    # an annual ex-date drifting across the year boundary (Titan), a gap in the history (US quarterly payer missing 2 payments)
    assert not DV.cut_in(_pay(('2024-02-09',8.5),('2024-07-12',5.0),('2025-02-06',10.5),('2025-07-07',5.5),('2026-02-05',11.0),('2026-07-07',5.0)),T)
    assert not DV.cut_in(_pay(('2023-05-16',9.5),('2024-05-10',9.75),('2025-06-27',11.0),('2025-07-25',2.5),('2026-06-26',13.0)),T)
    assert not DV.cut_in(_pay(('2023-06-15',22),('2023-11-08',18),('2024-06-14',24),('2024-11-07',29),('2025-06-13',24),('2025-11-06',19),('2026-06-12',22),('2026-11-05',19)),T)
    assert not DV.cut_in(_pay(('2023-07-13',10.0),('2024-06-27',11.0),('2025-07-08',11.0),('2026-07-09',15.0)),T)
    assert not DV.cut_in(_pay(('2025-01-10',1.48),('2025-04-10',1.48),('2025-07-10',1.48),('2026-04-10',1.63),('2026-07-10',1.63),('2026-10-10',1.71),
                              ('2024-01-10',1.29),('2024-04-10',1.29),('2024-07-10',1.29),('2024-10-10',1.48)),T)
    assert not DV.cut_in(_pay(('2023-12-01',0.3),('2023-12-20',3.2),('2024-12-01',0.3),('2024-12-20',3.0),('2025-12-01',0.33),('2025-12-20',1.4),
                              *[(f'{y}-{m:02d}-01',0.33) for y in (2024,2025,2026) for m in (3,6,9)]),T)            # smaller year-end extra (PACCAR): special, not a cut
    assert not DV.cut_in(_pay(('2025-05-30',1.2),('2025-05-30',4.4),('2024-06-07',3.6),('2026-06-05',6.0)),T)        # final + special on one day (Bajaj Finance)

def test_real_cuts_and_suspension_flagged():
    assert DV.cut_in(_pay(('2024-07-05',7.3),('2025-07-04',2.8),('2026-07-03',7.1),('2023-07-07',3.4)),T)            # 7.3 -> 2.8 within 2 years
    assert DV.cut_in(_pay(('2024-02-15',4.5),('2024-08-16',2.75),('2024-11-14',4.5),('2025-02-07',3.25),('2025-08-19',1.25),('2025-11-10',4.5),
                          ('2026-02-09',3.25),('2026-08-13',1.25),('2026-11-06',3.0)),T)                              # interim 4.5 -> 3.0 (Power Grid)
    assert DV.cut_in(_pay(('2023-03-01',1.0),('2024-03-01',1.0),('2025-03-01',1.0)),T)                              # nothing for 15+ months
    assert not DV.cut_in(_pay(('2021-03-01',1.0),('2022-03-01',1.0)),T)                                            # stopped long ago: not "in the last 2 years"
    assert not DV.cut_in(_pay(('2026-03-01',1.0)),T)                                                               # no earlier year to compare
