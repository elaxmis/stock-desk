import os, sys
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backtest'))
import bucket13 as B


def test_base_high_needs_60_months_inside_2x():
    m = [50.0, 90.0] + [60.0] * 59 + [95.0]          # 61 flat months then the breakout month (index 61)
    assert B.base_high(m, 61) == 90.0                 # base = months 0..60, high 90 (<= 2 x 50)
    assert B.base_high(m, 30) is None                 # fewer than 60 months
    m2 = [20.0] + [60.0] * 59 + [95.0]                # 20 -> 60 is 3x, so the base is only 59 months
    assert B.base_high(m2, 60) is None


def test_base_high_stops_at_missing_data():
    m = [np.nan] * 5 + [60.0] * 60
    assert B.base_high(m, 65) == 60.0
    assert B.base_high([np.nan] * 3 + [60.0] * 58, 61) is None


def test_rising_volume_vs_prior_12_month_mean():
    mv = np.array([100.0] * 12 + [150.0])
    assert B.rising_volume(mv, 12)
    mv[12] = 90.0
    assert not B.rising_volume(mv, 12)
    assert not B.rising_volume(mv, 5)


def test_pullback_day_and_cancel():
    c = np.array([110, 108, 103, 104, 106.0])
    lo = np.array([108, 105, 101, 103, 105.0])
    assert B.pullback_day(c, lo, 100.0, 0) == 2       # low 101 within 2% of 100, close 103 above it
    assert B.pullback_day(c, lo, 100.0, 0, cancel=lambda k: c[k] < 104) is None
    assert B.pullback_day(c, lo, 100.0, 0, n=1) is None   # outside the window
    lvl = np.array([0, 0, 102, 103.5, 104.0])
    assert B.pullback_day(c, lo, lvl, 0) == 2


def test_gap_ok():
    assert B.gap_ok(102.0, 100.0)
    assert not B.gap_ok(102.01, 100.0)
    assert not B.gap_ok(np.nan, 100.0)


def test_initial_stop_atr_below_level_capped_at_8pct():
    assert B.initial_stop(100.0, 98.0, 2.0) == 96.0          # 1 ATR below the old high
    assert abs(B.initial_stop(100.0, 95.0, 5.0) - 92.0) < 1e-9   # capped at -8%
    assert abs(B.initial_stop(100.0, 104.0, 1.0) - 92.0) < 1e-9  # stop above fill -> -8%


def _p():
    return dict(init=90.0, stop=90.0, high=100.0, days=0)


def test_trail_3x_atr_and_2x_on_red():
    p = _p(); assert B.bucket_update(p, 110.0, 2.0, 80.0, 'GREEN', 63) is None; assert p['stop'] == 104.0
    p = _p(); assert B.bucket_update(p, 110.0, 2.0, 80.0, 'RED', 63) is None; assert p['stop'] == 106.0
    p = _p(); B.bucket_update(p, 110.0, 2.0, 80.0, 'GREEN', 63)
    assert B.bucket_update(p, 103.0, 2.0, 80.0, 'GREEN', 63) == 'trailing stop'
    p = _p(); assert B.bucket_update(p, 89.0, np.nan, 80.0, 'GREEN', 63) == 'stop'


def test_red_does_not_force_a_sale():
    p = _p(); assert B.bucket_update(p, 101.0, 2.0, 80.0, 'RED', 63) is None


def test_50_day_exit_and_review():
    p = _p(); assert B.bucket_update(p, 99.0, 1.0, 99.5, 'GREEN', 63) == 'close below 50-day'
    p = _p(); p['days'] = 62
    assert B.bucket_update(p, 101.0, 1.0, 95.0, 'GREEN', 63) == 'review (63 days)'
    p = _p(); p['days'] = 500
    assert B.bucket_update(p, 101.0, 1.0, 95.0, 'GREEN', None) is None
