"""RED-market leaders backtest (backtest/leaders.py): scan conditions, entry gap rule, stop, exit modes, RED spells."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backtest'))
import leaders as LD

def test_rs_since_spy_peak():
    idx=pd.RangeIndex(5); spy=pd.Series([100,110,99,88,90.0],index=idx); C=pd.DataFrame({'X':[50,50,49,48,51.0],'Y':[10,10,9,7,7.0]},index=idx)
    st,sp=LD.rs_since_peak(C,spy)
    assert abs(sp.iloc[3]-(88/110-1))<1e-12 and abs(st['X'].iloc[3]-(48/50-1))<1e-12
    assert bool(st['X'].iloc[3]>sp.iloc[3]/3) and not bool(st['Y'].iloc[3]>sp.iloc[3]/3)   # X down 4% vs SPY -20%: leader; Y down 30%: not

def _frames(n=320,up=True):
    idx=pd.RangeIndex(n); base=np.linspace(50,100,n) if up else np.linspace(100,50,n)
    C=pd.DataFrame({'X':base},index=idx); H=C*1.01; L=C*0.99; V=pd.DataFrame({'X':np.where(np.arange(n)%2==0,2e6,1e6)},index=idx)
    spy=pd.Series(np.r_[np.linspace(100,120,n-40),np.linspace(120,100,40)],index=idx)
    s10,s20,s50=(C.rolling(k).mean() for k in (10,20,50)); hi52=C.rolling(252,min_periods=200).max()
    return C,H,L,V,spy,s10,s20,s50,hi52

def test_scan_needs_trend_strength_and_buyers():
    C,H,L,V,spy,s10,s20,s50,hi52=_frames()
    ok=pd.DataFrame(True,index=C.index,columns=C.columns)
    m=LD.leader_scan(C,H,L,V,spy,s10,s20,s50,hi52,ok)
    assert bool(m['scan']['X'].iloc[-1])   # rising stock, falling SPY, up days on higher volume
    assert not LD.leader_scan(C,H,L,V,spy,s10,s20,s50,hi52,~ok)['scan'].values.any()   # outside RED / liquidity / veto: nothing
    Cd,Hd,Ld_,Vd,spyd,a,b,c,d=_frames(up=False)
    assert not LD.leader_scan(Cd,Hd,Ld_,Vd,spyd,a,b,c,d,ok)['scan']['X'].iloc[-1]   # falling stock: no trend
    V2=pd.DataFrame({'X':np.where(np.arange(len(C))%2==0,1e6,2e6)},index=C.index)   # every day is an up day here, so flip: no down days -> buyers win
    assert bool(LD.leader_scan(C,H,L,V2,spy,s10,s20,s50,hi52,ok)['scan']['X'].iloc[-1])

def test_entry_b_needs_52w_high_on_volume():
    C,H,L,V,spy,s10,s20,s50,hi52=_frames(); ok=pd.DataFrame(True,index=C.index,columns=C.columns)
    V.iloc[-1]=10e6; m=LD.leader_scan(C,H,L,V,spy,s10,s20,s50,hi52,ok)
    assert bool(m['b']['X'].iloc[-1]) and not bool(m['b']['X'].iloc[-2])

def test_gap_rule_and_initial_stop():
    assert LD.gap_ok(102.0,100.0) and not LD.gap_ok(102.01,100.0) and not LD.gap_ok(np.nan,100.0)
    assert LD.leader_stop(100.0,2.0)==96.0 and LD.leader_stop(100.0,5.0)==92.5   # the tighter of 2x ATR and -7.5%

def _p(entry=100.0): return {'entry':entry,'floor':LD.leader_stop(entry,2.0),'trail':-np.inf,'high':entry,'mode':'tight'}

def test_exit_modes():
    p=_p(); assert LD.leader_update(p,104.0,2.0,95,90,'RED',False,5.0) is None and p['trail']==100.0
    assert LD.leader_update(p,105.0,2.0,95,90,'RED',False,5.0) is None and p['floor']==100.0   # break-even at +5%
    assert LD.leader_update(p,101.5,2.0,102,90,'RED',False,5.0)=='close below 20-day'   # above the 101 trail, below the 20-day
    p=_p(); LD.leader_update(p,110.0,2.0,95,90,'RED',False,5.0)
    assert LD.leader_update(p,105.0,2.0,104,90,'GREEN',False,5.0) is None and p['mode']=='loose' and p['trail']==104.0   # loosened to 3x ATR, 20-day ignored
    assert LD.leader_update(p,105.0,2.0,104,90,'YELLOW',False,5.0) is None and p['mode']=='loose'   # YELLOW keeps the mode
    assert LD.leader_update(p,105.0,2.0,104,106,'GREEN',False,5.0)=='close below 50-day'
    p=_p(); assert LD.leader_update(p,101.0,2.0,95,90,'RED',True,5.0)=='stock/SPY ratio 20-day low'
    p=_p(); assert LD.leader_update(p,95.0,2.0,90,90,'RED',False,5.0)=='stop'

def test_red_spells():
    assert LD.spells([False,True,True,False,True])==[(1,2),(4,4)] and LD.spells([])==[]
