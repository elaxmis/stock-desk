"""Exit fixes (backtest/exit_fixes.py): the wrapper equals rules.update when off; 50-day exit, ATR trail and time stop; intraday hook exists."""
import os, sys, copy
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backtest'))
import exit_fixes as XF
import rules as RL

CF = RL.Cfg(exit_style='baseline', breakeven_pct=7.0, time_stop_days=30)
def pos(e=100.0): return RL.Position(entry=e, init_stop=e*0.925, stop=e*0.925, high=e)

def test_off_matches_live_update():
    rng = np.random.default_rng(1)
    for _ in range(40):
        a, b = pos(), pos(); c = 100.0
        for _ in range(80):
            c *= 1 + rng.normal(0.002, 0.025); atr = abs(rng.normal(2, 0.5)); s50 = c * rng.uniform(0.9, 1.1); lt = rng.choice(['GREEN', 'YELLOW', 'RED'])
            x = RL.update(a, c, atr, 50, c, s50, lt, 20, False, CF); y = XF.update_x(b, c, atr, 50, c, s50, lt, 20, False, CF)
            assert x == y and a == b
            if any(not w.startswith('book') for _, w in x): break

def test_ma50_exit_armed_only_after_close_above():
    p = pos()
    assert XF.update_x(p, 101, 2, 50, 100, 105, 'GREEN', 20, False, CF, ma50=True) == []          # never above the 50-day yet
    assert XF.update_x(p, 106, 2, 50, 100, 105, 'GREEN', 20, False, CF, ma50=True) == []          # arms
    assert XF.update_x(p, 104, 2, 50, 100, 105, 'GREEN', 20, False, CF, ma50=True) == [(1.0, 'close below 50-day')]

def test_atr_trail_by_light_after_booking():
    p = pos()
    assert XF.update_x(p, 116, 2, 50, 110, 100, 'GREEN', 20, False, CF, atr_trail='book') == [(0.5, 'book profit +15%')]
    XF.update_x(p, 120, 2, 50, 110, 100, 'GREEN', 20, False, CF, atr_trail='book'); assert p.stop == 114     # 3x ATR, not 10% (108)
    XF.update_x(p, 119, 2, 50, 110, 100, 'RED', 20, False, CF, atr_trail='book'); assert p.stop == 116       # 2x under RED
    r = pos(); XF.update_x(r, 116, 2, 50, 110, 100, 'GREEN', 20, False, CF, atr_trail='book')
    XF.update_x(r, 120, 2, 50, 110, 100, 'YELLOW', 26, False, CF, atr_trail='book'); assert r.stop == 116     # 2x with VIX over 25
    assert XF.trail_k('YELLOW', 20) == 3.0 and XF.trail_k('RED', 12) == 2.0
    q = pos(); XF.update_x(q, 104, 1, 50, 100, 100, 'GREEN', 20, False, CF, atr_trail='entry'); assert q.stop == 101   # from entry

def test_time_stop_days():
    cf = copy.copy(CF); cf.time_stop_days = 45; p = pos()
    out = [XF.update_x(p, 101, 2, 50, 100, 100, 'GREEN', 20, False, cf) for _ in range(45)]
    assert all(o == [] for o in out[:44]) and out[44][0][1].startswith('time stop (45 days')

def test_engine_has_intraday_hook():
    src = open(os.path.join(os.path.dirname(XF.__file__), 'backtest.py')).read()
    assert 'intraday=False' in src and "min(OP[t,j],st)" in src and "(upd or RL.update)" in src
