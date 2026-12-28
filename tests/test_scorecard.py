import datetime as dt, scorecard as S, edgar_facts as E, nse_holding as NH

def test_bands_spec_thresholds():
    assert S.band('roic_3y',0.22)==5 and S.band('roic_3y',0.11)==2 and S.band('roic_3y',-0.1)==0
    assert S.band('de',0.3)==5 and S.band('de',1.2)==1 and S.band('de',2)==0
    assert S.band('growth_consistency',1.0)==5 and S.band('growth_consistency',0.4)==1
    assert S.band('pledge_pct',0)==5 and S.band('pledge_pct',0.3)==0
    assert S.band('roic_3y',None) is None
    assert S.reason('roic_3y',0.22,5)=='ROIC 3y avg 22.0% (≥ 20.0%) → 5/5'

def _full(v):   # every US measure at value v (as a band input) -> all scored
    c=S.cfg(); return {k:v for a in c['areas']['US'].values() for k in a}

def test_score_rescales_missing_and_verdicts():
    m={'roic_3y':0.25,'roe_3y':0.25,'op_margin_vs_sector':0.2,'fcf_positive':1.0}   # profitability only, all 5/5
    r=S.score(m,'US')
    assert r['score']==100.0 and r['areas']['profitability']==25.0 and r['areas']['growth'] is None
    assert r['incomplete'] and r['verdict']=='Incomplete'       # 4 of 26 scored: over half missing -> plain Incomplete
    m=dict(_full(None),**{'rev_cagr_5y':0.13,'eps_cagr_5y':0.13,'growth_consistency':0.8,'roic_3y':0.17,'roe_3y':0.17,'op_margin_vs_sector':0.06,
        'fcf_positive':0.8,'de':0.5,'interest_coverage':6,'nd_ebitda':0.5,'current_ratio':1.3,'pe_vs_sector':-0.15,'peg':1.1,'ev_ebitda_vs_sector':-0.15,
        'fcf_yield':0.04,'gm_level':0.5,'gm_stability':0.03,'roic_persistence':0.8,'rev_steadiness':0.1,'filing_record':0,'dilution_5y':0.0,
        'roic_trend':0.01,'shareholder_yield':0.04,'upside':0.15})
    r=S.score(m,'US')
    assert not r['incomplete'] and 75<=r['score']<=85 and r['flags']==[]

def test_red_flags_penalty_and_two_high_means_avoid():
    base={'roic_3y':0.25,'roe_3y':0.25,'op_margin_vs_sector':0.2,'fcf_positive':1.0}
    r=S.score(dict(base,sbc_rev=0.2),'US'); assert r['flags']==['sbc_heavy'] and r['score']==73.3   # 0/5 in shareholder returns (25/30 → 83.3) − 10
    r=S.score(dict(base,restatements=1,cash_conversion_5y=0.6),'US')
    assert set(r['flags'])=={'restatement','cash_mismatch'} and r['score']==70.0 and r['verdict']=='Avoid'
    assert S.score(dict(base,cash_conversion_5y=0.6),'IN')['flags']==[]          # India threshold 0.5 (spec)
    r=S.score(dict(base,equity_neg=1,nd_ebitda=4),'US'); assert r['flags']==['negative_equity_debt'] and r['score']==67.1   # ND/EBITDA 4 → 1/5 in health (27/35 → 77.1) − 10
    r=S.score(dict(base,equity_neg=0,nd_ebitda=4),'US'); assert r['flags']==[] and r['notes']==['high_leverage'] and r['score']==77.1   # leverage scored once (health), no penalty
    assert S.score(dict(base,debt_vs_profit_3y=0.5),'US',sector='Utilities')['flags']==[] and S.score(dict(base,debt_vs_profit_3y=0.5),'US')['flags']==['debt_outpacing']
    assert S.score(dict(base,going_concern=1),'US')['flags']==[]   # spec flag kept off: full-text match is not reliable
    r=S.score(dict(base,pledge_pct=0.3),'IN'); assert 'high_pledge' in r['flags']
    assert S.score({'restatements':1,'cash_conversion_5y':0.1},'US')['score'] is None   # nothing scored: no total

