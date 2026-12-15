import html, os, sys, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import ipo_view as IPV
from guest_view import leak_check

def table(rows,cols,hdr=None,nolink=False,raw=()):
    return "<table>"+"".join("<tr>"+"".join(f"<td>{r.get(c)}</td>" for c in cols)+"</tr>" for r in rows)+"</table>"

D=IPV.load()

def test_calendar_keeps_labels_date_caution_and_sources():
    h=IPV.render(D,table)
    assert 'As of 2026-12-15' in h and h.count('tentative')>=10 and 'Caution' in h and 'not personalised advice' in h
    urls={s['url'] for m in D['pipeline'].values() for r in m for s in r['sources']}|{s['url'] for r in D['listed'] for s in r['sources']}
    assert len(urls)>=40 and all(u.startswith('https://') and html.escape(u) in h for u in urls)
    assert 'symbol=NASDAQ%3AANT' in h and 'symbol=NYSE%3AKLAR' in h
    assert "getElementById('rf')" in h and 'token' not in h.lower()

def test_guest_drops_rows_naming_a_holding():
    h=IPV.render(D,table,True,['ANT','NVDA','ARM','AMD'],['Anthropic','NVIDIA','Arm Holdings','Advanced Micro Devices'])
    assert not leak_check(h,{'ANT':{}},{'NVDA':{}},lambda t:{'ANT':'Anthropic','NVDA':'NVIDIA'}[t])
    assert 'SpaceX' in h and 'PhonePe' in h

def test_listed_price_from_run_cache_only_when_newer(tmp_path):
    os.makedirs(tmp_path/'data')
    pd.DataFrame({'Close':[120.0,166.0]},index=pd.to_datetime(['2026-12-15','2026-12-16'])).to_parquet(tmp_path/'data'/'ANT.parquet')
    r=next(x for x in D['listed'] if x.get('px')=='ANT')
    n=IPV.live(r,str(tmp_path)); assert n['latest'].startswith('$166.00 (2026-12-16') and n['vs_issue']=='+100%'
    pd.DataFrame({'Close':[99.0]},index=pd.to_datetime(['2026-12-10'])).to_parquet(tmp_path/'data'/'ANT.parquet')
    assert IPV.live(r,str(tmp_path))['latest']=='$123.21 (14 Dec)'
    assert IPV.live(dict(r,px='NOPE'),str(tmp_path))==dict(r,px='NOPE')
