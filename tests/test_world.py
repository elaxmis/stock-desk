import json
import datetime as dt
"""World markets (RULES.md 14): EUR returns and currency effect, bounds/staleness/cross-check, sources parsing, held-back rows."""
import numpy as np, pandas as pd
import world as W, world_view as V
def ser(v,end='2026-12-09'): return pd.Series(np.asarray(v,float),index=pd.date_range(end=end,periods=len(v),freq='D'))

def test_eur_return_and_currency_effect():
    px=ser(np.linspace(100,110,400)); fx=ser(np.linspace(1.0,1.1,400))      # local up 10%; 1 EUR buys 10% more local -> EUR return ~0%
    r=W.index_row(px,fx,'2026-12-09')
    assert abs(r['eur_y1'])<1 and r['y1']>8 and r['fx_y1']<-8 and r['warn'] is None
    e=W.index_row(px,None,'2026-12-09'); assert e['eur_y1']==e['y1'] and e['fx_y1']==0

def test_index_bounds_and_stale():
    px=ser(list(np.linspace(100,101,300))+[130.0])
    assert 'over 15%' in W.index_row(px,None,'2026-12-09')['warn']
    assert 'days old' in W.index_row(ser(np.linspace(1,2,300),end='2026-12-01'),None,'2026-12-09')['warn']

def test_bond_checks():
    assert W.bond_check(3.2,'2026-12-09',False,'2026-12-10') is None
    assert 'outside' in W.bond_check(31.0,'2026-12-09',False,'2026-12-10') and 'outside' in W.bond_check(-1.5,'2026-12-09',False,'2026-12-10')
    assert 'too old' in W.bond_check(3.2,'2026-12-01',False,'2026-12-10')                # daily over 5 days
    assert W.bond_check(3.2,'2026-10-01',True,'2026-12-10') is None and 'too old' in W.bond_check(3.2,'2026-08-01',True,'2026-12-10')   # monthly 75 days
    assert 'second source' in W.bond_check(5.01,'2026-12-09',False,'2026-12-10',ref=4.80) and W.bond_check(5.01,'2026-12-09',False,'2026-12-10',ref=4.94) is None

def test_source_parsers():
    assert W.boe('IUDMNPY',lambda u:"DATE,IUDMNPY\n04 Dec 2026,5.1501\n07 Dec 2026,5.1136\n",dt.date(2026,12,10))==(5.1136,'2026-12-07')
    oe="STRUCTURE,TIME_PERIOD,OBS_VALUE\nX,2026-10,7.39\nX,2026-11,7.28\nX,2026-12,\n"
    assert W.oecd('IND',lambda u:oe,dt.date(2026,12,10))==(7.28,'2026-11-01')
    assert W.ust('10 Yr',lambda u:'Date,"2 Yr","10 Yr"\n12/09/2026,4.78,4.92\n12/08/2026,4.8,4.95\n',2026)==(4.92,'2026-12-09')
    assert W.mof('10Y',lambda u:"Interest Rate,,\nDate,2Y,10Y\n2026/12/8,1.8,2.72\n\"  note\"\n")==(2.72,'2026-12-08')
    line='BBK:BBSIS(1.0);D;I;ZAR;ZI;EUR;S1311;B;A604;R02XX;R;A;A;_Z;_Z;A;2026-12-09;3.02;P1D'
    assert W.bbk('R02XX',lambda u:'x\n'+line+'\n')==(3.02,'2026-12-09')

