"""Metals & FX (RULES.md 12): change maths, India-style units, stablecoin filter, cache fallback, rendering, fetch with fakes."""
import numpy as np, pandas as pd
import markets as MK, markets_view as MV

def ser(vals,end='2026-12-09'):
    return pd.Series(np.asarray(vals,float),index=pd.date_range(end=end,periods=len(vals),freq='D'))

def test_changes_calendar_lookbacks_and_52w():
    c=ser(np.linspace(100,200,400)); ch=MK.changes(c)
    assert ch['price']==200 and ch['hi52']==200 and ch['below_hi']==0
    assert round(ch['d1'],2)==round((200/c.iloc[-2]-1)*100,2)
    assert ch['w1']==round((200/c.iloc[-8]-1)*100,2) and ch['y1']==round((200/c.iloc[-366]-1)*100,2)
    assert MK.changes(ser([5.0])) is None

def test_gold_per_10g_and_silver_per_kg_in_inr():
    ch={'price':3110.35,'d1':0,'w1':0,'m1':0,'y1':0,'hi52':1,'lo52':1,'below_hi':0,'date':'x'}
    g=MK.metal_row('gold','Gold','troy oz',ch,90.0); s=MK.metal_row('silver','Silver','troy oz',dict(ch,price=31.1035),90.0)
    assert round(g['inr_local'])==round(3110.35*90/31.1035*10) and g['local_unit']=='10 g'
    assert round(s['inr_local'])==90000 and s['local_unit']=='kg'
    assert 'inr_local' not in MK.metal_row('copper','Copper','lb',ch,90.0)

def test_pick_crypto_drops_stablecoins_and_pegged_tokens():
    C=[{'id':'bitcoin','market_cap_rank':1,'current_price':50000,'price_change_percentage_1y_in_currency':-40},
       {'id':'tether','market_cap_rank':2,'current_price':1.0},{'id':'figure-heloc','market_cap_rank':3,'current_price':1.04,'price_change_percentage_1y_in_currency':0.6},
       {'id':'xrp','market_cap_rank':4,'current_price':0.95,'price_change_percentage_1y_in_currency':-60},{'id':'eth','market_cap_rank':5,'current_price':1500}]
    assert [c['id'] for c in MK.pick_crypto(C,3)]==['bitcoin','xrp','eth']

def test_merge_keeps_last_good_row_with_old_stamp():
    old=[{'id':'gold','price':1,'at':'2026-12-08T10:00+00:00'},{'id':'silver','price':2,'at':'2026-12-08T10:00+00:00'}]
    R=MK.merge(old,[{'id':'gold','price':3}],'2026-12-09T10:00+00:00',['gold','silver','copper'])
    assert [(r['id'],r['price'],r['at'][:10]) for r in R]==[('gold',3,'2026-12-09'),('silver',2,'2026-12-08')]

def hist_df(v): c=ser(np.linspace(v*0.8,v,400)); return pd.DataFrame({'Close':c,'High':c,'Low':c})
def test_fetch_with_fakes_and_coingecko_failure_falls_back_to_yahoo():
    def hist(tk,period='13mo'): return {t:hist_df({'USDINR=X':90,'EURUSD=X':1.1,'USDCNY=X':7.2}.get(t,100)) for t in tk if t!='ALI=F'}
    def bad(url,params): raise TimeoutError
    old={'metals':{'updated':'2026-12-08T10:00+00:00','rows':[{'id':'aluminium','item':'Aluminium','unit':'metric ton','price':2800,'at':'2026-12-08T10:00+00:00'}]}}
    M=MK.fetch(old,'2026-12-09T10:00+00:00',log=lambda m:None,get_json=bad,hist=hist,get_text=lambda u:(_ for _ in ()).throw(TimeoutError()))
    ids=[r['id'] for r in M['metals']['rows']]
    assert ids==['gold','silver','platinum','palladium','copper','aluminium'] and M['metals']['rows'][-1]['at'].startswith('2026-12-08')
    assert len(M['fx']['rows'])==10 and round(next(r for r in M['fx']['rows'] if r['id']=='CNY')['price'],2)==round(90/7.2,2)
    assert next(r for r in M['fx']['rows'] if r['id']=='JPY')['price']==100*100   # JPY per 100
    assert M['crypto']['rows'] and M['crypto']['rows'][0]['source'].startswith('Yahoo')