def test_financials_drop_debt_measures_and_use_bank_template():
    r=S.score({'roa':0.012,'equity_assets':0.11,'de':5},'US',financial=True)
    assert r['areas']['financial_health']==8.0 and not any('D/E' in w for w in r['why'])

def test_bounds_hold_values():
    n={}; m=S.apply_bounds({'roic_3y':5.0,'de':0.5},n); assert m['roic_3y'] is None and 'held' in n['roic_3y'] and m['de']==0.5

def test_relative_uses_sector_median_or_market():
    rows=[{'sector':'IT','m':{'fpe':x,'op_margin':0.1*x/10,'ev_ebitda':x}} for x in (10,20,30,40,50)]+[{'sector':'EN','m':{'fpe':-5,'op_margin':0.0,'ev_ebitda':None}}]
    S.relative(rows)
    assert rows[0]['m']['pe_vs_sector']==10/30-1 and rows[-1]['m']['pe_vs_sector']==999.0 and rows[-1]['m']['ev_ebitda_vs_sector'] is None
    assert S.band('pe_vs_sector',999.0)==0

def test_share_ratio_is_split_free():
    # FY2023 10-K (pre-split): 2023=99, 2022=100. FY2024 10-K after a 10:1 split restates: 2024=1000, 2023=990
    sd=[['2022-01-01','2022-12-31',100,'2023-02-01'],['2023-01-01','2023-12-31',99,'2024-02-01'],['2022-01-01','2022-12-31',100,'2024-02-01'],
        ['2023-01-01','2023-12-31',990,'2025-02-01'],['2024-01-01','2024-12-31',1000,'2025-02-01']]
    r=S.share_ratio({'shares_dil':sd},'2024-12-31','2022-12-31')
    assert abs(r-(99/100)*(1000/990))<1e-9 and abs(r-1.0)<1e-9   # not 10x

def test_sec_events_parse():
    sub={'filings':{'recent':{'form':['8-K','8-K','NT 10-K','10-K/A','8-K','10-K'],'filingDate':['2026-01-05','2025-03-01','2024-06-01','2024-02-01','2020-01-01','2026-02-01'],
         'items':['4.02,9.01','4.01','','','4.02','']}}}
    assert E.events(sub,'2023-12-10')==[['2024-02-01','amended_10k'],['2024-06-01','late_filing'],['2025-03-01','auditor_change'],['2026-01-05','restatement']]

def test_nse_pledge_parse_and_self_check():
    j={'data':[{'percPromoterShares':'  2.50','percPromoterHolding':' 60.00','totPromoterShares':'25','totPromoterHolding':'1000','shp':'30-Sep-2026'}]}
    assert NH.parse(j)=={'pledge':0.025,'promoter':0.6,'shp':'30-Sep-2026'}
    j['data'][0]['totPromoterShares']='300'; assert NH.parse(j) is None   # 30% by count vs 2.5% stated: held
    assert NH.parse({'data':[]}) is None

