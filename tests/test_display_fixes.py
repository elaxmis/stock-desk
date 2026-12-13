"""Review fixes 1-6 (display only): exit plan lines, RSI(2) values, analyst-target flag, gap guidance, untested banners, RED top-3 labels."""
import copy, yaml, numpy as np, pandas as pd
import rules as RL, analysts as AN, screens_view as SV, recovery as RC, guest_view as GV
from common import ROOT, UNTESTED

B=RL.Cfg(exit_style='baseline')

def test_fix1_plan_for_a_new_setup():
    pl=RL.exit_plan(100.0,92.5,B)
    assert (pl['stop'],pl['breakeven_trigger'],pl['half_sell'],pl['trail'])==(92.5,107.0,115.0,None)
    assert 'not active until the half sale' in pl['trail_text']
    assert 'between the stop 92.50 and 102.00' in pl['next_action']
    t=RL.plan_text(pl)
    for s in ('stop 92.50','break-even at +7% 107.00','sell 50% at +15% 115.00','trail not active','next: Buy'): assert s in t

def test_fix1_plan_for_holdings_follows_the_position():
    p,_=RL.replay(np.array([101.0,103.0]),*[np.full(2,np.nan)]*4,['GREEN']*2,np.full(2,np.nan),[False]*2,100.0,B)
    assert 'stop to break-even 100.00 after a close at or above 107.00' in RL.exit_plan(100,92.5,B,p=p)['next_action']
    p,_=RL.replay(np.array([108.0]),*[np.full(1,np.nan)]*4,['GREEN'],np.full(1,np.nan),[False],100.0,B)
    pl=RL.exit_plan(100,92.5,B,p=p); assert pl['breakeven_done'] and 'sell 50% on a close at or above 115.00' in pl['next_action']
    p,_=RL.replay(np.array([116.0,120.0]),*[np.full(2,np.nan)]*4,['GREEN']*2,np.full(2,np.nan),[False]*2,100.0,B)
    tr=RL.trail_level(p,None,None,B); pl=RL.exit_plan(100,92.5,B,p=p,trail=tr)
    assert tr==108.0 and pl['half_done'] and pl['trail']==108.0 and 'trail 108.00' in pl['next_action'] and '(done)' in RL.plan_text(pl)
    assert RL.exit_plan(100,92.5,B,p=p,trail=tr,exit_due='trailing stop')['next_action']=='Sell at the next open: trailing stop'

def test_fix1_uses_the_engine_break_even():
    assert RL.be_pct(B)==RL.BASE_BE_PCT and RL.be_pct(RL.Cfg(exit_style='half15',breakeven_pct=10))==10

def test_fix2_rsi_today_and_yesterday():
    assert RL.last_two(pd.Series([50.0,3.21,8.0]))=='today 8, yesterday 3.2'
    assert RL.last_two(pd.Series([np.nan,4.0]))=='today 4, yesterday n/a'

def test_fix3_analyst_target_below_first_profit():
    A={'EXPD':{'target':205.5},'X':{'target':300.0},'N':{}}
    assert AN.target_below(A,'EXPD',231.4)==205.5
    assert AN.target_below(A,'X',231.4) is None and AN.target_below(A,'N',231.4) is None and AN.target_below({},'EXPD',231.4) is None

def test_fix4_chase_limit_comes_from_portfolio_yml():
    cfg=RL.Cfg.from_yaml(yaml.safe_load(open(f"{ROOT}/portfolio.yml")))
    assert cfg.chase_max_pct==2 and cfg.red_actionable_top==3
    assert RL.chase_limit(201.22,cfg)==205.24
    assert RL.chase_limit(100,RL.Cfg.from_yaml({'swing_rules':{'chase_max_pct':3}}))==103.0

def test_fix5_untested_banner_on_recovery_and_analyst_upside():
    assert RC.render(None,False,set()).startswith(UNTESTED)
    tabs={k:h for k,_,h in SV.tabs(None,{},'US',False,set(),lambda *a,**k:'')}
    assert tabs['au'].startswith(UNTESTED) and UNTESTED not in tabs['mt'] and 'Untested, display only' in UNTESTED

def _rows():
    return [{'ticker':'A','sector':'Ind','status':'OK'},{'ticker':'B','sector':'Ind','status':'PENDING close'},{'ticker':'C','sector':'Ind','status':'OK'},
            {'ticker':'D','sector':'HC','status':'OK'},{'ticker':'E','sector':'HC','status':'OK'},{'ticker':'F','sector':'Fin','status':'BLOCKED: 50% invested cap (RED)'},
            {'ticker':'G','sector':'IT','status':'BLOCKED: RED light, STRONG setups only'},{'ticker':'H','sector':'IT','status':'BLOCKED: earnings within 5 trading days'}]

def test_fix6_red_top3_labels_only():
    rows=_rows(); before=copy.deepcopy(rows)
    t=RL.red_actionable(rows,'RED',RL.Cfg())
    assert t=={'A':'actionable','B':'actionable','C':'watch','D':'actionable','E':'watch','F':'watch'}   # sector cap 2 skips C
    assert rows==before   # statuses untouched
    assert RL.red_actionable(rows,'GREEN',RL.Cfg())=={} and RL.red_actionable(rows,'YELLOW',RL.Cfg())=={}
    assert sum(v=='actionable' for v in RL.red_actionable(rows,'RED',RL.Cfg(red_actionable_top=1)).values())==1
    g=[dict(r,status='signal') if r['status']=='OK' else r for r in rows]   # guest statuses
    assert RL.red_actionable(g,'RED',RL.Cfg(),eligible=('signal','PENDING close'))['D']=='actionable'

def test_fix6_does_not_change_allocation():
    c=[{'ticker':s,'sector':'Ind' if i<3 else 'HC','entry':100.0,'stop':92.5,'strong':True,'dip':True} for i,s in enumerate('ABCDE')]
    a1=RL.allocate(copy.deepcopy(c),[],'RED',10000,RL.Cfg(exit_style='baseline'))
    RL.red_actionable([dict(x,sector=y['sector']) for x,y in zip(a1,c)],'RED',RL.Cfg())
    assert a1==RL.allocate(copy.deepcopy(c),[],'RED',10000,RL.Cfg(exit_style='baseline'))

def test_guest_banner_shows_the_label_and_stays_clean():
    r={'ticker':'EXPD','rank':1,'flag':'STRONG','rule':'D','entry':201.22,'stop':186.13,'agree':'B','sector':'Industrials','red_label':'RED: actionable','eur':667,'shares':3.5,'status':'OK'}
    h=GV.strong_banner([r],'RED',True)
    assert 'RED: actionable' in h and '€' not in h and GV.leak_check(h,{'NVDA':{}},{},lambda t:None)==[]
