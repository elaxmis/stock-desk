import os, sys
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import tv_url, tlink

import common as C
TV='https://www.tradingview.com/chart/?symbol='
EX={'SN':'NYSE','NVDA':'NASDAQ','BRK.B':'NYSE','SPY':'AMEX','QQQ':'NASDAQ'}

def _map(monkeypatch,m=EX): monkeypatch.setattr(C,'_US_EXCH',dict(m))

def test_us_tickers_open_the_tradingview_chart_with_the_exchange(monkeypatch):
    _map(monkeypatch)
    assert tv_url('SN')==TV+'NYSE%3ASN' and C.tv_url('SN')==TV+'NYSE%3ASN'
    assert C.tv_url('NVDA')==TV+'NASDAQ%3ANVDA'
    assert C.tv_url('BRK-B')==TV+'NYSE%3ABRK.B' and C.tv_url('BRK.B')==TV+'NYSE%3ABRK.B'   # Yahoo dash form -> TradingView dot form
    assert C.tv_url('SPY')==TV+'AMEX%3ASPY' and C.tv_url('QQQ')==TV+'NASDAQ%3AQQQ'

def test_unknown_exchange_falls_back_to_the_bare_symbol(monkeypatch):
    _map(monkeypatch)
    assert C.tv_url('ZZZZ')==TV+'ZZZZ'
    _map(monkeypatch,{})   # no cache file at all
    assert C.tv_url('SN')==TV+'SN' and C.tv_url('BRK-B')==TV+'BRK.B'

def test_india_and_other_markets(monkeypatch):
    _map(monkeypatch)
    assert C.tv_url('RELIANCE.NS')==TV+'NSE%3ARELIANCE' and C.tv_url('RELIANCE',market='IN')==TV+'NSE%3ARELIANCE'
    assert C.tv_url('M&M',market='IN')==TV+'NSE%3AM_M' and C.tv_url('BAJAJ-AUTO.NS')==TV+'NSE%3ABAJAJ_AUTO'
    assert C.tv_url('6532.T')==TV+'TSE%3A6532' and C.tv_url('0001.HK')==TV+'HKEX%3A1' and C.tv_url('LSEG.L *')==TV+'LSE%3ALSEG'

def test_link_opens_in_a_new_tab_and_escapes_text(monkeypatch):
    _map(monkeypatch)
    h=tlink('M&M','M&M (Mahindra)',market='IN')
    assert 'target=_blank rel=noopener' in h and '&amp;' in h and 'M&M (' not in h and 'NSE%3AM_M' in h
    assert tlink('SN').startswith('<a class=tk href="https://www.tradingview.com/chart/?symbol=NYSE%3ASN" target=_blank rel=noopener>SN</a>')

def test_exchange_directory_parse():
    import exchanges as X
    nas="Symbol|Security Name|Market Category|Test Issue|Financial Status|Round Lot Size|ETF|NextShares\nNVDA|NVIDIA|Q|N|N|100|N|N\nZXZZT|Test|G|Y|N|100|N|N\nFile Creation Time: 1214202600:00|||||||"
    oth="ACT Symbol|Security Name|Exchange|CQS Symbol|ETF|Round Lot Size|Test Issue|NASDAQ Symbol\nSN|SharkNinja|N|SN|N|100|N|SN\nBRK.B|Berkshire|N|BRK.B|N|40|N|BRK.B\nSPY|SPDR|P|SPY|Y|40|N|SPY\nXX|Amer|A|XX|N|100|N|XX\nBZ|Cboe|Z|BZ|Y|100|N|BZ\nIE|Iex|V|IE|N|100|N|IE"
    assert X.parse(nas,oth)=={'NVDA':'NASDAQ','SN':'NYSE','BRK.B':'NYSE','SPY':'AMEX','XX':'AMEX','BZ':'CBOE','IE':'IEX'}

def test_exchange_refresh_never_raises(tmp_path,monkeypatch):
    import exchanges as X, requests
    def boom(*a,**k): raise requests.ConnectionError('offline')
    monkeypatch.setattr(requests,'get',boom)
    assert X.refresh(path=str(tmp_path/'x.json'))==False and not (tmp_path/'x.json').exists()

def test_rule_and_repeats_move_to_the_end_in_that_order():
    from common import to_end
    c,h=to_end(['rank','ticker','rule','repeats','entry','status'],['#','t','rule','rep','e','s'])
    assert c==['rank','ticker','entry','status','rule','repeats'] and h==['#','t','e','s','rule','rep']

def test_sector_codes_are_two_letters_and_unique_per_meaning():
    from common import SECTOR_CODES, sector_code, sector_legend, after
    assert all(len(c)==2 for c in SECTOR_CODES.values())
    by={}
    for n,c in SECTOR_CODES.items(): by.setdefault(c,set()).add(n)
    assert all(len(v)==1 or v<= {'Health Care','Healthcare'} or v<={'Real Estate','Realty'} or v=={'Information Technology'} for v in by.values())
    assert sector_code('Health Care')=='HC' and sector_code('Information Technology')=='IT' and sector_code('Brand New Sector')=='BN'
    assert sector_legend(['Utilities','Energy','Energy'])=='EN Energy · UT Utilities'
    c,h=after(['rank','ticker','sector','entry','analysts','news','status'],list('rtseanS'),'sector',('analysts','news'))
    assert c==['rank','ticker','sector','analysts','news','entry','status'] and h==list('rtsaneS')

def test_ticker_column_is_sticky():
    import os, re
    src=open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),'s3_dashboard.py')).read()
    assert re.search(r"td\.stk,th\.stk\{\{position:sticky;left:0;z-index:1;background:#fff",src) and "th{{position:sticky;top:0" in src
    assert "<td class=stk{st}>" in src and "' class=stk' if c=='ticker'" in src
