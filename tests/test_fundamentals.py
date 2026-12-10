"""Fundamentals (RULES.md 16): SEC companyfacts parsing (point in time), derived measures, SEC cross-check and hold-back, score, cadence, view."""
import datetime as dt
import edgar_facts as E, fundamentals as F, fundamentals_view as FV

def fact(start,end,val,filed,form='10-K'): return {'start':start,'end':end,'val':val,'filed':filed,'form':form}
RAW={'facts':{'us-gaap':{
    'Revenues':{'units':{'USD':[fact('2023-01-01','2023-12-31',100,'2024-02-10'),fact('2024-01-01','2024-12-31',120,'2025-02-10'),
                                fact('2023-01-01','2023-12-31',101,'2025-02-10'),   # restated a year later: the first-filed 100 stays
                                fact('2025-01-01','2025-06-30',70,'2025-08-01','10-Q'),fact('2024-01-01','2024-06-30',55,'2024-08-01','10-Q')]}},
    'RevenueFromContractWithCustomerExcludingAssessedTax':{'units':{'USD':[fact('2024-01-01','2024-12-31',80,'2025-02-10')]}},   # a partial concept: max wins
    'NetIncomeLoss':{'units':{'USD':[fact('2024-01-01','2024-12-31',12,'2025-02-10')]}},
    'CashAndCashEquivalentsAtCarryingValue':{'units':{'USD':[{'end':'2024-12-31','val':30,'filed':'2025-02-10'},{'end':'2025-06-30','val':40,'filed':'2025-08-01'}]}},
    'LongTermDebtNoncurrent':{'units':{'USD':[{'end':'2025-06-30','val':25,'filed':'2025-08-01'}]}}},
    'dei':{}}}

def test_compact_point_in_time():
    c=E.compact(RAW)
    a=E.annual(c['revenue'])
    assert [x[1] for x in a]==[100,120]                         # first-filed per year; the larger concept wins for 2024
    assert [x[1] for x in E.annual(c['revenue'],'2024-12-31')]==[100]   # not known before its filing date
    assert E.annual(c['revenue'],'2024-01-01')==[]
    assert E.instant(c['cash'])[1]==40 and E.instant(c['cash'],'2025-03-01')[1]==30
    assert E.ttm(c['revenue'])==('2025-06-30',120+70-55)          # FY + YTD - prior YTD

def test_growth_and_cagr():
    assert F.growth(110,100)==10.000000000000009 or abs(F.growth(110,100)-10)<1e-9
    assert F.growth(10,-5) is None and F.growth(None,5) is None    # from a loss base: undefined
    assert abs(F.cagr(133.1,100,3)-10)<1e-6 and F.cagr(-1,100,3) is None

INFO={'forwardPE':20.0,'pegRatio':1.5,'operatingMargins':0.25,'returnOnEquity':0.3,'debtToEquity':50.0,'totalCash':40.0,'totalDebt':25.0,
      'freeCashflow':5.0,'marketCap':1000.0,'beta':1.1,'heldPercentInsiders':0.5,'currency':'USD','financialCurrency':'USD'}
ANN={'revenue':[('2021-12-31',80.0),('2022-12-31',90.0),('2023-12-31',100.0),('2024-12-31',120.0)],'net_income':[('2023-12-31',10.0),('2024-12-31',12.0)]}

def test_derive_units_and_bounds():
    m=F.derive(INFO,ANN,upside=12.0)
    assert m['de']==0.5 and m['op_margin']==25.0 and m['promoter']==50.0 and m['net_cash']==15.0 and m['net_cash_mcap']==1.5
    assert abs(m['rev_yoy']-20)<1e-6 and abs(m['rev_cagr3']-14.4714)<1e-3 and m['ni_cagr3'] is None and m['upside']==12.0
    assert F.derive(dict(INFO,forwardPE=5000.0),ANN)['fpe'] is None          # out of bounds: never shown
    assert F.derive(dict(INFO,financialCurrency='TWD'),ANN)['net_cash_mcap'] is None   # statement and quote currencies differ

