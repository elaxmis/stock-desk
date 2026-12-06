"""Bugs 1-5: portfolio caps count current holdings, invested and open-risk caps, pending intraday bars,
time stop on live holdings, RED funds cap and STRONG setups, fractional shares."""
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

# ---- RED live mode 'strong': STRONG setups only, half size, 50% funds cap (holdings count)
FUNDS=RL.Cfg(red_mode='funds')   # the previous funds mode: dip or STRONG, STRONG first (still selectable)
def test_live_red_mode_is_strong_only():
    assert CFG.red_mode=='strong' and RL.invest_cap_pct('RED',CFG)==50
    cs=[cand('N1',sector='A'),cand('D1',sector='B',dip=True),cand('S1',sector='C',strong=True,dip=True,stop=95.0)]
    res={r['ticker']:r for r in RL.allocate(cs,[],'RED',10000,CFG)}
    assert res['N1']['status']=='BLOCKED: RED light, STRONG setups only' and res['D1']['status']=='BLOCKED: RED light, STRONG setups only'
    assert res['S1']['status']=='OK' and abs(res['S1']['size_eur']-1000)<0.01   # half size
def test_strong_mode_caps_still_apply():
    hs=[hold('ARM','Tech',value=2000.0,risk=0.0),hold('ANT','Energy',value=2500.0,risk=0.0)]   # EUR 500 room
    cs=[cand('S1',sector='A',strong=True,stop=95.0),cand('S2',sector='B',strong=True,stop=95.0)]
    res=RL.allocate(cs,hs,'RED',10000,CFG)
    assert res[0]['status']=='OK' and abs(res[0]['size_eur']-500)<0.01 and res[1]['status']=='BLOCKED: 50% invested cap (RED)'
    assert 'sector cap' in RL.allocate([cand('S',sector='Tech',strong=True)],[hold('H1','Tech'),hold('H2','Tech')],'RED',10000,CFG)[0]['status']
    assert RL.allocate([cand('S',sector='A',strong=True)],[hold('H1','B',value=1000.0,risk=500.0)],'RED',10000,CFG)[0]['status']=='BLOCKED: 5% open-risk cap'
def test_red_rule_text_per_mode():
    assert RL.red_rule_text(CFG)=='RED: only STRONG setups, half size, up to 50% of the fund invested'
    assert 'dip or STRONG' in RL.red_rule_text(FUNDS) and 'dip' in RL.red_rule_text(RL.Cfg(red_mode='slots'))
    for m in RL.RED_MODES: assert 'dip slot' not in RL.red_rule_text(RL.Cfg(red_mode=m))
def test_old_red_slot_rule_still_available_for_backtest():
    cs=[cand('N1',sector='A'),cand('D1',sector='B',dip=True),cand('D2',sector='C',dip=True),cand('D3',sector='D',dip=True)]
    res=RL.allocate(cs,[],'RED',10000,RL.Cfg(red_mode='slots'))
    assert OK(res)==['D1','D2'] and 'dip slot only' in res[0]['status'] and 'position limit 2' in res[3]['status']
def test_red_half_size_no_slot_count():
    cs=[cand(f'D{i}',sector=f'S{i}',dip=True,stop=95.0) for i in range(4)]   # 5% stop -> 1% risk = 2,000 = max position -> half = 1,000
    res=RL.allocate(cs,[],'RED',10000,FUNDS)
    assert OK(res)==['D0','D1','D2','D3'] and all(abs(r['size_eur']-1000)<0.01 for r in res)
def test_red_50pct_cap_counts_holdings():
    hs=[hold('ARM','Tech',value=2000.0,risk=0.0),hold('ANT','Energy',value=2000.0,risk=0.0)]   # EUR 4,000 held -> EUR 1,000 room
    cs=[cand('X',sector='A',dip=True,stop=95.0),cand('Y',sector='B',dip=True,stop=95.0)]
    res=RL.allocate(cs,hs,'RED',10000,FUNDS)
    assert res[0]['status']=='OK' and abs(res[0]['size_eur']-1000)<0.01
    assert res[1]['status']=='BLOCKED: 50% invested cap (RED)'
    assert sum(h['value_eur'] for h in hs)+sum(r['size_eur'] for r in res)<=5000+1e-6