def tbl(rows,cols,hdr=None,nolink=False,**kw): return "<table>"+"".join("<tr>"+"".join(f"<td>{r.get(c)}</td>" for c in cols)+"</tr>" for r in rows)+"</table>"
def test_render_marks_cached_rows_and_summary_line():
    M={'metals':{'updated':'2026-12-09T10:00+00:00','rows':[{'id':'gold','item':'Gold','unit':'troy oz','price':3800.0,'inr':1,'inr_local':120000.0,'local_unit':'10 g','d1':1.234,'w1':None,'m1':0,'y1':0,'hi52':3900,'lo52':3000,'below_hi':2.5,'at':'2026-12-09T10:00+00:00'},
                               {'id':'silver','item':'Silver','unit':'troy oz','price':46.0,'d1':-1,'hi52':50,'lo52':30,'below_hi':8,'at':'2026-12-08T10:00+00:00'}]},
       'fx':{'updated':None,'rows':[]},'eur':{},'crypto':{'updated':'2026-12-09T10:00+00:00','rows':[{'id':'bitcoin','item':'Bitcoin (BTC)','price':50000,'eur':45000.0,'d1':2.0,'at':'2026-12-09T10:00+00:00'}]}}
    h=MV.render(M,tbl)
    assert 'Silver *' in h and 'last good value' in h and '12:00 Helsinki' in h and 'import duty and GST' in h and '₹120,000.00 / 10 g' in h and '+1.23%' in h
    s=MV.summary_line(M,'<button>go</button>')
    assert '$3,800.00 (+1.23%)' in s and '€45,000.00 (+2.00%)' in s and '<b>EUR/INR</b> –' in s and 'go' in s
    assert 'No data yet' in MV.render({},tbl)

ROW={'id':'gold','unit':'troy oz','price':3850.0,'d1':1.0,'date':'2026-12-09'}
def test_mismatch_rule_against_second_source():
    assert MK.check(ROW,'metals',3825.0,'spot',today='2026-12-09') is None                 # 0.65%: ok
    assert 'over 1.5%' in MK.check(ROW,'metals',3750.0,'spot',today='2026-12-09')          # 2.7%: blocked
    c={'id':'bitcoin','price':50000.0,'d1':5.0}
    assert MK.check(c,'crypto',48800.0,'Yahoo') is None and 'over 3%' in MK.check(c,'crypto',48000.0,'Yahoo')
    assert MK.check(dict(ROW,id='copper',unit='lb',price=5.0),'metals',prev={'price':4.0}) and MK.check(dict(ROW,id='copper',unit='lb',price=5.0),'metals',prev={'price':4.9}) is None

def test_bounds_bad_prices_units_and_stale():
    for p in (0,-1,float('nan'),None): assert 'price' in MK.check(dict(ROW,price=p),'metals')
    assert '15% bound' in MK.check(dict(ROW,d1=-16.0),'metals') and MK.check(dict(id='EUR',price=100.0,d1=-14.0),'fx') is None
    assert '40% bound' in MK.check({'id':'x','price':1.0,'d1':41.0},'crypto')
    assert 'wrong unit' in MK.check({'id':'aluminium','unit':'metric ton','price':2.81,'d1':0},'metals')   # per kg, not per ton
    assert 'trading days old' in MK.check(dict(ROW,date='2026-12-03'),'metals',today='2026-12-09')
    assert MK.check(dict(ROW,date='2026-12-04'),'metals',today='2026-12-09') is None                    # Fri -> Wed = 3 trading days

