"""Fundamentals veto (backtest/fund_veto.py): point-in-time TTM values (no look-ahead), staleness, veto flags."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'backtest'))
import fund_veto as FV

def q(start, end, val, filed): return [start, end, val, filed, '10-Q']
FC = {'op_income': [['2024-01-01', '2024-12-31', 100.0, '2025-02-15', '10-K'],
                    q('2024-01-01', '2024-03-31', 30.0, '2024-05-01'), q('2025-01-01', '2025-03-31', -80.0, '2025-05-01')],
      'net_income': [['2024-01-01', '2024-12-31', 50.0, '2025-02-15', '10-K']],
      'revenue': [['2023-01-01', '2023-12-31', 1000.0, '2024-02-15', '10-K'], ['2024-01-01', '2024-12-31', 900.0, '2025-02-15', '10-K'],
                  q('2024-01-01', '2024-03-31', 240.0, '2024-05-01'), q('2025-01-01', '2025-03-31', 260.0, '2025-05-01')]}

def test_ttm_uses_only_filed_data():
    m = FV.pit(FC, '2025-03-01')                 # the Q1 2025 10-Q is not filed yet
    assert m['op'] == 100.0 and m['ni'] == 50.0 and m['rev'] == 900.0 and m['rev_prev'] == 1000.0
    m = FV.pit(FC, '2025-05-02')                 # now TTM = FY2024 + Q1 2025 - Q1 2024
    assert m['op'] == 100.0 - 80.0 - 30.0 and m['rev'] == 900.0 + 260.0 - 240.0

def test_vetoes_and_unknown():
    v = FV.vetoes(FV.pit(FC, '2025-03-01'))
    assert v == {'op': False, 'ni': False, 'rev': True}          # revenue 900 < 1000
    v = FV.vetoes(FV.pit(FC, '2025-05-02'))
    assert v['op'] is True                                        # TTM operating income -10
    assert FV.vetoes(FV.pit({}, '2025-05-02')) == {'op': None, 'ni': None, 'rev': None}
    assert FV.vetoes(FV.pit(FC, '2024-01-15'))['op'] is None      # nothing filed yet

def test_stale_figures_are_unknown():
    m = FV.pit(FC, '2026-03-01')                 # latest period ended 2025-03-31, more than 200 days earlier
    assert m['op'] is None and m['ni'] is None and m['rev'] is None


def test_fc_asof_cuts_unfiled_rows():
    fc = {'revenue': FC['revenue'], 'bs': {'Cash': [['2024-12-31', 5.0, '2025-02-15'], ['2025-03-31', 6.0, '2025-05-01']]}, 'v': 3}
    cut = FV.fc_asof(fc, '2025-03-01')
    assert [r[1] for r in cut['revenue']] == ['2023-12-31', '2024-12-31', '2024-03-31'] and cut['bs']['Cash'] == [['2024-12-31', 5.0, '2025-02-15']] and cut['v'] == 3

def test_events_window_and_veto_state():
    ev = [['2020-01-10', 'restatement'], ['2024-06-01', 'late_filing'], ['2025-06-01', 'auditor_change']]
    assert FV.events_asof(ev, '2025-03-01') == [['2024-06-01', 'late_filing']] and FV.events_asof(None, '2025-03-01') is None
    assert FV.veto_state({'verdict': 'Avoid', 'high': 0}) == 'avoid'
    assert FV.veto_state({'verdict': 'Good', 'high': 1}) == 'high_flag'
    assert FV.veto_state({'verdict': 'Watchlist', 'high': 0}) == 'ok'
    assert FV.veto_state({'verdict': 'Incomplete', 'high': 0}) == 'unknown' and FV.veto_state(None) == 'unknown'

def test_row_inputs_point_in_time_price_and_pe():
    fc = {'shares': [[None, '2024-12-31', 100.0, '2025-01-20', '10-K']], 'eps': [['2023-01-01', '2023-12-31', 2.0, '2024-02-15', '10-K'], ['2024-01-01', '2024-12-31', 4.0, '2025-02-15', '10-K']],
          'equity': [[None, '2024-12-31', 500.0, '2025-02-15', '10-K']], 'bs': {}}
    row, info = FV.row_inputs(FV.fc_asof(fc, '2025-03-01'), '2025-03-01', 10.0, {'2025-06-01': 2.0})   # a 2:1 split after asof
    assert row['mcap'] == 20.0 * 100 and row['fpe'] == 5.0 and row['upside'] is None                   # traded price then = 20
