"""Stock Funnel and Paper Trade (2) tabs: content, guest filter, the committed snapshot and the pretend pot."""
import datetime as dt, json, os, shutil
from zoneinfo import ZoneInfo
import pandas as pd, pytest
import guest_view as GV, stock_funnel_paper as SP, stock_funnel_view as V
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = V.load(ROOT)

NOW = dt.datetime(2027, 6, 1, 12, tzinfo=ZoneInfo('America/New_York'))      # every made-up day is over
def write(tmp, t, days, bars): pd.DataFrame(bars, columns=['Open', 'High', 'Low', 'Close'], index=pd.to_datetime(days), dtype=float).to_parquet(tmp / 'data' / f'{t}.parquet')
def desk(tmp, days, bars, now=NOW, picks=None, **other):
    """A folder with the real picks (or picks) and made-up prices: bars = [(open, high, low, close)] for every stock not in other. Returns (load, show)."""
    os.makedirs(tmp / 'config', exist_ok=True); os.makedirs(tmp / 'data', exist_ok=True); f = tmp / 'config' / 'stock_funnel_picks.json'
    f.write_text(json.dumps(picks)) if picks else shutil.copy(f'{ROOT}/config/stock_funnel_picks.json', f)
    for t in ('NXPI', 'PWR', 'VST', 'SPY'): write(tmp, t, days, other.get(t, bars))
    p = SP.load(str(tmp), now); return p, SP.show(p['state'], p['picks'], p['spy'])
def record(tmp): return json.load(open(tmp / 'data' / 'paper_trade_funnel.json'))
def pick(t='NXPI', date='2026-12-24', place=1, name=None): return dict(t=t, date=date, place=place, level=1, sector='Utilities', name=name or f'{t} Group', ex='NYSE')
FLAT, D3 = (100, 101, 99, 100), ['2026-12-24', '2026-12-28', '2026-12-29']

def test_picks_wait_until_the_next_open(tmp_path):
    p, z = desk(tmp_path, ['2026-12-23', '2026-12-24'], [FLAT] * 2); h = V.paper(p)
    assert z['n'] == 0 and [r['t'] for r in z['rows']] == ['PWR', 'VST', 'NXPI'] and h.count('next market open</td>') == 3 and '$7,000' in h

def test_pot_buys_a_thousand_each_and_sells_by_each_rule(tmp_path):
    p, z = desk(tmp_path, D3, [FLAT, (100, 104, 98, 103), (103, 112, 102, 111)]); ten = 1.10 * .997 / 1.003 - 1; w = z['ways']
    assert z['start'] == '2026-12-28' and w[0][1] == 7000 and w[0][3] == 3 and abs(w[3][0] - (10000 + 3000 * ten)) < .1 and w[3][4] == 3
    assert 'reached target' in V.paper(p) and 'nan' not in V.paper(p)

def test_a_day_that_touches_stop_and_target_counts_as_stopped(tmp_path):
    assert desk(tmp_path, D3[:2], [FLAT, (100, 120, 80, 100)])[1]['ways'][0][5] == 3

def test_half_is_sold_first_and_the_rest_at_the_second_target(tmp_path):
    z = desk(tmp_path, D3, [FLAT, (100, 111, 99, 110), (112, 116, 110, 115)])[1]; g = lambda p: p * .997 / 1.003 / 100
    assert z['ways'][4][4] == 3 and abs(z['ways'][4][0] - (10000 + 3000 * ((g(110) + g(115)) / 2 - 1))) < .1

def test_a_trade_ends_after_a_month(tmp_path):
    z = desk(tmp_path, [str(d)[:10] for d in pd.bdate_range('2026-12-24', periods=30)], [FLAT] * 30)[1]; assert z['rows'][0]['res'][5][1] == 'time' and record(tmp_path)['ways'][SP.EXITS[5][0]]['trades'][0]['n'] == SP.DAYS

def test_same_stock_on_a_later_date_is_a_second_trade(tmp_path):
    P = [pick(), pick(date='2026-12-29')]; up = [FLAT, (100, 116, 99, 115), (115, 116, 114, 115), (120, 121, 119, 120)]
    p, z = desk(tmp_path, D3 + ['2026-12-30'], up, picks=P); a, b = z['rows'][1], z['rows'][0]
    assert (a['bought'], a['price']) == ('2026-12-28', 100) and (b['bought'], b['price']) == ('2026-12-30', 120) and a['res'][0][1] == 'target' and b['res'][0][1] == 'open' and z['ways'][0][2] == 2
    assert b['res'][5] == 'skipped' and z['ways'][5][6] == 1 and 'not bought</td>' in V.paper(p)      # still open in the pot without a target

