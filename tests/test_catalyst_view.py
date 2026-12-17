import html, os, re, sys, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import catalyst_view as CRV
from guest_view import leak_check

def table(rows,cols,hdr=None,nolink=False,raw=()):
    return "<table>"+"".join("<tr>"+"".join(f"<td>{r.get(c) if c in raw else html.escape(str(r.get(c)))}</td>" for c in cols)+"</tr>" for r in rows)+"</table>"

D=CRV.load()

def test_nearest_day_first_and_past_days_drop_off():
    ev=CRV.upcoming(D,'2026-12-17'); ts=[pd.Timestamp(r['at']) for r in ev]
    assert ts==sorted(ts) and ev[0]['ticker'] in {'ACN','CTAS','GIS','FDS','KMX'} and ev[-1]['ticker']=='QQQ'
    assert len(ev)==len(D['events'])>=17
    later=CRV.upcoming(D,'2026-12-18'); assert all(CRV.day(r['at'])>='2026-12-18' for r in later)
    assert not {'MU','NKE','ACN'}&{r['ticker'] for r in later} and later[0]['ticker'] in {'ATOMBERG','PRISMOYO'}
    h=CRV.render(D,table,today='2026-12-17'); assert h.index('NASDAQ%3AMU')<h.index('NASDAQ%3AQQQ')

def test_times_shown_in_helsinki():
    assert CRV.when('2026-12-17T16:00:00-05:00')=='Thu 17 Dec 23:00 EET'
    assert CRV.when('2026-12-18T10:00:00+05:30')=='Fri 18 Dec 06:30 EET'
    assert CRV.when('2027-01-27T14:00:00-05:00')=='Wed 27 Jan 21:00 EET'

def test_tab_has_banner_controls_clock_links_and_sources():
    h=CRV.render(D,table,today='2026-12-17')
    assert 'Moving the index today' in h and 'Lutnick' in h and 'not updated since' not in h
    assert all(s in h for s in ('data-v=us>US only','data-v=in>India only','data-v=both class=on>Both','class=cr-quiet','cr-hot'))
    assert "getElementById('rf')" in h and 'token' not in h.lower() and 'v4' not in h.lower()
    assert h.count("class=cr-cd data-t='")==len(D['events'])
    for t in ('NASDAQ%3AMU','NYSE%3ANKE','NSE%3AATOMBERG','NASDAQ%3AQQQ','NYSE%3ADRI','NYSE%3ACCL','NSE%3APRISMOYO'):
        assert 'https://www.tradingview.com/chart/?symbol='+t in h
    assert not re.search(r'tradingview\.com/chart/\?symbol=[A-Z]+:',h)   # colon always encoded
    urls={s['url'] for r in D['events'] for s in r['sources']}|{s['url'] for i in D['banner']['items'] for s in i['sources']}
    assert all(r['sources'] for r in D['events']) and all(u.startswith('https://') and html.escape(u) in h for u in urls)
    assert 'not personalised advice' in h and 'Caution' in h
    assert 'not updated since' in CRV.render(D,table,today='2026-12-18')

def test_after_close_flag_and_reaction_column():
    by={r['ticker']:r for r in D['events']}
    assert by['MU']['ah'] and by['NKE']['ah'] and by['KBH']['ah'] and not by['ACN']['ah'] and not by['ATOMBERG']['ah']
    assert 'IPO debut' in by['ATOMBERG']['last'] and 'IPO debut' in by['PRISMOYO']['last']
    assert '9 Dec 2026' in by['QQQ']['last'] and '−3.03% next day' in by['QQQ']['last']
    h=CRV.render(D,table,today='2026-12-17')
    assert "data-m=US data-ah=1></span><a class=tk href=\"https://www.tradingview.com/chart/?symbol=NASDAQ%3AMU\"" in h
    assert 'data-m=IN data-ah=0' in h

def test_guest_drops_lines_naming_a_holding():
    h=CRV.render(D,table,True,['ANT','NVDA','ARM'],['Anthropic','NVIDIA','Arm Holdings'],today='2026-12-17')
    assert not leak_check(h,{'ANT':{},'ARM':{}},{'NVDA':{}},lambda t:{'ANT':'Anthropic','ARM':'Arm Holdings','NVDA':'NVIDIA'}[t])
    assert 'Lutnick' not in h and 'Micron' in h and 'Atomberg' in h

def test_price_from_run_cache_else_note(tmp_path):
    os.makedirs(tmp_path/'data'/'in')
    pd.DataFrame({'Close':[800.0,822.5]},index=pd.to_datetime(['2026-12-15','2026-12-16'])).to_parquet(tmp_path/'data'/'MU.parquet')
    pd.DataFrame({'Close':[171.0]},index=pd.to_datetime(['2026-12-18'])).to_parquet(tmp_path/'data'/'in'/'ATOMBERG.NS.parquet')
    by={r['ticker']:r for r in D['events']}
    assert CRV.price(by['MU'],str(tmp_path))=='$822.50 (2026-12-16 close, run price cache)'
    assert CRV.price(by['ATOMBERG'],str(tmp_path))=='₹171.00 (2026-12-18 close, run price cache)'
    assert CRV.price(by['PRISMOYO'],str(tmp_path)).startswith('Issue ₹13')
    assert CRV.price(by['NKE'],str(tmp_path))=='–'

def test_empty_file():
    assert 'No catalyst file yet' in CRV.render(None,table)
