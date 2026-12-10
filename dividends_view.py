"""Dividends tab (RULES.md 13): dividend payers by forward yield, buybacks (US from cash flow; India buyback offers from NSE),
per market. Pure rendering with s3_dashboard.py's table() helper; guest page drops held names and renumbers. Display only."""
import html
from screens_view import big
from markets_view import hel
e=html.escape
def _f(v,suf=''): return None if v is None else f"{v:,.2f}{suf}"
def rows(D,universe,market,guest,held):
    """{'div': payers by yield, 'bb': US buybacks by buyback yield, 'held': rows hidden by the checks}."""
    hide=set(held) if guest else set(); it=(D or {}).get('items') or {}; cur='INR' if market=='IN' else 'USD'
    base=[dict(it[u['Symbol']],name=u.get('Name') or None,sector=u.get('Sector') or None) for u in universe if u['Symbol'] in it and u['Symbol'] not in hide]
    div=sorted([r for r in base if r.get('yield')],key=lambda r:-r['yield'])
    X=(D or {}).get('_exdiv') or {}; xn=[]
    if X:
        import exdiv as XD
        for r in base:
            c,why=XD.cell(X,r['ticker'],r,market); r['next_ex']=c
            if why: xn.append(f"{r['ticker'].removesuffix('.NS')}: {why}")
    div=[dict(r,rank=i+1,yield_s=_f(r['yield'],'%'),rate_s=_f(r.get('rate')),payout_s=_f(r.get('payout'),'%'),cagr_s=_f(r.get('cagr5'),'%'),
              nc_s=big(r.get('net_cash'),cur),flag=('⚠ '+', '.join(r['trap'])) if r.get('trap') else None) for i,r in enumerate(div)]
    bb=sorted([r for r in base if market=='US' and r.get('buyback')],key=lambda r:-(r.get('buyback_yield') or 0))
    bb=[dict(r,rank=i+1,bb_s=big(r['buyback'],'USD'),bby_s=_f(r.get('buyback_yield'),'%'),sh_s=_f(r.get('shares_chg'),'%'),yield_s=_f(r.get('yield'),'%'),
             shy_s=_f(r.get('shareholder_yield'),'%')) for i,r in enumerate(bb)]
    return {'div':div,'bb':bb,'held':[r for r in base if r.get('warn')],'n':len(universe),'have':len(base),'xnotes':xn}
def exdiv_note(D,market,R):
    X=((D or {}).get('_exdiv') or {}).get(market) or {}
    if not X: return ''
    src=X.get('source') or ('Nasdaq dividend calendar' if market=='US' else 'NSE corporate actions')
    st=("" if X.get('status')=='ok' else "<b>Limited data:</b> the calendar fetch failed, so next ex-div is Yahoo's date only. ")
    return (f"<div class=note>{st}<b>Next ex-div</b>: {e(src)} (next 30 days, updated {e(hel(X.get('at')) or 'never')}, daily) with the amount per share, "
            "shown only when it fits the Yahoo annual dividend (–⚠ = hidden, ⚠ = the dates differ by over 3 days); other names show Yahoo's date. "
            +(e('; '.join(R['xnotes'][:10])) if R.get('xnotes') else '')+"</div>")