def test_a_pick_listed_twice_counts_once_and_is_named(tmp_path, capsys):
    p, z = desk(tmp_path, D3, [FLAT] * 3, picks=[pick(), pick(place=9)]); assert z['ways'][0][2] == 1 and z['twice'] == ['NXPI 2026-12-24'] and 'Listed twice' in V.paper(p) and 'listed twice' in capsys.readouterr().out

@pytest.mark.parametrize('col', range(4))
def test_a_day_with_a_missing_price_is_left_out(tmp_path, col):
    hole = [103., 104., 102., 103.]; hole[col] = float('nan'); days = D3 + ['2026-12-30']
    p, z = desk(tmp_path, days, [FLAT] * 4, NXPI=[FLAT, FLAT, hole, FLAT]); r = next(r for r in z['rows'] if r['t'] == 'NXPI')
    assert r['res'][0][1] == 'open' and all(v == v for w in z['ways'] for v in w) and 'nan' not in V.paper(p).lower() and record(tmp_path)['ways'][SP.EXITS[0][0]]['trades'][2]['n'] == 2
    p, z = desk(tmp_path / 'b', days, [FLAT] * 4, NXPI=[FLAT, hole, FLAT, FLAT], SPY=[FLAT, hole, FLAT, FLAT]); r = next(r for r in z['rows'] if r['t'] == 'NXPI')
    assert r['bought'] == '2026-12-29' and z['start'] == '2026-12-28' and z['spy'] == 0

def test_a_recorded_trade_stays_when_old_prices_change(tmp_path):
    bars = [FLAT, (100, 104, 98, 103), (103, 111, 102, 110)]; a = desk(tmp_path, D3, bars)[1]
    low = [(50, 50, 20, 50)] * 3; b = desk(tmp_path, D3, low)[1]      # the same days, now with a deep low: nothing recorded may move
    assert [w[:6] for w in b['ways']] == [w[:6] for w in a['ways']] and b['rows'] == a['rows'] and record(tmp_path)['run_count'] == 2

def test_a_split_after_the_buy_does_not_look_like_a_fall(tmp_path):
    desk(tmp_path, D3, [FLAT, FLAT, (100, 106, 99, 104)]); half = [(50, 50.5, 49.5, 50), (50, 50.5, 49.5, 50), (50, 53, 49.5, 52), (52, 54, 51, 53)]
    r = desk(tmp_path, D3 + ['2026-12-30'], half)[1]['rows'][0]; assert r['price'] == 100 and r['res'][0][1] == 'open' and abs(r['res'][0][0] - (1060 * .997 / 1.003 - 1000)) < .01

def test_a_running_day_is_shown_but_not_recorded(tmp_path):
    ny = lambda h: dt.datetime(2026, 12, 28, h, tzinfo=ZoneInfo('America/New_York'))
    p, z = desk(tmp_path, D3[:2], [FLAT, (100, 104, 99, 103)], ny(12)); assert z['ways'][0][2] == 3 and record(tmp_path)['last_data_date'] == '2026-12-24' and not record(tmp_path)['ways'][SP.EXITS[0][0]]['trades']
    z = desk(tmp_path, D3[:2], [FLAT, (100, 104, 80, 90)], ny(17))[1]; assert z['ways'][0][5] == 3 and record(tmp_path)['last_data_date'] == '2026-12-28'      # the later low counts

def test_a_pick_added_late_is_not_bought_at_an_old_price(tmp_path):
    desk(tmp_path, D3, [FLAT] * 3, picks=[pick()]); r = desk(tmp_path, D3 + ['2026-12-30'], [FLAT] * 3 + [(105, 106, 104, 105)], picks=[pick(), pick('VST')])[1]['rows']
    assert {k['t']: k['bought'] for k in r} == {'NXPI': '2026-12-28', 'VST': '2026-12-30'}

