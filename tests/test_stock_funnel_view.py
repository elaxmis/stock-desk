"""Stock Funnel and Paper Trade (2) tabs: content, guest filter, the committed snapshot and the pretend pot."""
import datetime as dt, os, shutil
import pandas as pd
import guest_view as GV, stock_funnel_paper as SP, stock_funnel_view as V
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = V.load(ROOT)

def desk(tmp, days, bars):
    """A folder with the real picks and made-up prices: bars = [(open, high, low, close)] for every stock."""
    os.makedirs(tmp / 'config'); os.makedirs(tmp / 'data'); shutil.copy(f'{ROOT}/config/stock_funnel_picks.json', tmp / 'config')
    for t in ('NXPI', 'PWR', 'VST', 'SPY'): pd.DataFrame(bars, columns=['Open', 'High', 'Low', 'Close'], index=pd.to_datetime(days)).to_parquet(tmp / 'data' / f'{t}.parquet')
    return SP.load(str(tmp))

def test_picks_wait_until_the_next_open(tmp_path):
    p = desk(tmp_path, ['2026-12-23', '2026-12-24'], [(100, 101, 99, 100)] * 2); h = V.paper(p)
    assert p['n'] == 0 and [k['t'] for k in p['picks']] == ['NXPI', 'PWR', 'VST'] and 'next market open' in h and '$7,000' in h

def test_pot_buys_a_thousand_each_and_sells_by_each_rule(tmp_path):
    p = desk(tmp_path, ['2026-12-24', '2026-12-28', '2026-12-29'], [(100, 101, 99, 100), (100, 104, 98, 103), (103, 112, 102, 111)])
    ten = 1.10 * .997 / 1.003 - 1; assert p['start'] == '2026-12-28' and p['ways'][0][1] == 7000 and p['ways'][0][3] == 3 and abs(p['ways'][3][0] - (10000 + 3000 * ten)) < .1 and p['ways'][3][4] == 3
    assert 'reached target' in V.paper(p) and 'nan' not in V.paper(p)

def test_a_day_that_touches_stop_and_target_counts_as_stopped(tmp_path):
    assert desk(tmp_path, ['2026-12-24', '2026-12-28'], [(100, 101, 99, 100), (100, 120, 80, 100)])['ways'][0][5] == 3

def test_cash_is_never_overspent_and_a_sale_can_be_used_the_next_day():
    tr = lambda t, day, r, why, back, place=1: dict(t=t, place=place, bought=day, res=[[r, why, back]])
    full = [tr(f'S{i}', '2026-12-28', 0, 'open', [], i) for i in range(9)] + [tr('SOLD', '2026-12-28', 15, 'target', [['2026-12-30', 1.15]], 30)]
    assert SP.pots(full + [tr('A', '2026-12-30', 0, 'open', [])], 0)['missed'] == 1 and round(SP.pots(full + [tr('A', '2026-12-31', 0, 'open', [])], 0)['cash'], 2) == 150

def test_snapshot_draws_the_list_and_holds_only_public_fields():
    c = V.funnel(D); assert 'First 30' in c and 'The rest of the list' in c and not any(w in c for w in ('undefined', 'nan%', '>None<'))
    assert set(D) == {'day', 'built', 'light', 'size', 'names', 'history', 'ex'}

def test_guest_list_drops_held_stocks_and_renumbers():
    k = D['names'][1]; c = V.tabs(D, None, True, [k['t']], [k['name']])[0][2]
    assert 'Not available' not in c and GV.leak_check(c, {k['t']: 0}, {}, lambda t: k['name']) == [] and '2. <a' in c

def test_guest_tab_that_would_leak_shows_a_note(tmp_path):
    p = desk(tmp_path, ['2026-12-24'], [(100, 101, 99, 100)]); a, b = V.tabs(D, p, True, ['PWR'], ['Quanta Services'])
    assert 'Not available' not in a[2] and 'Not available' in b[2]

def test_missing_files_do_not_break_the_page(tmp_path):
    a, b = V.tabs(None, SP.load(str(tmp_path)), True, ['MSFT'], ['Microsoft']); assert 'No funnel run yet' in a[2] and 'No picked stocks yet' in b[2]

def test_old_snapshot_is_marked():
    day = dt.date.fromisoformat(D['day']); assert V.stale(D, day + dt.timedelta(5)) == '' and '6 days ago' in V.stale(D, day + dt.timedelta(6))
