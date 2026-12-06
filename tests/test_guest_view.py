"""Guest Long-term tab shows only public 200-day rule facts; the leak guard catches any position detail."""
import guest_view as GV
LT={'NVDA':{'ticker':'NVDA','rule':'long_term_200dma','shares':80,'cost_usd':115.9,'close':138.81,'sma200':201.22,'vs_200d_pct':-31.0,
    'value_usd':11105,'value_eur':10281,'pnl_pct':19.8,'pnl_usd':1833,'earnings':'2027-02-24','pending':False,'status':'long-term hold: ...'}}
HOLD={'ARM':{},'ANT':{}}
NAMES={'NVDA':'NVIDIA','ARM':'Arm Holdings','ANT':'Antero'}
name=NAMES.get
def table(rows,cols,hdr=None): return "<table><tr>"+"".join(f"<th>{h}</th>" for h in hdr)+"</tr>"+"".join("<tr>"+"".join(f"<td>{r.get(c)}</td>" for c in cols)+"</tr>" for r in rows)+"</table>"
def page(lt): return "<html><a href=/logout>Log out</a><label>Long-term</label>"+lt+"<p>Swing setups for MSFT</p></html>"
def test_guest_lt_public_fields_only():
    s=GV.guest_lt(LT,table,True)
    assert 'NVDA' in s and '138.81' in s and '201.22' in s and '-31.0' in s and 'alert state' in s and GV.CHART in s
    for bad in ('80</td>','115.9','11105','10,281','1833','19.8','hold','shares','cost','P&L','€'): assert bad not in s, bad
def test_state_above_and_pending():
    assert GV.state({'close':210,'sma200':200})=='above the 200-day: no alert'
    assert GV.state({'close':190,'sma200':200,'pending':True}).endswith('(pending close)')
def test_clean_guest_page_passes():
    assert GV.leak_check(page(GV.guest_lt(LT,table,True)),HOLD,LT,name)==[]
def test_longterm_ticker_outside_section_fails():
    assert 'NVDA' in GV.leak_check(page(GV.guest_lt(LT,table,True))+"<p>NVDA</p>",HOLD,LT,name)
def test_private_details_inside_section_fail():
    for inj in ('<td>shares 80</td>','<td>cost 115.9</td>','<td>P&amp;L 19.8%</td>','<p>long-term hold</p>','<td>value € 10,281</td>','<p>ARM</p>','<p>Your position</p>'):
        lt=GV.guest_lt(LT,table,True).replace(GV.END,inj+GV.END)
        assert GV.leak_check(page(lt),HOLD,LT,name), inj
def test_position_number_inside_section_fails():
    lt=GV.guest_lt(LT,table,True).replace(GV.END,'<td>1833</td>'+GV.END)
    assert 'lt:pnl_usd' in GV.leak_check(page(lt),HOLD,LT,name)
def test_malformed_markers_fail():
    assert GV.leak_check(page(GV.START+'x'),HOLD,LT,name)

SETUPS=[{'flag':'STRONG','ticker':'LLY','rule':'D','entry':1424.0,'stop':1317.2,'agree':['B','factor top 20%','RSI(2) oversold'],'eur':1000,'shares':0.816,'status':'OK','risk_eur':75},
        {'flag':None,'ticker':'MSFT','rule':'D','entry':400.0,'stop':370.0,'agree':['C'],'eur':900,'shares':2.0,'status':'OK','risk_eur':60}]
def test_strong_banner_owner_and_guest():
    o=GV.strong_banner(SETUPS,'RED',False); g=GV.strong_banner(SETUPS,'RED',True)
    assert 'STRONG' in o and 'LLY' in o and '0.816' in o and '1,000' in o and 'MSFT' not in o
    assert 'STRONG' in g and 'LLY' in g and '1424.0' in g
    for w in ('0.816','€',' sh','OK','1,000','size','risk'): assert w not in g
    assert GV.leak_check(page(g),HOLD,LT,name)==[]
    assert GV.strong_banner(SETUPS[1:],'RED',True)==''

def test_guest_ranks_renumbered_without_gaps():
    rows=[{'ticker':'RGA','rank':1},{'ticker':'ARM','rank':2},{'ticker':'AIZ','rank':3}]
    g=GV.ranked([r for r in rows if r['ticker'] not in HOLD])
    assert [(r['ticker'],r['rank_label']) for r in g]==[('RGA','#1'),('AIZ','#2')]
    b=GV.strong_banner([dict(SETUPS[0],rank=1)],'RED',True)
    assert '#1 ' in b and GV.leak_check(page(b),HOLD,LT,name)==[]
