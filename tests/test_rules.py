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
    assert ev and ev[-1][2].startswith('time stop') and ev[-1][0]==29 and p.left==0   # purchase day = trading day 1 (index 0)
def test_no_time_stop_when_up_enough():
    d=flat_series(40); d['closes'][1:]=np.linspace(101,108,39)
    p,ev=RL.replay(entry=100.0,cfg=CFG,**d)
    assert not any(w.startswith('time stop') for _,_,w in ev)
def test_time_stop_20_day_variant():
    import dataclasses
    d=flat_series(25); d['closes'][1:]=102.0
    p,ev=RL.replay(entry=100.0,cfg=dataclasses.replace(CFG,time_stop_days=20),**d)
    assert ev[-1][0]==19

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

# ---------------------------------------------------------------- REPEAT history, filters, ranking (RULES.md 4.1, 4.2)
import numpy as _np
def _bars(n=60,px=100.0):
    O=_np.full(n,px); H=O*1.01; L=O*0.99; return O,H,L
def test_setup_worked_and_failed():
    cfg=RL.Cfg(); O,H,L=_bars(); hi=_np.full(60,130.0); a=_np.full(60,2.0); sig=_np.zeros(60,bool)
    sig[5]=True; H[8]=106.0                    # +6% three days after entry -> worked
    sig[20]=True; L[22]=92.0                   # stop: tighter of 100-2x2=96 and -7.5%=92.5 -> 96, hit -> failed
    sig[40]=True; H[42]=106.0; L[42]=90.0      # both on one day -> counts as stopped
    res,wk=RL.setup_outcomes(sig,O,H,L,hi,a,cfg)
    assert wk[5] and res[5]==8 and not wk[20] and res[20]==22 and not wk[40]
def test_prior_20day_high_target():
    cfg=RL.Cfg(); O,H,L=_bars(); hi=_np.full(60,102.0); a=_np.full(60,2.0); sig=_np.zeros(60,bool); sig[5]=True; H[7]=102.5
    _,wk=RL.setup_outcomes(sig,O,H,L,hi,a,cfg); assert wk[5]      # back to the prior 20-day high (+2%) counts
def test_repeat_gap_window_and_today_excluded():
    cfg=RL.Cfg(); n=300; sig=_np.zeros(n,bool); res=_np.full(n,n); wk=_np.zeros(n,bool)
    for d in (100,101,102,130,250,299): sig[d]=True; res[d]=d+3; wk[d]=True
    tot,nw,lst=RL.repeat_stats(sig,res,wk,299,cfg)
    assert [i for i,_ in lst]==[250] and tot==1          # 100-130 are older than 126 days; today (299) excluded
    tot,nw,lst=RL.repeat_stats(sig,res,wk,200,cfg)
    assert [i for i,_ in lst]==[100,130] and nw==2         # 101, 102 fall inside the 10-day gap: one long dip counts once
    res[130]=205; tot,nw,_=RL.repeat_stats(sig,res,wk,200,cfg); assert nw==1   # not resolved by day 200 -> not worked yet
    assert RL.passes_repeat(2,cfg) and not RL.passes_repeat(1,cfg)
def test_near_high():
    cfg=RL.Cfg(); assert RL.near_high(98,100,cfg) and not RL.near_high(96.9,100,cfg) and not RL.near_high(98,float('nan'),cfg)
def test_rank_score_strong_first_then_points():
    s=RL.rank_score
    assert s(True,0,0,0,100,100)>=s(False,3,3,100,85,100)              # STRONG never below non-STRONG; an exact tie goes to STRONG
    c=RL.rank_order([{'ticker':'N','score':s(False,3,3,100,85,100)},{'ticker':'S','score':s(True,0,0,0,100,100),'strong':True}])
    assert c[0]['ticker']=='S'
    assert s(False,2,2,50,90,100)>s(False,1,2,50,90,100)>s(False,0,2,50,90,100)
    assert s(False,0,0,50,85,100)==s(False,0,0,50,50,100)               # room capped at 15%
    assert abs(s(True,3,3,100,85,100)-200)<1e-9