def test_balance_definitions():
    bs={'facts':{'us-gaap':{
        'LongTermDebtAndCapitalLeaseObligations':{'units':{'USD':[{'end':'2026-09-30','val':170,'filed':'2026-11-01'}]}},
        'LongTermDebtAndCapitalLeaseObligationsCurrent':{'units':{'USD':[{'end':'2026-09-30','val':7,'filed':'2026-11-01'}]}},
        'LongTermDebtNoncurrent':{'units':{'USD':[{'end':'2024-12-31','val':30,'filed':'2025-02-01'}]}},   # stale concept: ignored
        'OperatingLeaseLiability':{'units':{'USD':[{'end':'2026-09-30','val':10,'filed':'2026-11-01'}]}},
        'CashAndCashEquivalentsAtCarryingValue':{'units':{'USD':[{'end':'2026-09-30','val':50,'filed':'2026-11-01'}]}},
        'ShortTermInvestments':{'units':{'USD':[{'end':'2026-09-30','val':5,'filed':'2026-11-01'}]}}}}}
    b=E.balance(E.compact(bs))
    assert b['date']=='2026-09-30' and b['debt']==177 and 187 in b['debt_opts'] and b['cash']==55 and b['cash_opts']==[50,55]
    assert E.balance(E.compact(bs),'2025-06-01')['date']=='2024-12-31'   # point in time

def test_sec_check_like_for_like_and_sec_fallback():
    c=E.compact(RAW)
    ok,sv,rep=F.sec_check({'revenue':[('2024-12-31',120.0)],'net_income':[('2024-12-31',12.0)]},dict(INFO,totalDebt=25.0,totalCash=40.0),c)
    assert ok['revenue']=='ok' and ok['net_income']=='ok' and rep=={}
    ok,sv,rep=F.sec_check({'revenue':[('2023-12-31',100.0),('2024-12-31',150.0)]},INFO,c)   # Yahoo off: growth rebuilt from the filings
    assert ok['revenue']=='sec' and abs(rep['rev_yoy']-20)<1e-9
    ok,_,rep=F.sec_check({'revenue':[('2024-12-31',150.0)]},INFO,c,financial=True)        # financials: revenue definitions differ -> held
    assert ok['revenue']=='off' and ok['cash']=='n/m' and ok['debt']=='n/m'
    m=F.derive(INFO,ANN); pub,held,sec=F.publish(dict(m,rev_yoy=99.0),{'revenue':'off'},{'rev_yoy':20.0})
    assert pub['rev_yoy']==20.0 and 'rev_yoy' in held and 'rev_cagr3' in held and pub['rev_cagr3'] is None   # last good or nothing
    pub,held,sec=F.publish(m,{'revenue':'sec'},{},{'rev_yoy':20.0,'rev_cagr3':None})
    assert pub['rev_yoy']==20.0 and pub['rev_cagr3'] is None and held==[] and sec==['rev_cagr3','rev_yoy']
    pub,_,_=F.publish(m,{'cash':'n/m'},{},{},financial=True); assert pub['net_cash'] is None and pub['de'] is None

def test_score_ranks_within_market():
    rows=[{'rev_yoy':30,'ni_yoy':30,'rev_cagr3':20,'ni_cagr3':20,'fpe':15,'peg':1,'net_cash_mcap':10,'de':0.1,'op_margin':30,'roe':25,'upside':20},
          {'rev_yoy':-5,'ni_yoy':-20,'rev_cagr3':0,'ni_cagr3':-10,'fpe':-8,'peg':3,'net_cash_mcap':-50,'de':3,'op_margin':2,'roe':1,'upside':-5},
          {}]
    F.score_rows(rows)
    assert rows[0]['score']==100 and rows[1]['score']==0 and rows[2]['score']==50   # all-missing = neutral
    assert sum(F.WEIGHTS.values())==100

