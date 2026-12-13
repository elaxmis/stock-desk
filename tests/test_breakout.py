"""Breakout backtest rule pieces (backtest/breakout.py) on small synthetic series: level, confirmation, failure, GAP detection, exits."""
import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backtest'))
import breakout as BO

def frame(closes, vols=None, opens=None):
    n = len(closes); ix = pd.bdate_range('2025-01-01', periods=n)
    C = pd.DataFrame({'X': np.asarray(closes, float)}, index=ix)
    V = pd.DataFrame({'X': np.asarray(vols if vols is not None else [2e6] * n, float)}, index=ix)
    O = pd.DataFrame({'X': np.asarray(opens if opens is not None else C['X'].shift(1).fillna(C['X']).to_numpy(), float)}, index=ix)
    return O, C, V

def base(n=260, top=100.0, top_at=240, flat=False):
    """Steady uptrend to 95, a 60-session high of 'top' at index top_at, then a pullback between 96 and 98 (so 50-day > 200-day)."""
    tail = [97.0] * (n - top_at - 1) if flat else [96.0 if i % 2 else 98.0 for i in range(n - top_at - 1)]
    return list(np.linspace(40, 95, top_at)) + [top] + tail

def test_level_and_breakout():
    c = base() + [101.0]                      # day 260 closes above the 100 level set 20 sessions earlier
    v = [2e6] * 260 + [4e6]
    O, C, V = frame(c, v)
    s = BO.signals(O, C, V)
    assert s['brk']['X'].iloc[-1]
    assert abs(s['lvl']['X'].iloc[-1] - 100.0) < 1e-9
    assert s['vr']['X'].iloc[-1] == 2.0      # 50-day average excludes the breakout day
    assert not s['gap']['X'].iloc[-1]
    assert s['brk']['X'].sum() == 1

def test_level_must_be_aged_and_volume_and_extension():
    c = base(top_at=257) + [101.0]           # the 100 high is only 3 sessions old: no signal
    O, C, V = frame(c, [2e6] * 260 + [4e6])
    assert not BO.signals(O, C, V)['brk']['X'].iloc[-1]
    O, C, V = frame(base() + [101.0], [2e6] * 261)          # volume 1.0x
    assert not BO.signals(O, C, V)['brk']['X'].iloc[-1]
    O, C, V = frame(base() + [106.0], [2e6] * 260 + [4e6])  # 6% above the level
    assert not BO.signals(O, C, V)['brk']['X'].iloc[-1]

def test_gap_detection():
    c = base() + [101.0]
    o = list(pd.Series(c).shift(1).fillna(c[0])); o[-1] = 103.5            # opens 5.6% above the prior close
    O, C, V = frame(c, [2e6] * 260 + [4e6], o)
    assert BO.signals(O, C, V)['gap']['X'].iloc[-1]
    c2 = base(flat=True) + [97.0 * 1.045]                                           # day move 4.5% vs a ~0% normal move: big candle
    O, C, V = frame(c2, [2e6] * 260 + [4e6])
    s = BO.signals(O, C, V)
    assert s['brk']['X'].iloc[-1] and s['gap']['X'].iloc[-1]

def test_dedupe():
    raw = pd.DataFrame({'X': [True, False, False, True, False] + [False] * 7 + [True]})
    assert BO.dedupe(raw, 10)['X'].tolist() == [True, False, False, False, False] + [False] * 7 + [True]

def test_confirmation():
    lvl = 100.0
    assert BO.confirm(np.array([101, 100.5, 99.0]), 0, lvl)[:2] == ('ok', 2)       # one close below the level is fine
    assert BO.confirm(np.array([101, 96.5, 101.0]), 0, lvl)[:2] == ('fail', 1)     # > 3% below
    assert BO.confirm(np.array([101, 99.5, 98.5]), 0, lvl)[:2] == ('fail', 2)      # 2 closes in a row below
    assert BO.confirm(np.array([101, 100.5]), 0, lvl)[0] is None                   # not enough data yet

def test_failure_and_target_exit():
    x = BO.TargetExit(entry=102.0, lvl=100.0, below=1)       # the confirmation's last close was below the level
    assert x.update(99.5) == 'fail: 2 closes below level'
    x = BO.TargetExit(entry=102.0, lvl=100.0)
    assert x.update(99.5) is None and x.update(96.9) == 'fail: close >3% below level'
    x = BO.TargetExit(entry=100.0, lvl=98.0)
    assert x.update(105.0) is None and x.update(110.5) == 'target +10%'
    x = BO.TargetExit(entry=100.0, lvl=98.0, days=3)
    assert [x.update(101.0) for _ in range(3)] == [None, None, 'time (3 days)']

def test_atr_exit():
    x = BO.AtrExit(entry=105.0, lvl=100.0, atr_=2.0)
    assert x.stop() == 98.0                                   # 1x ATR below the level
    assert BO.AtrExit(entry=110.0, lvl=100.0, atr_=2.0).stop() == 110.0 * 0.92   # capped at -8%
    assert x.update(120.0, 2.0, 100.0, 'GREEN') is None and x.stop() == 114.0      # trail 3x ATR
    assert x.update(118.0, 2.0, 100.0, 'RED') is None and x.stop() == 116.0        # 2x under RED
    assert x.update(115.9, 2.0, 100.0, 'RED') == 'trailing stop'
    y = BO.AtrExit(entry=105.0, lvl=100.0, atr_=2.0)
    assert y.update(103.0, 2.0, 104.0) == 'close below 50-day'

def test_retest_for_gap_breakouts():
    c = np.array([104.0, 106.0, 103.0, 101.5]); l = np.array([103.0, 105.0, 102.5, 101.0])
    assert BO.retest(c, l, 0, 100.0)[0] == 3                 # low within 2% of the level, close above it
    c = np.array([104.0, 99.0, 99.5]); l = c - 1
    assert BO.retest(c, l, 0, 100.0)[0] is None              # 2 closes below the level: failed
