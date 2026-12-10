"""Metals & FX tab (RULES.md 12): metals, currencies vs INR, EUR block, crypto, from data/markets.json (markets.py).
Global: the same tab sits in the US and the India tab rows. Pure rendering with s3_dashboard.py's table() helper. Display only."""
import datetime as dt, html, zoneinfo
from screens_view import big
e=html.escape; HEL=zoneinfo.ZoneInfo('Europe/Helsinki')
def hel(iso):
    """ISO UTC stamp -> '10 Dec 01:27 Helsinki'."""
    if not iso: return None
    try: return dt.datetime.fromisoformat(iso).astimezone(HEL).strftime('%-d %b %H:%M')+' Helsinki'
    except Exception: return None
def money(v,sym=''):
    """Price text with sensible decimals: 3,846.50 / 46.88 / 0.8123 / 0.000012."""
    if v is None: return None
    a=abs(v); d=2 if a>=1 else (4 if a>=0.01 else 8)
    return f"{sym}{v:,.{d}f}"
def pct(v): return None if v is None else f"{v:+.2f}%"
CHG=['d1','w1','m1','y1']; CHH=['1 day %','1 week %','1 month %','1 year %']
def _rows(T,f,updated):
    out=[]
    for r in (T or {}).get('rows') or []:
        x=f(r) if r.get('price') is not None else {'ticker':r['item']}; x.update({k:pct(r.get(k)) for k in CHG})
        if (r.get('at') and updated and r['at']!=updated) or r.get('warn'): x['ticker']=x['ticker']+' *'; x['stale']=hel(r.get('at'))
        out.append(x)
    return out
def stamp(T,name):
    u=(T or {}).get('updated'); st=[r for r in (T or {}).get('rows') or [] if r.get('at') and r['at']!=u and not r.get('warn')]
    W=(T or {}).get('warnings') or {}
    badge=("<span class='tag no'>⚠ warning</span> " if W else ("<span class='tag ok'>✓ checked</span> " if (T or {}).get('status')=='checked' else ''))
    s=f"<div class=note>{badge}{e(name)} updated {e(hel(u) or 'never')}"
    if (T or {}).get('cross_checked'): s+=f" · {T['cross_checked']} cross-checked with a second source"
    for r in (T or {}).get('rows') or []:
        if r.get('warn'): s+=f" · <b>{e(r['item'])}</b> not updated: {e(r['warn'])}"+(f"; showing the last good value from {e(hel(r.get('at')) or '?')} (*)" if r.get('at') else '; no good value yet (–)')
    if st: s+=" · * = last good value, fetch failed this run: "+e(', '.join(f"{r['item']} ({hel(r['at'])})" for r in st))
    return s+"</div>"
def pp(v): return None if v is None else f"{v:+.3f}pp"
def euribor(T,table):
    """Euribor block (RULES.md 12.2): rate with fixing date, 1-day / 1-month / 1-year change in percentage points; 3-month marked as the mortgage rate."""
    if not T: return "<h3 id=mf_euribor>Euribor</h3><p class=note>No data yet. The next run fills this table.</p>"
    rows=[]
    for r in T.get('rows') or []:
        x={'ticker':r['item'],'rate':f"{r['rate']:.3f}%" if r.get('rate') is not None else None,
           'date':r.get('date'),'d1':pp(r.get('d1')),'m1':pp(r.get('m1')),'y1':pp(r.get('y1'))}
        if r.get('warn'): x['ticker']+=' * ⚠' if r.get('rate') is not None else ' ⚠'
        rows.append(x)
    return (f"<h3 id=mf_euribor>Euribor</h3>{stamp(T,'Euribor')}"
            +table(rows,['ticker','rate','date','d1','m1','y1'],['tenor','rate','fixing date','1 day','1 month','1 year'],nolink=True)
            +"<div class=note>Daily Euribor from the Bank of Finland (Suomen Pankki), published with a 24-hour delay, so the newest fixing is usually 1-2 business days old. "
             "Changes are in percentage points vs the last fixing on or before 1 / 30 / 365 days ago. Checked against euriborday.com (same date, within 0.02pp), 0-10% and a 1-day move under 0.3pp; "
             "a value that fails is held back (last good value with * ⚠, or –). Finnish mortgages mostly reset on 12-month or 3-month Euribor plus the bank's margin. "
             "Euribor® is administered by EMMI; shown here for personal, non-commercial information. Display only.</div>"
            +"<div class=note>Source: <a href='https://www.suomenpankki.fi/fi/tilastot/taulukot-ja-kuviot/korot/kuviot/korot_kuviot/euriborkorot_pv_chrt_fi/' target=_blank rel=noopener>Suomen Pankki</a></div>")