def test_us_measures_from_filings():
    def fy(y,v): return [f'{y}-01-01',f'{y}-12-31',v,f'{y+1}-02-15','10-K']
    def bs(y,v): return [None,f'{y}-12-31',v,f'{y+1}-02-15','10-K']
    Y=range(2019,2026)
    fc={'revenue':[fy(y,100*1.1**(y-2019)) for y in Y],'net_income':[fy(y,10*1.1**(y-2019)) for y in Y],'op_income':[fy(y,15*1.1**(y-2019)) for y in Y],
        'pretax':[fy(y,14) for y in Y],'tax':[fy(y,2.8) for y in Y],'cfo':[fy(y,12) for y in Y],'capex':[fy(y,2) for y in Y],'sbc':[fy(y,1) for y in Y],
        'interest':[fy(y,1) for y in Y],'da':[fy(y,5) for y in Y],'equity':[bs(y,100) for y in Y],'gross_profit':[fy(y,60*1.1**(y-2019)) for y in Y],
        'buyback':[fy(y,3) for y in Y],'div':[fy(y,2) for y in Y],
        'shares_dil':[[f'{y}-01-01',f'{y}-12-31',50,f'{y+1}-02-15'] for y in Y]+[[f'{y-1}-01-01',f'{y-1}-12-31',50,f'{y+1}-02-15'] for y in Y],
        'bs':{'LongTermDebt':[[f'{y}-12-31',40,f'{y+1}-02-15'] for y in Y],'CashAndCashEquivalentsAtCarryingValue':[[f'{y}-12-31',20,f'{y+1}-02-15'] for y in Y]}}
    row={'mcap':500,'fpe':20,'peg':1.2,'de':0.4,'upside':10,'checks':{'debt':'ok','cash':'ok'}}
    m,n=S.us_measures(fc,{'totalDebt':40,'totalCash':20},row,[],False,dt.date(2026,6,1))
    assert abs(m['rev_cagr_5y']-0.1)<1e-9 and abs(m['eps_cagr_5y']-0.1)<1e-9 and m['dilution_5y']==0 and m['growth_consistency']==1.0
    assert abs(m['roic_3y']-_roic())<1e-9 and m['interest_coverage']==15*1.1**6 and m['shareholder_yield']==0.01 and m['filing_record']==0
    assert abs(m['fcf_yield']-9/500)<1e-12 and abs(m['cash_conversion_5y']-60/sum(10*1.1**k for k in range(2,7)))<1e-9
    row['checks']['debt']='off'; m,n=S.us_measures(fc,{'totalDebt':40,'totalCash':20},row,None,False,dt.date(2026,6,1))
    assert m.get('roic_3y') is None and 'held' in n['roic_3y'] and m.get('nd_ebitda') is None and 'filing_record' not in m
def _roic():
    return sum(15*1.1**k*0.8/120 for k in (4,5,6))/3


def test_us_spec_bands_and_growth_profile():
    assert S.band('rev_cagr_5y',0.10,market='US')==4 and S.band('rev_cagr_5y',0.10,market='IN')==3
    assert S.band('rev_cagr_5y',0.10,market='US',sector='Information Technology')==3
    assert S.band('nd_ebitda',2.5,market='US')==3 and S.band('shareholder_yield',0.035,market='US')==4 and S.band('sbc_rev',0.06,market='US')==3


def test_roic_nm_for_tiny_invested_capital_and_plain_incomplete():
    m,n={},{}
    S.roic_measures(m,n,[0.2,0.25,0.3,S.NM,0.4,0.5])
    assert 'roic_3y' not in m and n['roic_3y'].startswith('n/m') and 'roic_trend' not in m and 'roic_persistence' not in m
    m,n={},{}; S.roic_measures(m,n,[S.NM,0.1,0.2,0.3,0.2,0.1])
    assert abs(m['roic_3y']-0.2)<1e-12 and m['roic_persistence']==0.6 and 'roic_trend' not in m
    base={'roic_3y':None,'roe_3y':0.25,'op_margin_vs_sector':0.2,'fcf_positive':1.0}
    r=S.score(base,'US',notes={'roic_3y':'n/m: invested capital ≤ 5% of revenue or negative'})
    assert r['areas']['profitability']==25.0 and r['missing'].endswith('/24') and any('ROIC 3y avg: n/m' in w for w in r['why'])
    assert r['verdict']=='Incomplete'                      # 22 of 25 N/A: over half, no grade
    full={k:0.5 for a in S.cfg()['areas']['US'].values() for k in a}
    assert S.score(full,'US')['verdict']!='Incomplete'
def test_nse_holding_soft_block_circuit_breaker():
    class _EmptyResp:
        status_code = 200
        def json(self):
            return {}

    class _FakeSession:
        def __init__(self):
            self.api_calls = 0
        def get(self, url, headers=None, timeout=15):
            if "corporate-pledgedata" in url:
                self.api_calls += 1
            return _EmptyResp()

    sess = _FakeSession()
    logs = []
    tickers = [f"SYM{i}.NS" for i in range(50)]
    out = NH.fetch(tickers, {}, dt.datetime(2026, 12, 28, tzinfo=dt.timezone.utc), log=logs.append, session=sess, sleep=lambda _: None)
    assert out == {}
    assert sess.api_calls == NH.MAX_EMPTY_STREAK == 15
    assert any("stopping early" in m for m in logs)
