"""Recovery watch table (RULES.md 9): each criterion, missing data fails, ordering, and the guest leak guard."""
import datetime as dt, numpy as np, pandas as pd
import recovery as RC, guest_view as GV
C=dict(RC.DEFAULTS)
def series(vals): return pd.Series(vals,index=pd.bdate_range('2025-01-01',periods=len(vals)),dtype=float)
def recovering():   # 200 -> 60 crash, then a steady climb to ~85: 57% below the high, trending up
    return series(list(np.linspace(150,200,60))+list(np.linspace(200,60,150))+list(np.linspace(60,85,60)))
GOOD_M={'eps_ttm':4.0,'pe':20.0,'fwd_eps':5.0,'rev_q_yoy':3.0,'rev_yoy':8.0,'rev_src':'TTM','eps_now':4.0,'eps_prev':3.5,'eps_src':'TTM','eps_yoy':14.3,
        'rev_4q_up':True,'net_cash':1e9,'current_ratio':2.0,'debt_to_equity':0.3,'fcf':5e8}
NEWS_OK={'tag':'neutral','reason':None,'reasons':[]}

def test_below_high_and_split_guard():
    p=RC.price_facts(recovering(),C); assert p['below_hi_pct']>=50 and RC.c_below_high(p,C)[0]
    assert not RC.c_below_high(dict(p,below_hi_pct=40.0),C)[0]
    ok,why=RC.c_below_high(dict(p,worst_day_pct=-50.0),C); assert not ok and 'n/a' in why
def test_trend_up_pass_and_fail():
    p=RC.price_facts(recovering(),C); assert RC.c_trend_up(p,C)[0]
    falling=RC.price_facts(series(list(np.linspace(200,60,270))),C); ok,why=RC.c_trend_up(falling,C)
    assert not ok and '50-day falling' in why and 'no higher low' in why
    assert RC.c_trend_up(dict(p,above_lo_pct=10.0),C)==(False,'only +10% off the low')
    assert RC.c_trend_up(RC.price_facts(series([10.0]*30),C),C)[1].startswith('n/a')
def test_news_tags():
    assert RC.c_news({'tag':'positive'},C)[0] and RC.c_news(NEWS_OK,C)[0]
    for t in ('bad','negative','unchecked'): assert not RC.c_news({'tag':t},C)[0]
    assert not RC.c_news(None,C)[0]
def test_pe():
    assert RC.c_pe(GOOD_M,18.0,C)[0]
    assert not RC.c_pe(dict(GOOD_M,pe=31.0),40.0,C)[0]                 # over 30
    assert not RC.c_pe(dict(GOOD_M,pe=28.0),15.0,C)[0]                 # over 1.5x sector
    assert not RC.c_pe(dict(GOOD_M,eps_ttm=-1.0,pe=None),18.0,C)[0]    # loss-making
    assert RC.c_pe(dict(GOOD_M,eps_ttm=None,pe=None),18.0,C)==(False,'n/a (no trailing EPS)')
    assert not RC.c_pe(GOOD_M,None,C)[0]                               # sector median missing
def test_results():
    assert RC.c_results(GOOD_M,NEWS_OK,C)[0]
    assert not RC.c_results(dict(GOOD_M,rev_q_yoy=-6.0),NEWS_OK,C)[0]
    assert not RC.c_results(dict(GOOD_M,rev_yoy=-6.0),NEWS_OK,C)[0]
    assert not RC.c_results(dict(GOOD_M,eps_yoy=-30.0),NEWS_OK,C)[0]
    assert RC.c_results(dict(GOOD_M,eps_prev=-1.0,eps_now=0.5,eps_yoy=None),NEWS_OK,C)[0]   # from a loss to a profit
    assert not RC.c_results(dict(GOOD_M,eps_prev=-1.0,eps_now=-2.0,eps_yoy=None),NEWS_OK,C)[0]
    assert not RC.c_results(GOOD_M,{'tag':'bad','reasons':['guidance cut / profit warning']},C)[0]
    for k in ('rev_q_yoy','rev_yoy','eps_now'): assert not RC.c_results(dict(GOOD_M,**{k:None}),NEWS_OK,C)[0], k
def test_cash():
    assert RC.c_cash(GOOD_M,C)[0]
    assert RC.c_cash(dict(GOOD_M,net_cash=-1e9),C)[0]                  # net debt but current ratio 2, D/E 0.3
    assert not RC.c_cash(dict(GOOD_M,net_cash=-1e9,debt_to_equity=1.5),C)[0]
    assert not RC.c_cash(dict(GOOD_M,fcf=-1.0),C)[0]
    assert not RC.c_cash(dict(GOOD_M,fcf=None),C)[0]
    assert not RC.c_cash(dict(GOOD_M,net_cash=None,current_ratio=None),C)[0]