def test_rank_order_and_filter_block_last():
    c=RL.rank_order([{'ticker':'X','score':50},{'ticker':'Y','score':150,'filter_block':'repeat filter'},{'ticker':'Z','score':120}])
    assert [(x['ticker'],x['rank']) for x in c]==[('Z',1),('X',2),('Y',3)]
def test_allocate_in_rank_order_and_filter_block():
    cfg=RL.Cfg(); cfg.red_mode='strong'
    mk=lambda t,sec,strong,fb=None:{'ticker':t,'sector':sec,'entry':100.0,'stop':92.5,'dip':True,'strong':strong,'earn_block':False,'pending':False,'filter_block':fb}
    cands=[mk('A','s1',True),mk('B','s2',True,'repeat filter (1 of 3 earlier setups worked, need 2)'),mk('C','s3',True)]
    for i,c in enumerate(cands): c['rank']=i+1
    hold=[{'ticker':'H','sector':'s9','value_eur':4000.0,'risk_eur':0.0}]
    out={a['ticker']:a for a in RL.allocate(cands,hold,'RED',10000,cfg)}
    assert out['B']['status'].startswith('BLOCKED: repeat filter') and out['A']['status']=='OK' and out['A']['size_eur']>out['C']['size_eur']
    assert out['A']['rank']==1
def test_cfg_yaml_bools():
    c=RL.Cfg.from_yaml({'swing_rules':{'repeat_filter':'false','near_high_exclude':True,'near_high_pct':2}})
    assert c.repeat_filter is False and c.near_high_exclude is True and c.near_high_pct==2.0

# ---- trend filter: configurable 52-week-high condition (RULES.md 4) and the 52-week columns
def _trend_frames(drop):
    """One liquid stock rising for 300 days, then falling `drop` from its high; returns the last day's 'relaxed trend' per config."""
    n=320; up=np.linspace(50,200,300); dn=np.linspace(200,200*(1-drop),20); c=np.r_[up,dn]
    idx=pd.bdate_range('2024-01-01',periods=n); C=pd.DataFrame({'X':c,'Y':c*0+100},index=idx)
    I={'C':C,'hi52':C.rolling(252,min_periods=200).max(),'s20':C.rolling(20).mean(),'s50':C.rolling(50).mean()*0+40,'s150':C*0,'s200':C*0+30,
       'm6rank':C*0+0.9,'univ':C>0,'H':C*1.01,'L':C*0.99,'rsi2':C*0+50,'rsi14':C*0+50,'lo52':C.rolling(252,min_periods=200).min()}
    return lambda x: bool(RL.entry_signals(I,RL.Cfg(trend_max_below_high_pct=x))[1]['relaxed trend']['X'].iloc[-1])
def test_trend_high_threshold_configurable():
    f=_trend_frames(0.40)          # 40% below the 52-week high
    assert f(35.0) is False and f(25.0) is False and f(50.0) is True and f(None) is True
    assert _trend_frames(0.20)(25.0) is True and _trend_frames(0.30)(25.0) is False
def test_trend_high_from_yaml():
    assert RL.Cfg().trend_max_below_high_pct==35.0
    assert RL.Cfg.from_yaml({'swing_rules':{'trend_max_below_high_pct':None}}).trend_max_below_high_pct is None
    assert RL.Cfg.from_yaml({'swing_rules':{'trend_max_below_high_pct':'off'}}).trend_max_below_high_pct is None
    assert RL.Cfg.from_yaml({'swing_rules':{'trend_max_below_high_pct':25}}).trend_max_below_high_pct==25.0
    assert RL.Cfg.from_yaml({'swing_rules':{}}).trend_max_below_high_pct==35.0
def test_range_52w():
    r=RL.range_52w(80.0,100.0,50.0)
    assert r=={'hi52':100.0,'lo52':50.0,'below_hi_pct':20.0,'above_lo_pct':60.0}
    assert RL.range_52w(80.0,float('nan'),None)=={'hi52':None,'lo52':None,'below_hi_pct':None,'above_lo_pct':None}
