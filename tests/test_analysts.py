import datetime as dt, os, sys
sys.path.insert(0,os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import analysts as AN
U=dt.timezone.utc
INFO={'recommendationKey':'buy','recommendationMean':2.08,'numberOfAnalystOpinions':38,'targetMeanPrice':112.0,'currency':'USD'}

def test_cell_shows_rating_mean_count_target_and_upside():
    A={'X':AN.parse(INFO,100.0)}
    assert AN.cell(A,'X')=='Buy 2.1 · 38 · target $112.00 (+12%)'
    assert AN.cell({'R.NS':AN.parse(dict(INFO,targetMeanPrice=1500.0,currency='INR'),1250.0)},'R.NS')=='Buy 2.1 · 38 · target ₹1,500 (+20%)'
    assert AN.cell({'S':AN.parse(dict(INFO,recommendationKey='strong_buy'),100.0)},'S').startswith('Strong buy 2.1')

def test_missing_or_uncovered_shows_dash():
    assert AN.cell({},'X')=='–' and AN.cell(None,'X')=='–'
    assert AN.parse({'recommendationKey':'none'},10.0) is None

def test_fetch_uses_cache_retries_with_backoff_and_never_raises():
    now=dt.datetime(2026,12,9,15,0,tzinfo=U); calls=[]; slept=[]
    def get(t):
        calls.append(t)
        if t=='BAD': raise RuntimeError('rate limited')
        return INFO
    cache={'OLD':{'at':(now-dt.timedelta(hours=2)).isoformat(),'data':{'key':'hold'}}}
    got,failed=AN.fetch(['OLD','NEW','BAD'],cache,get_info=get,now=now,log=lambda m:None,sleep=slept.append)
    assert 'OLD' not in calls and got['OLD']['data']['key']=='hold'
    assert got['NEW']['data']['key']=='buy' and failed==['BAD'] and slept==list(AN.BACKOFF) and calls.count('BAD')==1+len(AN.BACKOFF)

def test_dashboard_tickers_include_top_names_per_sector(tmp_path):
    import json
    (tmp_path/'data').mkdir()
    json.dump({'setups':[{'ticker':'A'}],'holdings':{},'watchlist':{},'long_term':{},'sector_watch':{'Tech':[{'ticker':'MSFT'},{'ticker':'A'}]}},open(tmp_path/'results.json','w'))
    assert AN.dashboard_tickers(str(tmp_path))==['A','MSFT']