def test_ecb_refs_derive_inr_crosses():
    xml="<Cube time='2026-12-09'><Cube currency='USD' rate='1.0880'/><Cube currency='JPY' rate='170.0'/><Cube currency='INR' rate='100.6385'/></Cube>"
    R,d=MK.ecb_refs(xml)
    assert d=='2026-12-09' and round(R[('fx','USD')],3)==round(100.6385/1.088,3) and round(R[('fx','JPY')],2)==round(100.6385/170*100,2)
    assert R[('fx','EUR')]==100.6385 and R[('eur','EUR/USD')]==1.088 and round(R[('fx','AED')],3)==round(100.6385/1.088/3.6725,3)

def test_failed_check_keeps_last_good_value_with_warning():
    def hist(tk,period='13mo'): return {t:hist_df({'USDINR=X':90,'EURUSD=X':1.1,'USDCNY=X':7.2}.get(t,100)) for t in tk}
    xml="<Cube time='2026-12-09'><Cube currency='USD' rate='1.0'/><Cube currency='INR' rate='50.0'/></Cube>"   # ECB says 50, Yahoo 90: blocked
    old={'fx':{'updated':'2026-12-08T10:00+00:00','rows':[{'id':'USD','item':'USD/INR','price':89.0,'at':'2026-12-08T10:00+00:00'}]}}
    M=MK.fetch(old,'2026-12-09T10:00+00:00',log=lambda m:None,get_json=lambda u,p:(_ for _ in ()).throw(TimeoutError()),hist=hist,get_text=lambda u:xml)
    usd=next(r for r in M['fx']['rows'] if r['id']=='USD'); eur=next(r for r in M['fx']['rows'] if r['id']=='EUR')
    assert usd['price']==89.0 and usd['at'].startswith('2026-12-08') and 'ECB' in usd['warn'] and M['fx']['status']=='warning'
    assert 'price' not in eur and eur['warn']                                   # no last good value: shown as '–'
    h=MV.render(M,tbl); assert 'warning' in h and 'USD/INR *' in h and 'not updated' in h

def test_euribor_checks_and_mortgage_mark():
    import euribor as EB, pandas as pd
    idx=pd.bdate_range('2025-11-01','2026-12-08')
    S={t[0]:pd.Series(2.5,index=idx) for t in EB.TENORS}
    S['6m']=pd.Series([3.0]*(len(idx)-1)+[3.5],index=idx)                          # 1-day +0.5pp: held back
    R={'3m':pd.Series([2.6],index=[idx[-1]])}                                      # second source 0.1pp off: held back
    old={'rows':[{'id':'6m','item':'6 months','rate':3.0,'date':'2026-12-05','at':'2026-12-06T08:00+00:00'}]}
    T=EB.build(S,R,old,'2026-12-10T08:00+00:00',pd.Timestamp('2026-12-10').date())
    r={x['id']:x for x in T['rows']}
    assert r['1w']['rate']==2.5 and r['1w']['d1']==0.0 and r['1w']['y1']==0.0 and not r['1w'].get('warn')
    assert r['6m']['rate']==3.0 and '0.3pp' in r['6m']['warn'] and 'euriborday' in r['3m']['warn'] and r['3m'].get('rate') is None
    assert 'mortgage' in r['3m']['item'] and T['status']=='warning'
    T2=EB.build(S,None,None,'2026-12-20T08:00+00:00',pd.Timestamp('2026-12-20').date())
    assert all('business days old' in x['warn'] for x in T2['rows'] if x['id']!='6m')
    xml='<period value="2026-12-08"><x><rate name="3 month (act/360)"><intr value="2.753" /></rate><rate name="Eonia (act/360)"><intr value="" /></rate></x></period>'
    assert float(EB.parse_bof(xml)['3m'].iloc[0])==2.753
    tbl=lambda rows,cols,hdr=None,**k:"".join(str(x.get(c)) for x in rows for c in cols)
    h=MV.render({"euribor":T},tbl); assert 'Source: <a href' in h and '3 months (your mortgage) ⚠' in h and '6 months * ⚠' in h and '+0.000pp' in h
