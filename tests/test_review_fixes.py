"""Regression tests for the Dec 2026 code review fixes."""
import json, numpy as np, pandas as pd
import rules as RL, news as NW
from common import replace_section

def test_rank_score_vectorised_equals_scalar():
    st=np.array([True,False,True,False]); w=np.array([0,1,3,5],dtype=np.int16); t=np.array([0,2,4,5],dtype=np.int16)
    f=np.array([50.0,np.nan,90.0,10.0]); c=np.array([90.0,100.0,80.0,99.0]); h=np.array([100.0,np.nan,100.0,100.0])
    v=RL.rank_score(st,w,t,f,c,h)
    for i in range(4): assert v[i]==RL.rank_score(bool(st[i]),int(w[i]),int(t[i]),float(f[i]),float(c[i]),float(h[i]))
    assert RL.rank_score(False,0,0,None,90.0,None)==0.0 and isinstance(RL.rank_score(True,1,1,50.0,90.0,100.0),float)

def test_liquidity_thresholds_come_from_cfg():
    idx=pd.RangeIndex(30); C=pd.DataFrame({'X':np.full(30,12.0)},index=idx); V=pd.DataFrame({'X':np.full(30,2e6)},index=idx)   # $24M a day
    I=RL.indicators(C,C,C,C,V)
    assert bool(I['liquid'].X.iloc[-1])
    assert not bool(RL.indicators(C,C,C,C,V,cfg=RL.Cfg(min_dollar_volume=30e6))['liquid'].X.iloc[-1])
    assert not bool(RL.indicators(C,C,C,C,V,cfg=RL.Cfg(min_price=15))['liquid'].X.iloc[-1])

def test_first_profit_per_exit_style():
    assert abs(RL.first_profit(100,92.5,RL.Cfg(exit_style='baseline'))-115)<1e-9
    assert abs(RL.first_profit(100,92,RL.Cfg(exit_style='thirds'))-108)<1e-9
    assert RL.first_profit(100,92,RL.Cfg(exit_style='trail')) is None

def test_open_risk_block_names_the_configured_cap():
    cfg=RL.Cfg(max_open_risk_pct=3.0)
    out=RL.allocate([{'ticker':'X','sector':'s','entry':100,'stop':92.5}],[{'ticker':'H','sector':'t','value_eur':100,'risk_eur':290}],'GREEN',10000,cfg)
    assert out[0]['status']=='BLOCKED: 3% open-risk cap'

def test_news_cache_refetches_after_max_age(tmp_path):
    calls=[]
    class R:
        status_code=200; text='<rss><channel></channel></rss>'
    def get(url,**k): calls.append(url); return R()
    f=str(tmp_path/'c.json')
    NW.cached_fetch(['AAA'],f,'2026-12-07',get=get,now=1000.0); n1=len(calls)
    NW.cached_fetch(['AAA'],f,'2026-12-07',get=get,now=1000.0+3600); assert len(calls)==n1          # re-run within 3 h: cached
    NW.cached_fetch(['AAA'],f,'2026-12-07',get=get,now=1000.0+4*3600); assert len(calls)==2*n1      # next slot: fresh headlines
    assert json.load(open(f))['tickers']['AAA']['at']==1000.0+4*3600

def test_replace_section_keeps_later_sections(tmp_path):
    f=tmp_path/'b.md'; f.write_text("# T\n\n## A\nold a\n\n## B\nb text\n\n## C\nc text\n")
    replace_section(str(f),'## B','## B\nnew b')
    s=f.read_text(); assert 'new b' in s and 'b text' not in s and 'c text' in s and s.index('## A')<s.index('## B')<s.index('## C')
    replace_section(str(f),'## D','## D\nd'); assert f.read_text().rstrip().endswith('## D\nd')

def test_max_positions_per_light_and_red_mode():
    assert RL.max_positions('GREEN',RL.Cfg())==5 and RL.max_positions('YELLOW',RL.Cfg())==3
    assert RL.max_positions('RED',RL.Cfg(red_mode='strong')) is None and RL.max_positions('RED',RL.Cfg(red_mode='slots'))==2

def test_replay_checks_the_purchase_day_close():
    n=5; a=np.full(n,100.0); d=dict(closes=a.copy(),atrs=np.full(n,2.0),rsis=np.full(n,50.0),s20s=a.copy(),s50s=np.full(n,90.0),lights=['GREEN']*n,vixs=np.full(n,15.0),earns=[False]*n)
    d['closes'][0]=90.0   # bought at 100, closed at 90 the same day: below the -7.5% stop
    p,ev=RL.replay(entry=100.0,cfg=RL.Cfg(exit_style='baseline'),**d)
    assert ev and ev[0][0]==0 and ev[0][2]=='stop' and p.left==0
