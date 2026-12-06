"""Bugs 1-5: portfolio caps count current holdings, invested and open-risk caps, pending intraday bars,
time stop on live holdings, dip slot under RED."""
import numpy as np, pandas as pd
import rules as RL

CFG=RL.Cfg()   # EUR 10,000, 1% risk, max EUR 2,000/position, 70% invested, 5% open risk, 2 per sector
def cand(t,sector='Tech',entry=100.0,stop=94.0,dip=False,**kw): return {'ticker':t,'sector':sector,'entry':entry,'stop':stop,'dip':dip,**kw}
def hold(t,sector='Tech',value=1500.0,risk=90.0): return {'ticker':t,'sector':sector,'value_eur':value,'risk_eur':risk}
OK=lambda res:[r['ticker'] for r in res if r['status']=='OK']

# ---- bug 1: position limit and sector cap count current holdings
def test_position_limit_counts_holdings():
    hs=[hold(f'H{i}',sector=f'S{i}',value=1000,risk=50) for i in range(4)]
    res=RL.allocate([cand('X',sector='A'),cand('Y',sector='B')],hs,'GREEN',10000,CFG)
    assert OK(res)==['X'] and 'position limit 5' in res[1]['status']
def test_yellow_limit_counts_holdings():
    hs=[hold(f'H{i}',sector=f'S{i}',value=800,risk=40) for i in range(3)]
    assert OK(RL.allocate([cand('X',sector='A')],hs,'YELLOW',10000,CFG))==[]
def test_sector_cap_counts_holdings():
    res=RL.allocate([cand('X',sector='Tech'),cand('Y',sector='Energy')],[hold('ARM','Tech'),hold('ANT','Tech')],'GREEN',10000,CFG)
    assert OK(res)==['Y'] and 'sector cap' in res[0]['status']
def test_already_held_not_suggested_again():
    assert RL.allocate([cand('ARM')],[hold('ARM')],'GREEN',10000,CFG)[0]['status']=='already held'

# ---- bug 2: 70% invested cap and 5% open-risk cap
def test_invested_cap_shrinks_then_blocks():
    hs=[hold('H1','A',3500,0),hold('H2','B',3000,0)]          # 6,500 invested, room 500
    r=RL.allocate([cand('X',sector='C')],hs,'GREEN',10000,CFG)[0]
    assert r['status']=='OK' and abs(r['size_eur']-500)<1e-6
    hs=[hold('H1','A',3500,0),hold('H2','B',3400,0)]          # room 100 < 25% of a normal 1,666 position
    assert 'invested cap' in RL.allocate([cand('X',sector='C')],hs,'GREEN',10000,CFG)[0]['status']
def test_total_invested_never_above_70pct():
    cs=[cand(f'X{i}',sector=f'S{i}',stop=99.0) for i in range(5)]   # tight stops -> each wants the EUR 2,000 max
    res=RL.allocate(cs,[],'GREEN',10000,CFG)
    assert sum(r['size_eur'] for r in res)<=7000+1e-6 and len(OK(res))==4
def test_open_risk_cap():
    hs=[hold('H1','A',1000,250),hold('H2','B',1000,200)]      # EUR 450 at risk, cap 500
    r=RL.allocate([cand('X',sector='C',entry=100,stop=94)],hs,'GREEN',10000,CFG)[0]
    assert r['status']=='OK' and r['risk_eur']<=50+1e-6
    hs=[hold('H1','A',1000,300),hold('H2','B',1000,190)]      # EUR 490 at risk: room 10 is too small
    assert 'open-risk cap' in RL.allocate([cand('X',sector='C')],hs,'GREEN',10000,CFG)[0]['status']
def test_risk_one_percent_and_max_position():
    r=RL.allocate([cand('X',entry=100,stop=95)],[],'GREEN',10000,CFG)[0]
    assert abs(r['risk_eur']-100)<1e-6 and abs(r['size_eur']-2000)<1e-6
    r=RL.allocate([cand('X',entry=100,stop=92)],[],'GREEN',10000,CFG)[0]
    assert abs(r['size_eur']-1250)<1e-6

# ---- bug 3: intraday bar is pending until the real close
NYC=pd.Timestamp('2026-12-04 21:00',tz='UTC')
def test_intraday_bar_not_final():
    assert RL.bar_is_final('2026-12-04',pd.Timestamp('2026-12-04 17:30',tz='UTC'),NYC) is False   # 19:30 Helsinki
    assert RL.bar_is_final('2026-12-04',pd.Timestamp('2026-12-04 21:05',tz='UTC'),NYC) is False   # Yahoo still settling
def test_bar_final_after_close_and_next_premarket():
    assert RL.bar_is_final('2026-12-04',pd.Timestamp('2026-12-04 21:20',tz='UTC'),NYC) is True
    assert RL.bar_is_final('2026-12-03',pd.Timestamp('2026-12-04 13:30',tz='UTC'),NYC) is True     # 15:30 Helsinki, yesterday's bar
def test_pending_setups_are_not_ok():
    r=RL.allocate([cand('X',pending=True)],[],'GREEN',10000,CFG)[0]
    assert r['status']=='PENDING close' and r['size_eur']>0

