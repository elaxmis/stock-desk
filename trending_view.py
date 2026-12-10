"""Global trending tab (RULES.md 15): top 50 by the trending score across European large caps (STOXX 600 proxy),
OMX Helsinki 25, Nikkei 225 and Hang Seng. Global (shown under US and India). Guest page: names matching an owner holding
(ticker or company name) are removed and ranks renumbered. Pure rendering with s3_dashboard.py's table(). Display only."""
import html
import guest_view as GV
from markets_view import hel, money
e=html.escape
SYM={'EUR':'€','GBp':'p','CHF':'CHF ','SEK':'SEK ','DKK':'DKK ','NOK':'NOK ','JPY':'¥','HKD':'HK$'}
def visible(rows,guest,held,held_names):
    """Guest: drop rows whose ticker (without the exchange suffix) or company name matches a holding."""
    if not guest: return list(rows)
    return [r for r in rows if not GV._hits(f"{str(r['ticker']).split('.')[0]} {r.get('name') or ''}",list(held),list(held_names))]
def render(T,table,guest=False,held=(),held_names=()):
    if not T: return "<h2>Global trending</h2><p class=note>No data yet. The next run fills this tab.</p>"
    R=visible(T.get('rows') or [],guest,held,held_names); Hd=visible(T.get('held') or [],guest,held,held_names)
    def fmt(r,i):
        c=r.get('currency'); loc=(f"{r['close']:,.0f}p" if c=='GBp' else money(r['close'],SYM.get(c,'')))
        return {'rank':i+1,'ticker':r['ticker']+(' *' if r.get('held') else ''),'name':r.get('name'),'index':r.get('index'),'cur':c,'loc':loc,'eur':money(r.get('eur'),'€'),
                'd1':f"{r['d1']:+.2f}%" if r.get('d1') is not None else None,'m1':f"{r['m1']:+.2f}%" if r.get('m1') is not None else None,
                'vs':f"{r['vol_surge']:.2f}×" if r.get('vol_surge') else None,'bh':f"{-r['below_hi']:+.2f}%" if r.get('below_hi') is not None else None,
                'hi':money(r.get('hi52'),SYM.get(c,'') if c!='GBp' else ''),'lo':money(r.get('lo52'),SYM.get(c,'') if c!='GBp' else ''),'score':r.get('score')}
    rows=[fmt(r,i) for i,r in enumerate(R)]
    fw=T.get('fx_warn') or {}
    warn=[f"{r['ticker']}: {r['warn']}" for r in Hd]+[f"{c} prices: {w} (no € price)" for c,w in fw.items()]
    badge=("<span class='tag no'>⚠ warning</span> "+e('; '.join(warn[:15]))+" — held back, last good values in the list below marked *") if warn else "<span class='tag ok'>✓ checked</span>"
    held_tbl=(f"<h3>Held back by the checks</h3>"+table([fmt(r,i) for i,r in enumerate(Hd)],['ticker','name','loc','eur','m1','score'],['ticker','company','last good price','€','1 m %','score'],nolink=True)) if Hd else ''
    return (f"<h2>Global trending top {len(rows)}</h2><div class=note>{badge} Updated {e(hel(T.get('updated')) or 'never')} (daily). Universe {T.get('n','?')} names: European large caps as a STOXX 600 proxy "
            "(DAX, CAC 40, FTSE 100, AEX, IBEX 35, FTSE MIB, SMI, OMXS30, OMXC25, OBX, BEL 20, Euro Stoxx 50; there is no free STOXX 600 list), OMX Helsinki 25, Nikkei 225, Hang Seng. "
            f"{T.get('priced','?')} had Yahoo prices, {T.get('checked','?')} passed the checks. Score 0-100 = 40 × rank of the 1-month return + 30 × rank of the volume surge (5-day vs 50-day average) "
            "+ 30 × rank of closeness to the 52-week high. Prices in local currency (London in pence) and € (Yahoo FX checked against the ECB within 1.5%). Momentum watchlist, not a signal (RULES.md 15).</div>"
            +table(rows,['rank','ticker','name','index','cur','loc','eur','d1','m1','vs','bh','hi','lo','score'],
                   ['#','ticker','company','index','ccy','price (local)','price €','1 day %','1 month %','volume surge','% vs 52-wk high','52-wk high','52-wk low','score'])+held_tbl)
def summary_line(T,go,guest=False,held=(),held_names=()):
    R=visible((T or {}).get('rows') or [],guest,held,held_names)[:5]
    if not R: return ''
    return "<h3>Global trending</h3><div class=note>"+' · '.join(f"<b>{e(r['ticker'])}</b> {e(r.get('name') or '')} {r['m1']:+.1f}% (1 m)" for r in R)+"</div>"+go