def tab(D,universe,market,guest,held,table,disp=lambda t:t):
    if not D: return "<h2>Dividends</h2><p class=note>No data yet. The weekly refresh fills this tab over the next runs.</p>"
    R=rows(D,universe,market,guest,held); show=lambda L:[dict(r,ticker=disp(r['ticker'])) for r in L]
    nm=[] if market=='US' else ['name']; nh=[] if market=='US' else ['company']; px='₹' if market=='IN' else '$'
    upd=hel(((D.get('updated') or {}).get(market)))
    uni='S&P 500 + Nasdaq-100' if market=='US' else 'Nifty 500'
    warn=(f"<div class=note><span class='tag no'>⚠ warning</span> {len(R['held'])} names hidden by the data checks: "+e('; '.join(f"{disp(r['ticker'])} ({r['warn']})" for r in R['held'][:12]))+"</div>") if R['held'] else "<div class=note><span class='tag ok'>✓ checked</span> every shown yield passed the checks</div>"
    h=(f"<h2>Dividends: {e(uni)}</h2><div class=note>Updated {e(upd or 'never')} (weekly; each name refreshed when its data is 7 days old). Data for {R['have']} of {R['n']} names; "
       f"{len(R['div'])} pay a dividend, ranked by forward yield (Yahoo annual dividend rate ÷ price). Payout = dividends ÷ earnings. Growth years = consecutive calendar years with a higher median payment; "
       "5-year growth %/yr from the dividend history. <b>⚠ possible yield trap</b>: yield over 10%, payout over 100%, or a dividend cut in the last 2 years. Display only, not a signal.</div>"+warn
       +exdiv_note(D,market,R)
       +table(show(R['div']),['rank','ticker']+nm+['sector','yield_s','rate_s','payout_s','flag','years','cagr_s','last_ex','next_ex','next_earn','pe','nc_s'],
              ['#','ticker']+nh+['sector','forward yield %',f'annual dividend {px}','payout %','yield trap?','growth years','5-yr growth %/yr','last ex-div','next ex-div','next earnings','P/E (trailing)','net cash'],market=market,minf=('yield_s','min yield %')))
    if market=='US':
        h+=(f"<h2>Buybacks: {e(uni)}</h2><div class=note>Last 12 months of share repurchases from the quarterly cash flow (Yahoo). Buyback yield = buybacks ÷ market cap; shareholder yield = dividend yield + buyback yield; "
            f"share count change over 1 year (negative = fewer shares). {len(R['bb'])} names bought back stock. Updated {e(upd or 'never')}.</div>"
            +table(show(R['bb']),['rank','ticker','sector','bb_s','bby_s','yield_s','shy_s','sh_s'],['#','ticker','sector','buybacks 12m','buyback yield %','dividend yield %','shareholder yield %','shares 1-yr change %'],market=market,minf=('bby_s','min buyback yield %')))
    else:
        B=D.get('india_buybacks') or {}; off=[dict(o,ticker=disp(o['ticker']),bp=_f(o.get('buyback_price')),px=_f(o.get('price')),prem=_f(o.get('premium'),'%')) for o in B.get('offers') or [] if not (guest and o['ticker'] in set(held))]
        lim=B.get('status')!='ok' or any(o.get('buyback_price') is None for o in off)
        h+=(f"<h2>Buyback offers (India)</h2><div class=note>{'<b>Limited data.</b> ' if lim else ''}Source: {e(B.get('source') or 'NSE corporate actions')}, updated {e(hel(B.get('at')) or 'never')}. "
            +("The NSE feed lists the company and record date; the buyback price and type are often missing there, so the premium is shown only when the price is known. Check the offer letter before acting. " if B.get('status')=='ok' else "The fetch failed, so nothing is shown rather than guessing. ")+"</div>"
            +(table(off,['ticker','company','record_date','type','bp','px','prem'],['ticker','company','record date','type','buyback price ₹','price ₹','premium %'],market='IN') if off else "<p class=note>No recent offers (or limited data).</p>"))
    return h
def summary_line(D,uni_us,uni_in,guest,held_us,held_in,go):
    if not D: return ''
    def top(L,k,n=5): return ' · '.join(f"{e(r['ticker'].removesuffix('.NS'))} {r[k]:.1f}%" for r in L[:n]) or '–'
    u=rows(D,uni_us,'US',guest,held_us); i=rows(D,uni_in,'IN',guest,held_in)
    return (f"<h3>Dividends</h3><div class=note><b>US yield</b> {top(u['div'],'yield')}<br><b>India yield</b> {top(i['div'],'yield')}<br><b>US buyback yield</b> {top(u['bb'],'buyback_yield')}</div>{go}")
