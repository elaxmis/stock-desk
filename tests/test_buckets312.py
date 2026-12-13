import os, sys
import numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backtest'))
import buckets312 as B


def test_weekly_last():
    d = pd.to_datetime(['2026-12-03', '2026-12-04', '2026-12-07', '2026-12-08', '2026-12-11', '2026-12-14'])
    assert list(B.weekly_last(d)) == [False, True, False, False, True, True]


def test_bounce_day():
    assert B.bounce_day(101.0, 100.0, 101.5, 100.0)        # low within 2%, close above the 50-day, up day
    assert not B.bounce_day(101.0, 102.0, 101.5, 100.0)    # down day
    assert not B.bounce_day(99.0, 98.0, 98.5, 100.0)       # close below the 50-day
    assert not B.bounce_day(105.0, 104.0, 103.0, 100.0)    # low not near the 50-day
    assert not B.bounce_day(np.nan, 100.0, 101.0, 100.0)


def test_trend_ok():
    assert B.trend_ok(105.0, 100.0, 99.0)
    assert not B.trend_ok(105.0, 100.0, 101.0)             # 50-day falling
    assert not B.trend_ok(99.0, 100.0, 98.0)


def test_top_half_among_members_only():
    r = np.array([0.1, 0.2, 0.3, 0.4, 5.0, np.nan])
    m = np.array([True, True, True, True, False, True])
    assert list(B.top_half(r, m)) == [False, False, True, True, False, False]
    assert not B.top_half(np.full(3, np.nan), np.ones(3, bool)).any()


def test_balance_state():
    assert B.balance_state(100.0, 150.0, 3.0) == 1          # net cash wins
    assert B.balance_state(100.0, 50.0, 0.5) == 1           # D/E under 1
    assert B.balance_state(100.0, 50.0, 1.5) == 0
    assert B.balance_state(None, None, None) == -1
    assert B.balance_state(100.0, 50.0, None) == 0


def test_pe_and_sector_median():
    assert B.ttm_pe(100.0, 5.0) == 20.0
    assert B.ttm_pe(100.0, -1.0) == -1.0
    assert B.ttm_pe(100.0, None) is None
    med = B.sector_medians({0: 10.0, 1: 20.0, 2: 30.0, 3: -1.0, 4: 50.0}, {0: 'T', 1: 'T', 2: 'T', 3: 'T', 4: 'H'})
    assert med == {'T': 20.0, 'H': 50.0}
    assert B.pe_ok(20.0, 20.0) and not B.pe_ok(21.0, 20.0) and not B.pe_ok(-1.0, 20.0) and not B.pe_ok(None, 20.0)


def test_exit36():
    p = {'entry': 100.0}
    assert B.exit36(p, 88.0, 80.0, 70.0, False, None) == 'stop -12%'
    assert B.exit36(p, 95.0, 90.0, 96.0, False, None) == 'close below 200-day'
    assert B.exit36(p, 95.0, 90.0, 80.0, False, 'verdict Avoid') == 'verdict Avoid'
    assert B.exit36(p, 95.0, 96.0, 80.0, False, None) is None                 # below the 50-day mid-week: hold
    assert B.exit36(p, 95.0, 96.0, 80.0, True, None) == 'weekly close below 50-day'
    assert B.exit36(p, 95.0, 96.0, 80.0, True, None, trail=False) is None


def test_exit612_two_weekly_closes_and_20pct_trail():
    p = {'wk_high': 100.0, 'below': 0}
    assert B.exit612(p, 98.0, 99.0, False, None) is None and p['below'] == 0  # daily close ignored
    assert B.exit612(p, 98.0, 99.0, True, None) is None and p['below'] == 1
    assert B.exit612(p, 101.0, 99.0, True, None) is None and p['below'] == 0  # back above resets
    B.exit612(p, 98.0, 99.0, True, None)
    assert B.exit612(p, 97.0, 99.0, True, None) == 'two weekly closes below 200-day'
    p = {'wk_high': 100.0, 'below': 0}
    assert B.exit612(p, 150.0, 90.0, True, None) is None and p['wk_high'] == 150.0
    assert B.exit612(p, 121.0, 90.0, True, None) is None
    assert B.exit612(p, 120.0, 90.0, True, None) == 'weekly close 20% below the highest'
    assert B.exit612({'wk_high': 1.0, 'below': 0}, 1.0, 0.5, False, 'verdict Avoid') == 'verdict Avoid'
