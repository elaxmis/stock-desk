"""World markets tab (RULES.md 14): country indexes (local and EUR returns, currency effect, P/E, IMF GDP forecast) and
government bond yields (2/10-year, spread vs the Bund, currency move, rough EUR return). Global, tables only. Display only."""
import html
from markets_view import hel
e=html.escape
def p(v,suf='%'): return None if v is None else f"{v:+.2f}{suf}" if suf=='%' else f"{v:,.2f}{suf}"
def yv(r,t):
    v=r.get(t)
    if v is None: return None
    return f"{v:.2f}% ({r.get(t+'_freq','?')[0]} {r.get(t+'_date','')})"+(' *' if r.get(t+'_warn') else '')
def gdp_note(g):
    """Where each GDP column comes from and how often it is refreshed."""
    if g.get('source')=='World Bank':
        main=("GDP: World Bank Global Economic Prospects real GDP growth forecast (IMF unreachable from the build server; India = fiscal year), "
              "checked against bounds and the last IMF value within 2pp; refreshed daily until the IMF answers again")
    else: main="GDP: IMF World Economic Outlook real GDP growth forecast (DataMapper NGDP_RPCH), refreshed monthly"
    src=g.get('src') or {}; nm={'DEU':'Germany','FIN':'Finland','KOR':'Korea','TWN':'Taiwan','HKG':'Hong Kong','OEMDC':'EEM (emerging and developing economies)'}
    extra=[f"{nm.get(c,c)}: {s}" for c,s in sorted(src.items())]
    return (main+(f"{', updated '+e(hel(g.get('at')) or '') if g.get('at') else ''}")+". "+(("Filled where the main source has no forecast: "+e('; '.join(extra))+". ") if extra else '')
            +("Hong Kong next year: the Government Economist publishes it only with the February budget, so '–' until then. " if (g.get('src') or {}).get('HKG') else '')+"STOXX 600 uses the euro area.")
def render(W,table):
    if not W: return "<h2>World markets</h2><p class=note>No data yet. The next run fills this tab.</p>"
    I=(W.get('indexes') or {}).get('rows') or []; B=(W.get('bonds') or {}).get('rows') or []; g=W.get('gdp') or {}; y=g.get('year')
    ir=[{'ticker':r['item']+(' *' if r.get('held') else ''),'tk':r.get('ticker'),'cur':r.get('currency'),
         **{k:p(r.get(k)) for k in ('m1','m3','y1','y3','eur_m1','eur_m3','eur_y1','eur_y3','fx_y1')},'pe':r.get('pe'),
         'g0':p(r.get('gdp_y')),'g1':p(r.get('gdp_y1'))} for r in I]
    held=[r for r in I if r.get('warn')]
    iw=("<span class='tag no'>⚠ warning</span> "+e('; '.join(f"{r['item']}: {r['warn']}"+(' (last good values shown, *)' if r.get('held') else '') for r in held))) if held else "<span class='tag ok'>✓ checked</span>"
    br=[{'ticker':r['item'],'cur':r['currency'],'y2':yv(r,'y2'),'s2':r.get('y2_spread'),'y10':yv(r,'y10'),'s10':r.get('y10_spread'),'fx':p(r.get('fx_y1')),'rough':p(r.get('eur_rough'))} for r in B]
    bw=[f"{r['item']} {t[1:]}-year: {r[t+'_warn']}" for r in B for t in ('y2','y10') if r.get(t+'_warn')]
    bwh=("<span class='tag no'>⚠ warning</span> "+e('; '.join(bw))+" (not published; last good value shown with *, or – if there is none)") if bw else "<span class='tag ok'>✓ checked</span>"
    miss=', '.join(f"{r['item']} {t[1:]}y" for r in B for t in ('y2','y10') if r.get(t) is None and not r.get(t+'_warn'))
    return ("<h2>World markets</h2><div class=note>Global (same view under US and India). Tables only, display only, not a signal.</div>"
            f"<h3>Country indexes</h3><div class=note>{iw} Updated {e(hel((W.get('indexes') or {}).get('updated')) or 'never')} (daily). Total price returns over 1 / 3 months, 1 and 3 years (3 years = total, not per year), "
            "in local currency and in EUR (Yahoo FX, checked against the ECB reference rate within 1.5%). Currency effect = EUR return − local return. P/E: Yahoo trailing P/E for ETFs only; indexes '–'. "
            +gdp_note(g)+"</div>"
            +table(ir,['ticker','tk','cur','m1','m3','y1','y3','eur_m1','eur_m3','eur_y1','eur_y3','fx_y1','pe','g0','g1'],
                   ['index','Yahoo ticker','ccy','1 m %','3 m %','1 yr %','3 yr %','€ 1 m %','€ 3 m %','€ 1 yr %','€ 3 yr %','currency effect 1 yr','P/E',f'GDP {y or ""} %',f'GDP {(y or 0)+1 if y else ""} %'],nolink=True)
            +f"<h3>Government bonds</h3><div class=note>{bwh} Updated {e(hel((W.get('bonds') or {}).get('updated')) or 'never')} (daily). Each yield shows d = daily or m = monthly and its date. "
            "Sources: Bundesbank (Germany 2/10-yr daily), ECB long-term rates (euro countries 10-yr, monthly), US Treasury (US 2/10-yr daily), Bank of England (UK 10-yr daily; UK 2-yr from the BoE nominal spot curve, daily, checked against the BoE 5-yr par yield within 1.5pp), OECD (India 10-yr monthly; FBIL daily G-sec data has no public API), Japan Ministry of Finance (JGB 2/10-yr daily), ChinaBond (China MOF curve 2/10-yr daily; no second free source, so the 10y−2y slope must be between −1.5 and +3pp). Finland, France, Italy, Spain and India 2-yr: no free source found (ECB data has euro-area 2-yr curves only, not per country; Banque de France needs an API key; FBIL/RBI have no public API), so '–'. "
            "10-yr cross-checks: US Treasury vs Yahoo ^TNX, Germany daily vs ECB monthly not compared, euro countries ECB vs OECD, UK BoE daily vs OECD monthly (within 0.6pp). Spread vs the German Bund in basis points (monthly rows vs the monthly Bund). "
            "<b>Rough EUR return</b> = 10-yr yield + the currency's 1-year move vs EUR (ignores price changes and hedging costs)."+(f" No free source: {e(miss)}." if miss else '')+"</div>"
            +table(br,['ticker','cur','y2','s2','y10','s10','fx','rough'],['country','ccy','2-yr yield','2-yr spread vs Bund (bp)','10-yr yield','10-yr spread vs Bund (bp)','currency 1 yr vs €','rough € return (10-yr)'],nolink=True))
def summary_line(W,go):
    R=sorted([r for r in ((W or {}).get('indexes') or {}).get('rows') or [] if r.get('eur_y1') is not None and not r.get('held')],key=lambda r:-r['eur_y1'])[:5]
    if not R: return ''
    return "<h3>World markets</h3><div class=note><b>Best 1-yr return in EUR</b> "+' · '.join(f"{e(r['item'])} {r['eur_y1']:+.1f}%" for r in R)+"</div>"+go
