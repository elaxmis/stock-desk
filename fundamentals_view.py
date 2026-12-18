"""Fundamentals tab and the show/hide fundamentals block under the setups tables (RULES.md 16). Pure rendering with s3_dashboard.py's
table() helper; the guest page drops held names. Display only: the score is not used by the rules, the ranking or alerts."""
import html
from screens_view import big
from markets_view import hel
e=html.escape
F_COLS=[('fpe','fwd P/E',1),('peg','PEG',2),('rev_yoy','revenue YoY %',1),('rev_cagr3','revenue 3y CAGR %',1),('ni_yoy','earnings YoY %',1),('ni_cagr3','earnings 3y CAGR %',1),
        ('op_margin','op. margin %',1),('roe','ROE %',1),('de','D/E x',2),('fcf_yield','FCF yield %',1),('net_cash_mcap','net cash / mcap %',1),('beta','beta',2)]
def _v(r,k,d):
    v=r.get(k); held=k in (r.get('held') or [])
    if v is None:
        if held: return '–⚠'
        return 'n/m' if r.get('financial') and k in ('net_cash','net_cash_mcap','de') else None
    return f"{v:,.{d}f}"+('*' if held else '')+('°' if k in (r.get('from_sec') or []) else '')
def _check(r):
    if r['market']=='IN': return 'bounds only'
    c=r.get('checks') or {}
    if not c: return 'SEC n/a'
    off=[k.replace('_',' ') for k,v in c.items() if v=='off']; sec=[k.replace('_',' ') for k,v in c.items() if v=='sec']
    if off: return '⚠ SEC differs, held: '+', '.join(off)
    return 'SEC ✓'+(' (from SEC: '+', '.join(sec)+')' if sec else '')
AREAS=[('profitability','Prof',25),('valuation','Val',20),('growth','Gro',15),('financial_health','Health',10),('business_quality','Qual',10),
       ('governance','Gov',10),('shareholder','Ret',5),('sentiment','Sent',5)]
AREA_NAMES={a.replace('_',' ') for a,_,_ in AREAS}
def _sc(r):
    """Scorecard cells: absolute score, verdict, flags, area points and the per-measure reasons (expandable)."""
    s=r.get('sc') or {}
    if not s: return {'sc_s':None,'verdict_s':None,'flags_s':None,'areas_s':None,'why_h':None}
    v=s.get('verdict') or '–'
    if s.get('incomplete') and v!='Incomplete': v=f"Incomplete ({v})"
    ar=' · '.join(f"{lab} {s['areas'][a]:.0f}/{w}" for a,lab,w in AREAS if (s.get('areas') or {}).get(a) is not None)
    grp=[]; cur=None   # one heading per area instead of a prefix on every line
    for w in s.get('why') or []:
        a,_,rest=w.partition(': ')
        if a in AREA_NAMES:
            if a!=cur: grp.append(f"<b>{e(a)}</b>"); cur=a
            grp.append(e(rest))
        else: cur=None; grp.append(e(w))
    why="<br>".join(grp)
    return {'sc_s':None if s.get('score') is None else f"{s['score']:.0f}",'verdict_s':v,'flags_s':', '.join(x.replace('_',' ') for x in s.get('flags') or []) or None,
            'areas_s':ar or None,'why_h':f"<details><summary>why ({e(s.get('missing',''))} N/A)</summary><div class=why>{why}</div></details>" if why else None}
def rows(F,market,guest,held,only=None):
    it=(F or {}).get('items') or {}; hide=set(held or ()) if guest else set()
    L=[r for t,r in it.items() if r.get('market')==market and t not in hide]
    L.sort(key=lambda r:-(r.get('score') or 0)); cur='INR' if market=='IN' else 'USD'
    out=[]
    for i,r in enumerate(L):   # ranks renumbered over the visible rows (the guest page must not show gaps where held names were)
        if only is not None and r['ticker'] not in only: continue
        x=dict(r,score_s=f"{r['score']:.0f}",rank_s=f"{i+1}/{len(L)}",mcap_s=big(r.get('mcap'),cur),nc_s=(big(r.get('net_cash'),cur) if r.get('net_cash') is not None else ('n/m' if r.get('financial') else None)),
               prom_s=_v(r,'promoter',1),check=_check(r),parts=' / '.join(f"{round(r['g_'+g]*100)}" for g in ('growth','valuation','balance','quality','sentiment')))
        for k,_,d in F_COLS: x[k+'_s']=_v(r,k,d)
        x.update(_sc(r)); out.append(x)
    return out
def _cols(market):
    nm=[] if market=='US' else ['name']; nh=[] if market=='US' else ['company']
    pr=['prom_s'] if market=='IN' else []; ph=['promoter/insider %'] if market=='IN' else []
    cols=['rank_s','ticker']+nm+['sector','sc_s','verdict_s','why_h','flags_s','areas_s','score_s','parts']+[k+'_s' for k,_,_ in F_COLS]+['nc_s','mcap_s']+pr+['check','at']
    hdr=['rank','ticker']+nh+['sector','scorecard 0-100','verdict','measures','red flags','area points','percentile score','growth / value / balance / quality / sentiment']+[h for _,h,_ in F_COLS]+['net cash','market cap']+ph+['check','fetched']
    return cols,hdr
