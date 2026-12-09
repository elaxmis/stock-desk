import os, sys
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import gurl, tlink

def test_us_ticker_gets_a_clean_google_stock_price_url():
    assert gurl('MTD')=='https://www.google.com/search?q=MTD+stock+price'
    assert gurl('BRK.B')=='https://www.google.com/search?q=BRK.B+stock+price'

def test_india_ticker_drops_ns_and_uses_the_nse_prefix():
    assert gurl('RELIANCE.NS')=='https://www.google.com/search?q=NSE%3ARELIANCE+share+price'
    assert gurl('M&M',market='IN')=='https://www.google.com/search?q=NSE%3AM%26M+share+price'

def test_link_opens_in_a_new_tab_and_escapes_text():
    h=tlink('M&M','M&M (Mahindra)',market='IN')
    assert 'target=_blank rel=noopener' in h and '&amp;' in h and 'M&M (' not in h and '%26M' in h