# ---- bug 4: time stop on live holdings
def flat_series(n,price=100.0):
    a=np.full(n,price); return dict(closes=a,atrs=np.full(n,2.0),rsis=np.full(n,50.0),s20s=a.copy(),s50s=np.full(n,90.0),
                                    lights=['GREEN']*n,vixs=np.full(n,15.0),earns=[False]*n)
def test_time_stop_fires_on_holding():
    d=flat_series(32); d['closes'][1:]=103.0                 # +3% for 31 days
    p,ev=RL.replay(entry=100.0,cfg=CFG,**d)
    assert ev and ev[-1][2].startswith('time stop') and ev[-1][0]==30 and p.left==0
def test_no_time_stop_when_up_enough():
    d=flat_series(40); d['closes'][1:]=np.linspace(101,108,39)
    p,ev=RL.replay(entry=100.0,cfg=CFG,**d)
    assert not any(w.startswith('time stop') for _,_,w in ev)
def test_time_stop_20_day_variant():
    import dataclasses
    d=flat_series(25); d['closes'][1:]=102.0
    p,ev=RL.replay(entry=100.0,cfg=dataclasses.replace(CFG,time_stop_days=20),**d)
    assert ev[-1][0]==20

# ---- bug 5: dip slot under RED
def test_red_allows_only_dip_trades_max_two_half_size():
    cs=[cand('N1',sector='A'),cand('D1',sector='B',dip=True),cand('D2',sector='C',dip=True),cand('D3',sector='D',dip=True)]
    res=RL.allocate(cs,[],'RED',10000,CFG)
    assert OK(res)==['D1','D2'] and 'dip slot only' in res[0]['status'] and 'position limit 2' in res[3]['status']
    full=RL.allocate([cand('Z',sector='B',dip=True)],[],'GREEN',10000,CFG)[0]['size_eur']
    assert abs(res[1]['size_eur']-full/2)<0.01

# ---- exits
def test_trail_never_moves_down_and_initial_stop_cap():
    assert RL.initial_stop(100,10,CFG)==92.0 and RL.initial_stop(100,2,CFG)==96.0
    p=RL.Position(entry=100,init_stop=96,stop=96,high=100)
    RL.update(p,110,2,60,105,95,'GREEN',15,False,CFG); s1=p.stop
    RL.update(p,108,5,60,105,95,'GREEN',15,False,CFG)      # ATR jumps: trail would fall
    assert p.stop>=s1
def test_trail_tightens_when_stretched():
    assert RL.trail_k('GREEN',80,100,95,False,15,CFG)==1.5
    assert RL.trail_k('GREEN',60,112,100,False,15,CFG)==1.5
    assert RL.trail_k('GREEN',60,100,99,True,15,CFG)==1.5
    assert RL.trail_k('YELLOW',60,100,99,False,35,CFG)==1.5
    assert RL.trail_k('YELLOW',60,100,99,False,15,CFG)==2.5
def test_scale_out_thirds():
    import dataclasses
    c=dataclasses.replace(CFG,exit_style='thirds')
    p=RL.Position(entry=100,init_stop=94,stop=94,high=100)
    assert RL.update(p,106.5,1,60,104,95,'GREEN',15,False,c)==[(1/3,'book profit +1R')]
    assert RL.update(p,112.5,1,60,104,95,'GREEN',15,False,c)==[(1/3,'book profit +2R')]
    assert abs(p.left-1/3)<1e-9 and RL.next_profit_level(p,c) is None

# ---- the baseline exit style (today's rules, also usable as the live style)
def test_baseline_exits():
    import dataclasses
    c=dataclasses.replace(CFG,exit_style='baseline')
    assert RL.entry_stop(100,5,c)==92.5
    p=RL.Position(entry=100,init_stop=92.5,stop=92.5,high=100)
    assert RL.update(p,107,1,60,104,95,'GREEN',15,False,c)==[] and p.stop==100          # break-even at +7%
    assert RL.update(p,116,1,60,104,95,'GREEN',15,False,c)==[(0.5,'book profit +15%')]  # half at +15%
    assert RL.update(p,120,1,60,104,95,'GREEN',15,False,c)==[] and abs(p.stop-108)<1e-9  # trail 10% below the high close
    assert RL.update(p,107.9,1,60,104,95,'GREEN',15,False,c)[0][1]=='trailing stop'
    assert RL.trail_level(p,1,3,c)==108.0
def test_baseline_no_50day_exit():
    import dataclasses
    c=dataclasses.replace(CFG,exit_style='baseline')
    p=RL.Position(entry=100,init_stop=92.5,stop=92.5,high=100,armed50=True)
    assert RL.update(p,95,1,50,100,97,'GREEN',15,False,c)==[]
def test_live_replay_keeps_managing_after_an_ignored_exit():
    d=flat_series(10); d['closes'][1:]=[108,99,104,110,118,120,121,122,123]   # BE stop hit on day 2, then a rally
    import dataclasses; c=dataclasses.replace(CFG,exit_style='baseline')
    p,ev=RL.replay(entry=100.0,cfg=c,keep_after_exit=True,**d)
    assert ev[0][2]=='break-even stop' and any(w=='book profit +15%' for _,_,w in ev) and p.left>0
