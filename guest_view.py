"""Guest-safe Long-term tab and the guest page leak guard (pure functions, unit-tested in tests/test_guest_view.py).
The guest Long-term tab shows only public market facts for the long-term rule (close, 200-day, distance, alert state):
never share counts, cost basis, value, P&L, size, or wording that says the owner holds it."""
import html, re
e=html.escape
START,END='<!--lt-guest-->','<!--/lt-guest-->'
CHART='rule200.png'   # copy of longterm.png (price, 50-day, 200-day only; no cost or stop lines)
PUBLIC_FIELDS=('ticker','close','sma200','vs_200d_pct','state','earnings')
PRIVATE_WORDS=('shares','share count','cost','value','p&l','p&amp;l','pnl','profit','loss','position','positions','holding','holdings',
               'hold','held','holds','owner','owned','own','your','yours','size','sized','€','bought','buy','sell','entry','portfolio','avg price')
PAGE_WORDS=('your holdings','your swing holdings','holdings.png','longterm.png','long-term holdings','trade tracker','swing book',
            '<th>shares</th>','<th>cost $</th>','p&amp;l','<th>size €</th>','<th>risk €</th>','already held','incl.')
def state(h):
    below=h['close']<h['sma200']
    s='below the 200-day: alert state' if below else 'above the 200-day: no alert'
    return s+(' (pending close)' if h.get('pending') else '')
def lt_rows(long_term):
    return [{'ticker':t,'close':h['close'],'sma200':h['sma200'],'vs_200d_pct':h['vs_200d_pct'],'state':state(h),'earnings':h.get('earnings')} for t,h in long_term.items()]
def guest_lt(long_term,table,has_chart):
    body=(f"<h2>Long-term rule watch</h2><div class=note>A long-term rule, separate from swing: no stops, targets or caps. "
          f"It alerts once on a finished close below the 200-day average (info once when back above).</div>"
          f"{table(lt_rows(long_term),list(PUBLIC_FIELDS),['ticker','close','200-day','vs 200-day %','rule state','earnings'])}"
          +(f"<img src={CHART} alt='price with 50-day and 200-day averages'>" if has_chart else ''))
    return START+body+END
def _hits(text,tickers,names):
    hits=[t for t in tickers if re.search(rf'(?<![A-Za-z0-9]){re.escape(t)}(?![A-Za-z0-9])',text)]
    return hits+[n for n in names if n and n.lower() in text.lower()]
def leak_check(page,holdings,long_term,name):
    """Outside the guest Long-term section: no held ticker or company name and no holdings wording.
    Inside it: long-term tickers allowed, but no swing holding, no private wording, no position numbers."""
    if page.count(START)>1 or page.count(END)!=page.count(START): return ['malformed long-term section']
    i,j=page.find(START),page.find(END)
    lt=page[i:j] if i>=0 else ''; rest=page[:i]+page[j:] if i>=0 else page
    held=list(holdings)+list(long_term)
    leaks=_hits(rest,held,[name(t) for t in held])
    low=rest.lower(); leaks+=[w for w in PAGE_WORDS if w in low]
    leaks+=['lt:'+x for x in _hits(lt,list(holdings),[name(t) for t in holdings])]
    text=re.sub(r'<[^>]+>',' ',lt).lower()
    leaks+=['lt:'+w for w in PRIVATE_WORDS if re.search(rf'(?<![a-z]){re.escape(w)}(?![a-z])',text)]
    for h in long_term.values():
        for k in ('cost_usd','value_usd','value_eur','value_inr','pnl_usd','pnl_eur'):
            v=h.get(k)
            if v is None: continue
            forms={str(v),f"{v:,}",f"{v:,.2f}"}
            if any(re.search(rf'(?<![\d.,]){re.escape(f)}(?![\d])',lt) for f in forms): leaks.append(f'lt:{k}')
    return leaks
STRONG_PUBLIC=('rank','ticker','rule','entry','stop','agree')
def ranked(setups):
    """Number setups #1, #2, ... in the order given (already best first by the ranking score, RULES.md 4.2).
    Used after the guest view removes held names, so the guest numbering has no gaps that would hint at a holding."""
    return [dict(r,rank=i+1,rank_label=f"#{i+1}") for i,r in enumerate(sorted(setups,key=lambda r:r.get('rank',10**6)))]
def strong_banner(setups,light,guest,label=lambda t:t,red_text=None):
    """Prominent STRONG-opportunity box (RULES.md 5.1). setups: rows already filtered for the viewer (guest: held tickers removed).
    Guest form shows only public signal facts (ticker, rule, entry, stop, agreeing signals): never size, shares, risk or status."""
    st=[r for r in setups if r.get('flag')=='STRONG']
    if not st: return ''
    def one(r):
        ag=r['agree'] if isinstance(r['agree'],str) else ', '.join(r['agree'])
        base=f"<li>{'#'+str(r['rank'])+' ' if r.get('rank') else ''}<b>{e(label(r['ticker']))}</b> · rule {e(str(r['rule']))} · entry ~{r['entry']} · stop {r['stop']} · {e(ag)}"
        if guest: return base+"</li>"
        return base+f" · <b>€{r['eur']:,} = {r['shares']:g} sh</b> · {e(r['status'])}</li>"
    head=(f"STRONG opportunity under a {e(light)} light" if light!='GREEN' else "STRONG opportunity")
    sub=("Passes the full GREEN entry rules plus a top-20% factor score, an extra confirmation (rule A or RSI oversold) and no earnings block, so it is allowed even in RED ("+e(red_text or 'RED: only STRONG setups, half size, up to 50% of the fund invested')+"). Act at the next open if you agree; nothing is ordered."
         if not guest else "Passes the full GREEN entry rules plus a top-20% factor score, an extra confirmation (rule A or RSI oversold) and no earnings block. Signal only, guidance not advice.")
    return f"<div class=strong><b>{head}</b><ul>{''.join(one(r) for r in st)}</ul><div class=note>{sub}</div></div>"