def test_red_cap_shrinks_then_blocks():
    hs=[hold('H1','Tech',value=4600.0,risk=0.0)]          # room 400 >= 25% of 1,000 -> shrunk to 400
    r=RL.allocate([cand('X',sector='A',dip=True,stop=95.0)],hs,'RED',10000,FUNDS)[0]
    assert r['status']=='OK' and abs(r['size_eur']-400)<0.01
    hs=[hold('H1','Tech',value=4900.0,risk=0.0)]          # room 100 < 250 -> blocked
    assert 'invested cap (RED)' in RL.allocate([cand('X',sector='A',dip=True,stop=95.0)],hs,'RED',10000,FUNDS)[0]['status']
def test_red_open_risk_cap_still_binding():
    hs=[hold('H1','Tech',value=1000.0,risk=495.0)]        # EUR 5 of risk room left
    r=RL.allocate([cand('X',sector='A',dip=True,entry=100,stop=94)],hs,'RED',10000,FUNDS)[0]
    assert r['status']=='BLOCKED: 5% open-risk cap' and r['size_eur']==0
def test_red_sector_and_max_position_caps_still_apply():
    hs=[hold('H1','Tech',value=500.0,risk=0.0),hold('H2','Tech',value=500.0,risk=0.0)]
    res=RL.allocate([cand('X',sector='Tech',dip=True,strong=True)],hs,'RED',10000,FUNDS)
    assert 'sector cap' in res[0]['status']
    r=RL.allocate([cand('Y',sector='A',dip=True,entry=100,stop=99)],[],'RED',10000,FUNDS)[0]
    assert r['size_eur']<=1000+1e-6                    # half of the EUR 2,000 max position
def test_red_non_dip_only_if_strong_and_strong_first():
    cs=[cand('N1',sector='A'),cand('D1',sector='B',dip=True),cand('S1',sector='C',strong=True)]
    res={r['ticker']:r for r in RL.allocate(cs,[],'RED',10000,FUNDS)}
    assert 'dip or STRONG' in res['N1']['status'] and res['D1']['status']=='OK' and res['S1']['status']=='OK'
    assert [r['ticker'] for r in RL.allocate(cs,[],'RED',10000,FUNDS)][0]=='S1'
def test_green_and_yellow_unchanged():
    assert RL.invest_cap_pct('GREEN',CFG)==70 and RL.invest_cap_pct('YELLOW',CFG)==70 and RL.invest_cap_pct('RED',CFG)==50
    assert RL.LIGHT_MAX_POS['GREEN']==5 and RL.LIGHT_MAX_POS['YELLOW']==3
def test_strong_flag():
    assert RL.is_strong(True,['B','factor top 20%','RSI(2) oversold'],False)
    assert RL.is_strong(True,['A','C','factor top 20%'],False)
    assert not RL.is_strong(True,['B','factor top 20%','RSI(2) oversold'],True)   # earnings block
    assert not RL.is_strong(True,['B','factor top 20%','cycle up'],False)         # cycle up does not count
    assert not RL.is_strong(True,['B','cycle up','RSI(2) oversold'],False)        # factor top 20% required
    assert not RL.is_strong(False,['B','factor top 20%','RSI(2) oversold'],False) # live entry rule must fire

# ---- fractional shares
def test_fractional_shares_lly():
    # LLY ~$1,424, RED half size EUR 1,000 at EUR 0.86/USD -> 0.816 shares, not 0
    sh=RL.shares_for(1000,0.86,1424.0,CFG)
    assert sh==0.816 and RL.shares_for(1000,0.86,1424.0,RL.Cfg(share_decimals=2))==0.81
def test_fractional_rounds_down_and_never_over_size():
    for eur,px in ((999.99,333.33),(1500,97.13),(250,1424)):
        sh=RL.shares_for(eur,0.86,px,CFG); assert sh*px*0.86<=eur+1e-9 and sh>0
    assert RL.shares_for(0,0.86,100,CFG)==0 and RL.shares_for(100,0.86,0,CFG)==0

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