def test_a_trade_stays_when_its_line_is_removed_and_a_broken_record_starts_again(tmp_path):
    desk(tmp_path, D3, [FLAT] * 3, picks=[pick(), pick('VST')]); assert len(desk(tmp_path, D3, [FLAT] * 3, picks=[pick('VST')])[1]['rows']) == 2
    (tmp_path / 'data' / 'paper_trade_funnel.json').write_text('{"market": "FUNNEL"}'); assert desk(tmp_path, D3, [FLAT] * 3, picks=[pick()])[1]['ways'][0][2] == 1 and (tmp_path / 'data' / 'paper_trade_funnel.json.bad').exists()

def test_cash_is_never_overspent_and_a_sale_can_be_used_the_next_day(tmp_path):
    names = [f'S{i}' for i in range(9)] + ['SOLD']; days = D3 + ['2026-12-30', '2026-12-31']; P = [pick(t, place=i) for i, t in enumerate(names)]; X = {t: ([*days], *zip(*[FLAT] * 5)) for t in names + ['A', 'B']}
    X['SOLD'] = (days, *zip(FLAT, FLAT, FLAT, (110, 116, 109, 115), FLAT)); w = SP.advance(SP.new(), P + [pick('A', '2026-12-29'), pick('B', '2026-12-30')], X.get)['ways'][SP.EXITS[0][0]]
    assert w['skipped'] == {'A 2026-12-29': '2026-12-30'} and [t['t'] for t in w['trades']][-1] == 'B' and sum(t['put'] for t in w['trades']) == 11000

def test_the_workflow_keeps_the_record():
    y = open(f'{ROOT}/.github/workflows/stock-desk.yml').read(); assert y.count('for f in paper_trade_us.json paper_trade_in.json paper_trade_funnel.json; do') == 2

def test_snapshot_draws_the_list_and_holds_only_public_fields():
    c = V.funnel(D); assert 'First 30' in c and 'The rest of the list' in c and not any(w in c for w in ('undefined', 'nan%', '>None<'))
    assert set(D) == {'day', 'built', 'light', 'size', 'names', 'history', 'ex'}

def test_guest_list_drops_held_stocks_and_renumbers():
    k = D['names'][1]; c = V.tabs(D, None, True, [k['t']], [k['name']])[0][2]
    assert 'Not available' not in c and GV.leak_check(c, {k['t']: 0}, {}, lambda t: k['name']) == [] and '2. <a' in c

def test_guest_paper_trades_look_as_if_the_held_stock_was_never_picked(tmp_path):
    bars = dict(PWR=[FLAT, (100, 120, 99, 118), (118, 119, 90, 91)]); p, _ = desk(tmp_path, D3, [FLAT, (100, 104, 98, 103), (103, 112, 102, 111)], **bars)
    only = [k for k in p['picks'] if k['t'] != 'PWR']; q, _ = desk(tmp_path / 'b', D3, [FLAT, (100, 104, 98, 103), (103, 112, 102, 111)], picks=only)
    g = V.tabs(D, p, True, ['PWR'], ['Quanta Services'])[1][2]; assert g == V.paper(q) and 'Not available' not in g and '$8,000' in g and V.tabs(D, p, True, [], ['Quanta'])[1][2] == g
    assert V.tabs(D, p, False, ['PWR'], ['Quanta Services'])[1][2] == V.paper(p) != g

def test_a_ticker_inside_another_word_hides_nothing(tmp_path):
    p, _ = desk(tmp_path, D3, [FLAT] * 3); assert V.tabs(D, p, True, ['NX', 'PW', 'VS'], [])[1][2] == V.paper(p)

def test_guest_tab_shows_a_note_only_when_its_fixed_text_names_a_holding(tmp_path):
    p, _ = desk(tmp_path, D3, [FLAT] * 3); assert 'Not available' in V.tabs(D, p, True, [], ['Simulated'])[1][2]

def test_missing_files_do_not_break_the_page(tmp_path):
    a, b = V.tabs(None, SP.load(str(tmp_path)), True, ['MSFT'], ['Microsoft']); assert 'No funnel run yet' in a[2] and 'No picked stocks yet' in b[2]

def test_old_snapshot_is_marked():
    day = dt.date.fromisoformat(D['day']); assert V.stale(D, day + dt.timedelta(5)) == '' and '6 days ago' in V.stale(D, day + dt.timedelta(6))