def test_growth():
    assert RC.c_growth(GOOD_M,C)[0]
    assert RC.c_growth(dict(GOOD_M,fwd_eps=3.0),C)[0]                  # 4 quarters up instead
    assert not RC.c_growth(dict(GOOD_M,fwd_eps=3.0,rev_4q_up=None),C)[0]
    assert not RC.c_growth(dict(GOOD_M,rev_yoy=-1.0),C)[0]
    assert not RC.c_growth(dict(GOOD_M,rev_yoy=None),C)[0]
def test_missing_data_fails_everything_fundamental():
    p=RC.price_facts(recovering(),C); m=RC.merge(p['close'],RC.yahoo_metrics(None,None,None,None),RC.sec_metrics(None,None))
    r=RC.evaluate('XYZ',p,m,{'tag':'unchecked','reasons':[]},None,C)
    assert r['passed']==2 and set(r['failed'])=={'news ok','healthy P/E','results ok','cash cushion','growth ahead'}
def test_all_seven_and_ordering():
    p=RC.price_facts(recovering(),C); full=RC.evaluate('AAA',p,GOOD_M,NEWS_OK,18.0,C); full.update(below_hi_pct=p['below_hi_pct'])
    near=RC.evaluate('BBB',p,dict(GOOD_M,fcf=-1.0),NEWS_OK,18.0,C); near.update(below_hi_pct=p['below_hi_pct'])
    weak=RC.evaluate('CCC',p,{},{'tag':'bad','reasons':[]},None,C); weak.update(below_hi_pct=p['below_hi_pct'])
    assert full['passed']==7 and near['passed']==6
    f,n=RC.split([weak,near,full],C); assert [r['ticker'] for r in f]==['AAA'] and [r['ticker'] for r in n]==['BBB']
def test_sec_quarters_derives_q4_and_ttm():
    rows=[{'frame':f'CY{y}Q{q}','val':100+10*(y-2024)} for y in (2024,2025) for q in (1,2,3)]+[{'frame':'CY2024','val':400},{'frame':'CY2025','val':440}]
    q=RC.sec_quarters({'facts':{'us-gaap':{'Revenues':{'units':{'USD':rows}}}}},RC.REV_TAGS,'USD')
    assert q['2024Q4']==100 and q['2025Q4']==110
    m=RC.sec_metrics(q,None); assert m['rev_ttm_yoy']==10.0 and m['rev_4q_up'] is True
def test_yahoo_metrics_units():
    y=RC.yahoo_metrics({'debtToEquity':73.1,'trailingEps':2.0},[('2026-09-30',110),('2026-06-30',1),('2026-03-31',1),('2025-12-31',1),('2025-09-30',100)],
                       [('2026-12-31',500),('2025-12-31',400)],[('2026-12-31',2.0),('2025-12-31',1.0)])
    assert y['debt_to_equity']==0.73 and y['rev_q_yoy']==10.0 and y['rev_fy_yoy']==25.0 and y['eps_fy_prev']==1.0
def test_fall_reason():
    assert RC.fall_reason(60,40,10,True).startswith('sector selloff')
    assert RC.fall_reason(60,10,35,True).startswith('market drop')
    assert RC.fall_reason(60,10,10,False).startswith('weak results')
    assert RC.fall_reason(None,10,10,True)=='unclear'
def test_guest_render_drops_held_names_and_passes_leak_guard():
    p=RC.price_facts(recovering(),C); rows=[]
    for t,hd in (('ARM','Arm Holdings wins contract'),('MSFT','Microsoft beats; Arm Holdings shares rise')):
        r=RC.evaluate(t,p,GOOD_M,NEWS_OK,18.0,C); r.update(p,name=t,sector='Tech',sector_pe=18.0,m=GOOD_M,reason='unclear',
                 news={'tag':'positive','reason':'beat','headline':hd,'url':'https://finance.yahoo.com/x','source':'finance.yahoo.com','published':'2026-12-01'})
        rows.append(r)
    rec={'config':C,'full':rows,'near':[],'data_date':'2026-12-04','sources':'test','checked':2}
    held={'ARM'}; names={'ARM':'Arm Holdings'}
    g=RC.render(rec,True,held,lambda h:GV.safe_text(h,['ARM'],{},names.get))
    assert 'ARM' not in g and 'Arm Holdings' not in g and 'MSFT' in g and 'headline hidden' in g and RC.NOTE in g
    assert GV.leak_check("<html>"+g+"</html>",['ARM'],{},names.get)==[]
    o=RC.render(rec,False,held); assert 'ARM' in o and '7/7' in o