def test_fetch_holds_back_bad_values_and_keeps_last_good():
    H={t:ser(np.linspace(100,110,1200)) for t,*_ in [(i[2],) for i in W.INDEXES]}
    H.update({p:ser(np.full(1200,1.0)) for p in W.FXPAIR.values()}); H['^TNX']=ser(np.full(1200,4.0))
    H['^GDAXI']=ser(list(np.linspace(100,101,1199))+[140.0])                       # 1-day +38%: held back
    def get(u):
        if 'eurofxref' in u: return "<Cube currency='USD' rate='1.0'/>"
        if 'datamapper' in u: return '{"values":{"NGDP_RPCH":{"USA":{"2026":2.3,"2027":2.1}}}}'
        if 'treasury.gov' in u: return 'Date,"2 Yr","10 Yr"\n12/09/2026,4.8,45.0\n'          # 10-yr 45%: outside the bounds
        raise IOError
    old={'indexes':{'rows':[{'id':'dax','item':'DAX','eur_y1':5.0}]},'bonds':{'rows':[{'id':'US','y10':4.9,'y10_date':'2026-12-08','y10_freq':'daily'}]}}
    R=W.fetch(old,'2026-12-10T08:00+00:00',log=lambda m:None,get=get,hist=lambda tk:H,get_pe=lambda t:20.0)
    dax=next(r for r in R['indexes']['rows'] if r['id']=='dax'); us=next(r for r in R['bonds']['rows'] if r['id']=='US')
    assert dax['held'] and dax['eur_y1']==5.0 and 'over 15%' in dax['warn']
    assert us['y10']==4.9 and 'outside' in us['y10_warn'] and next(r for r in R['indexes']['rows'] if r['id']=='spx')['gdp_y']==2.3
    tbl=lambda rows,cols,hdr=None,**k:"".join(str(r.get(c)) for r in rows for c in cols)
    h=V.render(R,tbl); assert 'warning' in h and 'DAX *' in h and '4.90% (d 2026-12-08) *' in h
    assert 'DAX' not in V.summary_line(R,'')

def test_uk_daily_cross_checked_loosely_against_oecd_monthly():
    def get(u):
        if 'bankofengland' in u: return "DATE,IUDMNPY\n07 Dec 2026,6.40\n"
        if 'sdmx.oecd' in u and 'GBR' in u: return "STRUCTURE,TIME_PERIOD,OBS_VALUE\nX,2026-11,5.20\n"
        if 'sdmx.oecd' in u and 'IND' in u: return "STRUCTURE,TIME_PERIOD,OBS_VALUE\nX,2026-11,7.28\n"
        raise IOError
    H={p:ser(np.full(1200,1.0)) for p in W.FXPAIR.values()}
    R=W.fetch({},'2026-12-10T08:00+00:00',log=lambda m:None,get=get,hist=lambda tk:H,get_pe=lambda t:None)
    b={r['id']:r for r in R['bonds']['rows']}
    assert b['UK']['y10'] is None and 'second source' in b['UK']['y10_warn']          # 6.40 vs 5.20 monthly: over 0.6pp
    assert b['India']['y10']==7.28 and b['India']['y10_freq']=='monthly'

def test_gdp_falls_back_to_world_bank_with_checks():
    def wbj(rows): return json.dumps([{"page":1},[{"date":d,"value":v} for d,v in rows]])
    def get(u):
        if 'imf.org' in u: return '<html>blocked</html>'
        if 'api.worldbank.org' in u:
            if '/USA/' in u: return wbj([('2027',2.1),('2026',2.2)])
            if '/IND/' in u: return wbj([('2027',7.2),('2026',6.6)])
            if '/JPN/' in u: return wbj([('2027',0.9),('2026',35.0)])          # 35% outside bounds
            if '/CHN/' in u: return wbj([('2027',1.0),('2026',4.5)])           # 2027 1.0 vs IMF 4.2: over 2pp
            raise IOError
        raise IOError
    old={'gdp':{'at':'2026-10-01T00:00+00:00','year':2026,'source':'IMF','v':{'CHN':[4.8,4.2]}}}
    H={p:ser(np.full(1200,1.0)) for p in W.FXPAIR.values()}
    R=W.fetch(old,'2026-12-10T08:00+00:00',log=lambda m:None,get=get,hist=lambda tk:H,get_pe=lambda t:None)
    g=R['gdp']; assert g['source']=='World Bank' and g['v']['USA']==[2.2,2.1] and g['v']['IND']==[6.6,7.2]
    assert g['v']['JPN']==[None,0.9] and g['v']['CHN']==[4.5,None] and 'HKG' not in g['v']
    assert next(r for r in R['indexes']['rows'] if r['id']=='nifty')['gdp_y']==6.6
    tbl=lambda rows,cols,hdr=None,**k:"".join(str(r.get(c)) for r in rows for c in cols)
    assert 'World Bank Global Economic Prospects' in V.render(R,tbl)