SC_NOTE={
 'US':("<b>Scorecard 0-100</b> (absolute, not a ranking): each measure gets 0-5 from fixed bands (config/fundamentals_score.yaml; open 'why' for the value, band and score of each), "
       "the area score is the mean band score scaled to its weight: profitability 25 (ROIC and ROE 3y avg, op. margin vs sector, FCF-positive years), valuation 20 (forward P/E and "
       "EV/EBITDA vs the sector median, PEG, owner FCF yield = cash from operations − capex − stock comp), growth 15 (5y revenue and EPS CAGR, years of growth), financial health 10 "
       "(D/E, interest coverage, net debt/EBITDA, current ratio), business quality 10 (gross margin level and stability, years with ROIC ≥ 12%, years revenue fell), management & "
       "governance 10 (restatements, auditor changes and late filings from SEC filings in 3y, 5y share dilution, ROIC trend), shareholder returns 5 (dividends + net buybacks / market cap), "
       "sentiment 5 (analyst target upside). Statements from SEC filings (~10 years); EPS growth = net income per diluted share, split-adjusted within each 10-K. Missing = N/A (the area "
       "is rescaled, never 0); over 25% N/A = Incomplete. Red flags subtract points (floor 0); two high-severity flags = Avoid whatever the score. Banks, insurers and other financials: "
       "debt measures n/m; ROA and equity/assets instead. Going-concern / material-weakness wording found by SEC full-text search is shown as a check, not scored (it also matches "
       "risk-factor text). Insider buying/selling is not included (one Form 4 request per filing is beyond the run budget). Verdicts: 80+ Strong, 65-79 Good, 50-64 Watchlist, under 50 Avoid. "),
 'IN':("<b>Scorecard 0-100</b> (absolute, not a ranking): fixed 0-5 bands per measure (config/fundamentals_score.yaml; open 'why'), areas weighted as on the US page; statements "
       "from Yahoo (about 4 years, so growth is over 3 years), sanity-bounded; promoter holding and pledge from NSE filings (pledge over 25% = high-severity flag), Yahoo insider % if NSE "
       "has no record. Missing = N/A (area rescaled); over 25% N/A = Incomplete. Two high-severity flags = Avoid. Banks and NBFCs: ROA and equity/assets instead of debt measures. ")}
def note(F,market):
    uni='S&P 500 + Nasdaq-100 + S&P 400 (the swing universe)' if market=='US' else 'Nifty 500'; n=((F or {}).get('counts') or {}).get(market,0); N=((F or {}).get('universe') or {}).get(market,0)
    chk=("Cross-check against SEC EDGAR filings, like for like: the latest fiscal year's revenue and net income (Yahoo passes if it matches any figure the company filed for "
         "that year, within 3%), and cash and debt rebuilt from the same balance sheet under each definition (with or without short-term investments, short-term borrowings "
         "and leases; within 10% or 1% of market cap). When Yahoo's revenue or net income matches none, growth is rebuilt from the filed annual figures (marked °); a cash or debt "
         "mismatch is held back (last good with *, or –⚠), never replaced, as totals rebuilt from filing tags can be partial. Banks, insurers and other financials: net cash and D/E are n/m, and a revenue mismatch is held back (definitions differ). ") if market=='US' else \
        ("Check: no free second source for Indian fundamentals is reachable, so values are only sanity-bounded (out-of-range values are dropped). "
         "Promoter/insider % = Yahoo's insider holding, which for Indian companies is mostly the promoter group. ")
    return (f"<div class=note>Fundamentals: {e(uni)}, {n} of {N} names so far. Source: Yahoo Finance (forward P/E, PEG, margins, ROE, D/E, cash, debt, FCF, beta; "
            f"annual revenue and net income for YoY and 3-year CAGR; earnings = net income, as Yahoo no longer gives annual EPS). {chk}"
            f"Updated {e(hel((F or {}).get('updated')) or 'never')}; each name is refreshed weekly or 2 days after its earnings date, a batch per run. "
            "<b>Score 0-100</b>, ranked within the market: growth 35 (revenue and earnings YoY and 3y CAGR), valuation 25 (lower forward P/E and PEG), "
            "balance sheet 20 (net cash / market cap, lower D/E), quality 10 (operating margin, ROE), sentiment 10 (analyst target upside; revisions have no free source). "
            "Each part is a percentile within the market; a missing value counts as average. Display only, not a signal: the backtest (Backtest tab) decides whether it may ever filter swing setups. "
            +SC_NOTE[market]+"</div>")
def tab(F,market,guest,held,table,disp=lambda t:t):
    if not F or not F.get('items'): return "<h2>Fundamentals</h2><p class=note>No data yet. The weekly refresh fills this tab over the next runs.</p>"
    R=[dict(r,ticker=disp(r['ticker'])) for r in rows(F,market,guest,held)]; c,h=_cols(market)
    return "<h2>Fundamentals</h2><style>div.why{min-width:440px;font-size:12px;line-height:1.35;white-space:normal}@media (max-width:768px){div.why{min-width:220px;max-width:280px}}</style>"+note(F,market)+table(R,c,h,market=market,minf=('sc_s','min scorecard'),raw=('why_h',))
def toggle(F,tickers,market,guest,held,table,disp=lambda t:t):
    """Collapsed block under a setups table: the same fundamentals for the names in that table."""
    R=[dict(r,ticker=disp(r['ticker'])) for r in rows(F,market,guest,held,only=set(tickers))]
    if not R: return ''
    c,h=_cols(market); k=c.index('why_h'); c=c[:k]+c[k+1:]; h=h[:k]+h[k+1:]   # reasons only in the Fundamentals tab (page size)
    return (f"<details class=fund><summary>Show / hide fundamentals for these {len(R)} names</summary><div class=note>Score and measures as in the Fundamentals tab "
            f"(updated {e(hel(F.get('updated')) or 'never')}); display only, not used by the ranking.</div>{table(R,c,h,market=market,raw=('why_h',))}</details>")