def test_refresh_cadence():
    now=dt.datetime(2026,12,10,12,tzinfo=dt.timezone.utc); iso=lambda d:(now-dt.timedelta(days=d)).isoformat()
    assert F.due(None,now)==0 and F.due({'at':iso(2)},now) is None and F.due({'at':iso(8)},now)>=2
    er=(now-dt.timedelta(days=3)).timestamp()
    assert F.due({'at':iso(5),'earn_ts':er},now)==1                      # earnings 3 days ago, fetched before: refresh now
    assert F.due({'at':iso(0),'earn_ts':er},now) is None

def test_view_guest_hides_held_and_marks_held_values():
    it={'AAA':{'ticker':'AAA','market':'US','score':80.0,'rank':1,'of':2,'g_growth':.8,'g_valuation':.5,'g_balance':.5,'g_quality':.5,'g_sentiment':.5,
               'rev_yoy':20.0,'held':['rev_yoy'],'checks':{'revenue':'off'},'at':'2026-12-10'},
        'BBB':{'ticker':'BBB','market':'US','score':20.0,'rank':2,'of':2,'g_growth':.2,'g_valuation':.5,'g_balance':.5,'g_quality':.5,'g_sentiment':.5,'held':[],'checks':{'revenue':'ok'},'at':'2026-12-10'}}
    F_={'items':it,'updated':'2026-12-10T10:00+00:00','counts':{'US':2},'universe':{'US':518}}
    r=FV.rows(F_,'US',True,{'BBB'})
    assert [x['ticker'] for x in r]==['AAA'] and r[0]['rev_yoy_s']=='20.0*' and r[0]['check'].startswith('⚠')
    assert [x['rank_s'] for x in FV.rows(F_,'US',True,{'AAA'})]==['1/1']   # renumbered: no gap or count where a held name was
    tbl=lambda rows,cols,hdr,**k:' '.join(str(x.get('ticker')) for x in rows)
    assert 'BBB' not in FV.tab(F_,'US',True,{'BBB'},tbl) and 'BBB' in FV.tab(F_,'US',False,{'BBB'},tbl)
    assert 'Show / hide' in FV.toggle(F_,['AAA'],'US',False,set(),tbl) and FV.toggle(F_,['ZZZ'],'US',False,set(),tbl)==''


def test_sec_cash_not_substituted_when_a_component_went_missing():
    import edgar_facts as E
    bs={'CashAndCashEquivalentsAtCarryingValue':[['2025-10-26',10,'2025-11-20'],['2026-10-25',29,'2026-12-09']],
        'MarketableSecuritiesCurrent':[['2025-10-26',49,'2025-11-20']],
        'LongTermDebt':[['2026-10-25',32,'2026-12-09']]}
    b=E.balance({'bs':bs})
    assert b['cash']==29 and not b['cash_complete'] and b['debt_complete']
    import fundamentals as F
    res,sv,rep=F.sec_check({},{'totalCash':60,'totalDebt':45,'marketCap':100},{'bs':bs})
    assert res['cash']=='off' and res['debt']=='off' and 'net_cash' not in rep   # never mix or use the incomplete total


def test_cik_map_falls_back_when_sec_sends_a_block_page(tmp_path):
    import edgar_facts as E
    def blocked(u): raise ValueError('block page, not JSON')
    msgs=[]
    m=E.cik_map_cached(blocked,str(tmp_path),msgs.append)
    assert m.get('AAPL')==320193 and 'seed' in msgs[0]            # committed seed
    ok=lambda u:{'0':{'ticker':'AAPL','cik_str':320193},'1':{'ticker':'BRK.B','cik_str':1067983}}
    assert E.cik_map_cached(ok,str(tmp_path),msgs.append)=={'AAPL':320193,'BRK-B':1067983}
    assert E.cik_map_cached(blocked,str(tmp_path),msgs.append)=={'AAPL':320193,'BRK-B':1067983}   # last saved map first