def test_gdp_fill_oecd_and_emde():
    eo="REF_AREA,TIME_PERIOD,OBS_VALUE\nDEU,2026,0.96\nDEU,2027,1.03\nKOR,2026,3.78\nKOR,2027,25.0\n"
    wb=json.dumps([{},[{'date':'2026','value':3.6},{'date':'2027','value':4.2}]])
    get=lambda u: eo if 'oecd' in u else wb
    g=W.fill_gdp(get,{'year':2026,'source':'World Bank','v':{'USA':[2.2,2.1]}},{},log=lambda m:None)
    assert g['v']['DEU']==[1.0,1.0] and g['v']['KOR']==[3.8,None] and g['v']['OEMDC']==[3.6,4.2]   # 25% out of bounds: dropped
    assert g['src']['DEU']=='OECD Economic Outlook' and 'EMDE' in g['src']['OEMDC'] and 'FIN' not in g['v']
    n=V.gdp_note(g); assert 'refreshed daily' in n and 'Korea: OECD' in n and 'cached monthly' not in n
    assert 'Hong Kong' not in V.gdp_note({'source':'IMF','year':2026,'v':{}}) and 'refreshed monthly' in V.gdp_note({'source':'IMF'})

def test_uk_2y_curve_and_chinabond_parsers():
    import io, zipfile
    df=pd.DataFrame([[None,'UK nominal spot curve',None],[None,None,None],['Maturity',None,None],['years:',0.5,2.0],[None,None,None],
                     [pd.Timestamp('2026-12-08'),4.4,4.6],[pd.Timestamp('2026-12-09'),4.41,4.655]])
    x=io.BytesIO(); df.to_excel(x,sheet_name='4. spot curve',header=False,index=False)
    z=io.BytesIO(); zipfile.ZipFile(z,'w').writestr('GLC Nominal daily data current month.xlsx',x.getvalue())
    assert W.boe_curve(2.0,lambda u:z.getvalue())==(4.655,'2026-12-09')
    page="<p>2026-12-10</p><tr><td>2Yr</td><td>1.12</td></tr><tr><td>10Yr</td>\n<td>1.52</td></tr>"
    assert W.chinabond('2Yr',lambda u:page)==(1.12,'2026-12-10') and W.chinabond('10Yr',lambda u:page)==(1.52,'2026-12-10')

def test_official_gdp_taiwan_hong_kong():
    lst='<a href="News_Content.aspx?n=4438&s=236907" title="GDP: Preliminary Estimate for 2026Q3, Outlook for 2026-27"   >'
    rel='<p>the real GDP is predicted to grow by 13.28% and 6.51% in 2026 and 2027, respectively.</p>'
    hk='<p>the real GDP growth forecast for 2026 as a whole is revised up to 4.8%, from 3.5% - 4.5% in August</p>'
    get=lambda u: lst if 'news.aspx' in u else (rel if 'News_Content' in u else hk)
    assert W.dgbas_gdp(get,2026)==[13.28,6.51] and W.hk_gdp(get,2026)==[4.8,None] and W.hk_gdp(get,2027)==[None,None]
    o=W.official_gdp(get,2026,{'source':'IMF','year':2026,'v':{'TWN':[8.0,4.3]}},{'TWN','HKG'},log=lambda m:None)
    assert o['TWN'][0]==[None,6.51] and o['HKG'][0]==[4.8,None]   # 13.28 is over 4pp from the IMF's 8.0: held back
    assert W.hk_gdp(lambda u:'real GDP growth forecast for 2026 is maintained at 2% - 3%',2026)==[2.5,None]