def render(M,table):
    if not M: return "<h2>Metals &amp; FX</h2><p class=note>No data yet. The next run fills this tab.</p>"
    mt=M.get('metals'); fx=M.get('fx'); eu=M.get('eur'); cr=M.get('crypto')
    mr=_rows(mt,lambda r:{'ticker':r['item'],'unit':r['unit'],'usd':money(r['price'],'$'),'inr':money(r.get('inr'),'₹'),
            'inr_local':(money(r['inr_local'],'₹')+' / '+r['local_unit']) if r.get('inr_local') else None,
            'hi52':money(r.get('hi52'),'$'),'lo52':money(r.get('lo52'),'$'),'below_hi':pct(-r['below_hi']) if r.get('below_hi') is not None else None if r.get('below_hi') is not None else None},mt and mt.get('updated'))
    fr=_rows(fx,lambda r:{'ticker':r['item'],'inr':money(r['price'],'₹'),'hi52':money(r.get('hi52'),'₹'),'lo52':money(r.get('lo52'),'₹'),'below_hi':pct(-r['below_hi']) if r.get('below_hi') is not None else None},fx and fx.get('updated'))
    er=_rows(eu,lambda r:{'ticker':r['item'],'inr':money(r['price'],'₹' if 'INR' in r['item'] else '$'),'hi52':money(r.get('hi52')),'lo52':money(r.get('lo52')),'below_hi':pct(-r['below_hi']) if r.get('below_hi') is not None else None},eu and eu.get('updated'))
    cc=_rows(cr,lambda r:{'ticker':r['item'],'eur':money(r.get('eur'),'€'),'usd':money(r['price'],'$'),'inr':money(r.get('inr'),'₹'),'mcap':big(r.get('mcap'),'USD'),
            'vol24':big(r.get('vol24'),'USD'),'below_ath':pct(-r['below_ath']) if r.get('below_ath') is not None else None},cr and cr.get('updated'))
    H=lambda *a:list(a)
    return ("<h2>Metals &amp; FX</h2><div class=note>Global (same view under US and India). Display only, not part of the swing rules. Prices from Yahoo Finance (free, via yfinance) and the CoinGecko public API; "
            "the % columns are vs the last close on or before 1 / 7 / 30 / 365 days ago (1 day = vs the previous close). Refreshed every run.</div>"
            f"<h3 id=mf_metals>Metals</h3>{stamp(mt,'Metals')}"
            +table(mr,['ticker','unit','usd','inr','inr_local']+CHG+['hi52','lo52','below_hi'],H('metal','USD unit','price $','price ₹','India-style ₹',*CHH,'52-wk high $','52-wk low $','% vs 52-wk high'),nolink=True)
            +"<div class=note>Front-month futures (COMEX GC, SI, PL, PA, HG; aluminium ALI per metric ton). ₹ = USD × USD/INR; gold per 10 g and silver per kg from the troy ounce (31.1035 g). "
             "<b>₹ prices exclude Indian import duty and GST</b>, so Indian retail and MCX prices are higher.</div>"
            f"<h3>Currencies vs INR</h3>{stamp(fx,'Currencies')}"
            +table(fr,['ticker','inr']+CHG+['hi52','lo52','below_hi'],H('currency','₹ per unit',*CHH,'52-wk high ₹','52-wk low ₹','% vs 52-wk high'),nolink=True)
            +"<div class=note>₹ per 1 unit (JPY per 100). CNY = USD/INR ÷ USD/CNY (Yahoo's CNY/INR pair has too little history).</div>"
            f"<h3>EUR (Finland)</h3>{stamp(eu,'EUR')}"
            +table(er,['ticker','inr']+CHG+['hi52','lo52','below_hi'],H('pair','rate',*CHH,'52-wk high','52-wk low','% vs 52-wk high'),nolink=True)
            +euribor(M.get('euribor'),table)
            +f"<h3>Crypto</h3>{stamp(cr,'Crypto')}"
            +table(cc,['ticker','eur','usd','inr','mcap','vol24']+CHG+['below_ath'],H('coin','price €','price $','price ₹','market cap $','24h volume $',*CHH,'% vs all-time high'),nolink=True)
            +"<div class=note>Bitcoin plus the next 10 coins by market cap (CoinGecko), stablecoins and $1-pegged tokens left out. € and ₹ converted from USD with Yahoo EUR/USD and USD/INR. "
             "If CoinGecko fails, Yahoo COIN-USD prices are used (no market cap or volume). Very volatile; display only.</div>")
def summary_line(M,button):
    """Compact line for the top-5 section: gold, silver, EUR/INR, USD/INR, BTC with the 1-day change."""
    if not M: return ''
    def find(t,i):
        return next((r for r in (M.get(t) or {}).get('rows') or [] if r['id']==i),None)
    parts=[]
    for lab,t,i,sym,key in (('Gold','metals','gold','$','price'),('Silver','metals','silver','$','price'),('EUR/INR','fx','EUR','₹','price'),('USD/INR','fx','USD','₹','price'),('BTC','crypto','bitcoin','€','eur')):
        r=find(t,i)
        parts.append(f"<b>{lab}</b> "+(f"{e(money(r.get(key),sym) or '–')} ({e(pct(r.get('d1')) or '–')})" if r else '–'))
    return f"<h3>Metals &amp; FX</h3><div class=note>{' · '.join(parts)} · 1-day change</div>{button}"
