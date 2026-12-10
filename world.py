"""World markets tab data (display only; never used by the rules or alerts). RULES.md 14.
Free, no keys: Yahoo via yfinance (indexes/ETFs, FX, ^TNX), ECB (reference FX rates, IRS monthly 10-year yields),
Bundesbank (German 2/10-year daily), Japan MoF (JGB 2/10-year daily), US Treasury (US 2/10-year daily), Bank of England (UK 10-year daily), OECD SDMX (India 10-year monthly, euro cross-checks),
IMF DataMapper (NGDP_RPCH, monthly cache). Daily cache: refetched when over 20 h old. Writes data/world.json."""
import datetime as dt, io, json, os, time
import pandas as pd
ROOT=os.path.dirname(os.path.abspath(__file__)); OUT=f"{ROOT}/data/world.json"
# id, name, Yahoo ticker, currency, IMF code, ETF? (P/E from Yahoo only for ETFs)
INDEXES=[('spx','S&P 500 (SPY ETF)','SPY','USD','USA',True),('ndx','Nasdaq-100 (QQQ ETF)','QQQ','USD','USA',True),
 ('stoxx','STOXX Europe 600','^STOXX','EUR','EURO',False),('dax','DAX','^GDAXI','EUR','DEU',False),('omxh','OMX Helsinki 25','^OMXH25','EUR','FIN',False),
 ('nifty','Nifty 50','^NSEI','INR','IND',False),('n225','Nikkei 225','^N225','JPY','JPN',False),('hsi','Hang Seng','^HSI','HKD','HKG',False),
 ('csi','CSI 300 (ASHR ETF, USD)','ASHR','USD','CHN',True),('kospi','KOSPI','^KS11','KRW','KOR',False),('twii','Taiwan Weighted','^TWII','TWD','TWN',False),
 ('bvsp','Brazil Bovespa','^BVSP','BRL','BRA',False),('vn','Vietnam (VNM ETF, USD)','VNM','USD','VNM',True),('jkse','Indonesia JCI','^JKSE','IDR','IDN',False),
 ('eem','MSCI Emerging Markets (EEM ETF)','EEM','USD','OEMDC',True)]
FXPAIR={'USD':'EURUSD=X','INR':'EURINR=X','JPY':'EURJPY=X','HKD':'EURHKD=X','KRW':'EURKRW=X','TWD':'EURTWD=X','BRL':'EURBRL=X','IDR':'EURIDR=X','GBP':'EURGBP=X','CNY':'EURCNY=X'}
LOOK={'m1':30,'m3':91,'y1':365,'y3':1095}
CACHE_H=20; GDP_DAYS=30
MOVE=15.0; FX_TOL=1.5; Y_MIN,Y_MAX=-1.0,30.0; STALE_D=5; STALE_M=75; X_TOL=0.15   # checks (RULES.md 14)
BOE="https://www.bankofengland.co.uk/boeapps/database/_iadb-fromshowcolumns.asp?csv.x=yes&Datefrom={d}&Dateto=now&SeriesCodes={s}&CSVF=TN&UsingCodes=Y&VPD=Y&VFD=N"
OECD="https://sdmx.oecd.org/public/rest/data/OECD.SDD.STES,DSD_STES@DF_FINMARK,4.0/{c}.M.IRLT.PA.....?startPeriod={d}&format=csvfilewithlabels"
X_TOL_DM=0.6   # daily value vs the latest monthly average (UK BoE vs OECD): loose, months move
RETRY_H=2      # held-back values (and missing GDP forecasts) are retried after 2 hours instead of waiting for the 20-hour cache
ECB_IRS="https://data-api.ecb.europa.eu/service/data/IRS/M.{}.L.L40.CI.0000.EUR.N.Z?lastNObservations=3&format=csvdata"
BBK="https://api.statistiken.bundesbank.de/rest/data/BBSIS/D.I.ZAR.ZI.EUR.S1311.B.A604.{}.R.A.A._Z._Z.A?lastNObservations=5"
UST="https://home.treasury.gov/resource-center/data-chart-center/interest-rates/daily-treasury-rates.csv/{y}/all?type=daily_treasury_yield_curve&field_tdr_date_value={y}&page&_format=csv"
MOF="https://www.mof.go.jp/english/policy/jgbs/reference/interest_rate/jgbcme.csv"
IMF="https://www.imf.org/external/datamapper/api/v1/NGDP_RPCH"
# World Bank Global Economic Prospects (source 27) real GDP growth forecasts: fallback when IMF is blocked (it is from GitHub runners).
# No free WB forecast for Hong Kong, Taiwan or an EM aggregate matching the IMF's: those stay '-'. India is its fiscal year (Apr-Mar).
WB="https://api.worldbank.org/v2/country/{c}/indicator/NYGDPMKTPKDZ?source=27&format=json&date={a}:{b}&per_page=100"
WB_CODE={'USA':'USA','EURO':'EMU','IND':'IND','JPN':'JPN','CHN':'CHN','BRA':'BRA','VNM':'VNM','IDN':'IDN','OEMDC':'EMD'}   # EMD = WB emerging market and developing economies
# GEP has no Germany, Finland or Korea (high-income): those come from the OECD Economic Outlook (free SDMX). Hong Kong and Taiwan: no free forecast found.
OECD_EO="https://sdmx.oecd.org/public/rest/data/OECD.ECO.MAD,DSD_EO@DF_EO,/{c}.GDPV_ANNPCT.A?startPeriod={a}&endPeriod={b}&format=csvfilewithlabels"
EO_CODE={'DEU':'DEU','FIN':'FIN','KOR':'KOR'}
# Official national forecasts (free, HTML press pages; no API): Taiwan DGBAS (this year and next), Hong Kong Office of the Government
# Economist (this year only; next year's comes with the February budget). Same bounds; within OFFICIAL_X pp of the last IMF value if any
# (looser than GDP_X: these are revised more often and more recently than the IMF's April/October rounds).
DGBAS_LIST="https://eng.dgbas.gov.tw/news.aspx?n=4438&sms=10854"; DGBAS_BASE="https://eng.dgbas.gov.tw/"
HK_OGE="https://www.hkeconomy.gov.hk/en/situation/development/index.htm"
OFFICIAL_X=4.0
GDP_MIN,GDP_MAX=-15.0,20.0; GDP_X=2.0   # sanity bounds; max gap (pp) to the last IMF value when there is one
ECB_FX="https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"
# country, currency, (2y source, id), (10y source, id), cross-check for 10y
BONDS=[('Germany','EUR',('bbk','R02XX'),('bbk','R10XX'),('ecb','DE')),('Finland','EUR',None,('ecb','FI'),('oecd','FIN')),
 ('France','EUR',None,('ecb','FR'),('oecd','FRA')),('Italy','EUR',None,('ecb','IT'),('oecd','ITA')),('Spain','EUR',None,('ecb','ES'),('oecd','ESP')),
 ('US','USD',('ust','2 Yr'),('ust','10 Yr'),('yahoo','^TNX')),('UK','GBP',('boecurve',2.0),('boe','IUDMNPY'),('oecd','GBR')),('Japan','JPY',('mof','2Y'),('mof','10Y'),None),
 ('India','INR',None,('oecd','IND'),None),('China','CNY',('chinabond','2Yr'),('chinabond','10Yr'),None)]
BOE_CURVE="https://www.bankofengland.co.uk/-/media/boe/files/statistics/yield-curves/latest-yield-curve-data.zip"   # UK nominal spot curve (daily, xlsx in a zip)
CHINABOND="https://yield.chinabond.com.cn/cbweb-czb-web/czb/moreInfo?locale=en_US&nameType=1"   # ChinaBond / MOF treasury yield curve (daily, HTML)
UK2_X='IUDSNPY'; UK2_TOL=1.5   # UK 2-yr spot vs the BoE 5-yr par yield: a sanity band (the curve is rarely steeper than that)
CN_SLOPE=(-1.5,3.0)            # China 10-yr minus 2-yr must fall inside this band, else both are held back
MONTHLY={'ecb','oecd'}   # FBIL (India daily G-sec) has no public API (reCAPTCHA web app), so India is OECD monthly

def ret(s,days,t=None):
    s=s.dropna(); t=t or s.index[-1]; b=s[s.index<=t-pd.Timedelta(days=days)]
    return round((float(s.iloc[-1])/float(b.iloc[-1])-1)*100,2) if len(b) else None
def index_row(px,eurx=None,today=None):
    """Returns in local currency and in EUR (eurx = local units per EUR, e.g. EURUSD), currency effect, checks."""
    px=px.dropna(); px=px[px>0]
    if len(px)<2: return {'warn':'no price data'}
    r={k:ret(px,d) for k,d in LOOK.items()}; r['d1']=round((float(px.iloc[-1])/float(px.iloc[-2])-1)*100,2); r['date']=str(px.index[-1].date()); r['last']=float(px.iloc[-1])
    if eurx is not None and len(eurx.dropna()):
        e=(px/eurx.reindex(px.index,method='ffill')).dropna()   # price in EUR
        for k,d in LOOK.items():
            r['eur_'+k]=ret(e,d); r['fx_'+k]=round(r['eur_'+k]-r[k],2) if r['eur_'+k] is not None and r[k] is not None else None
    elif eurx is None:
        for k in LOOK: r['eur_'+k]=r[k]; r['fx_'+k]=0.0
    w=[]
    if abs(r['d1'])>MOVE: w.append(f"1-day move {r['d1']:+.1f}% over {MOVE:g}%")
    if today and (pd.Timestamp(today)-px.index[-1]).days>STALE_D: w.append(f"last price {r['date']} (over {STALE_D} days old)")
    r['warn']='; '.join(w) or None
    return r
def bond_check(v,date,monthly,today,ref=None,ref_tol=X_TOL):
    """None if a yield may be published, else the reason."""
    if v is None or v!=v: return 'missing'
    if not Y_MIN<=v<=Y_MAX: return f"{v:.2f}% outside {Y_MIN:g}% to {Y_MAX:g}%"
    age=(pd.Timestamp(today)-pd.Timestamp(date)).days
    if monthly: age-=30   # a monthly value dated the 1st covers the whole month
    if age>(STALE_M if monthly else STALE_D): return f"value from {str(date)[:10]} too old"
    if ref is not None and abs(v-ref)>ref_tol: return f"{v:.2f}% vs {ref:.2f}% in the second source"
    return None

def _csv(text):
    return pd.read_csv(io.StringIO(text))
def boe(code,get,today=None):
    """Bank of England IADB CSV (DATE,code rows like '07 Dec 2026,5.1136'); last 30 days requested."""
    t=today or dt.date.today(); d=_csv(get(BOE.format(d=(t-dt.timedelta(days=30)).strftime('%d/%b/%Y'),s=code)))
    d=d.dropna(); last=d.iloc[-1]; return float(last.iloc[1]),str(pd.to_datetime(last.iloc[0],format='%d %b %Y').date())
def oecd(c,get,today=None):
    """OECD SDMX monthly long-term (10-year) government bond yield, dated the 1st of the month."""
    t=today or dt.date.today(); d=_csv(get(OECD.format(c=c,d=f"{t.year-1}-{t.month:02d}"))).dropna(subset=['OBS_VALUE']).sort_values('TIME_PERIOD')
    return float(d['OBS_VALUE'].iloc[-1]),str(d['TIME_PERIOD'].iloc[-1])+'-01'
def ecb_irs(c,get):
    d=_csv(get(ECB_IRS.format(c))); return float(d['OBS_VALUE'].iloc[-1]),str(d['TIME_PERIOD'].iloc[-1])+'-01'
def bbk(code,get):
    lines=[l for l in get(BBK.format(code)).splitlines() if l.startswith('BBK:BBSIS')]
    p=lines[-1].split(';'); return float(p[17]),p[16]
def ust(col,get,year=None):
    """US Treasury daily par yield curve CSV (newest row first)."""
    d=_csv(get(UST.format(y=year or dt.date.today().year))); m,dd,y=str(d['Date'].iloc[0]).split('/'); return float(d[col].iloc[0]),f"{y}-{m}-{dd}"
def boe_curve(mat,getb,today=None):
    """BoE nominal spot curve for maturity mat (years) from 'GLC Nominal daily data current month.xlsx', sheet '4. spot curve'."""
    import zipfile
    z=zipfile.ZipFile(io.BytesIO(getb(BOE_CURVE))); n=[x for x in z.namelist() if 'nominal daily' in x.lower()][0]
    d=pd.read_excel(io.BytesIO(z.read(n)),sheet_name='4. spot curve',header=None)
    hdr=d[d.iloc[:,0].astype(str).str.strip().str.lower()=='years:'].index[0]; col=[j for j in d.columns if d.iloc[hdr,j]==mat][0]
    rows=d.iloc[hdr+1:,[0,col]].dropna(); rows=rows[pd.to_datetime(rows.iloc[:,0],errors='coerce').notna()]
    last=rows.iloc[-1]; return float(last.iloc[1]),str(pd.to_datetime(last.iloc[0]).date())
def chinabond(tenor,get):
    """ChinaBond MOF treasury curve page: (yield, date) for '2Yr' / '10Yr'."""
    import re
    t=get(CHINABOND); v=dict(re.findall(r'<td>(\d+Yr|\d+Mo)</td>\s*<td>([\d.\-]+)</td>',t)); d=re.findall(r'\d{4}-\d{2}-\d{2}',t)
    return float(v[tenor]),d[0]
def mof(tenor,get):
    lines=get(MOF).splitlines(); hdr=lines[1].split(','); last=[l for l in lines[2:] if l[:4].isdigit()][-1].split(',')   # data rows start with the year; footer notes skipped
    y,m,d=last[0].split('/'); return float(last[hdr.index(tenor)]),f"{y}-{int(m):02d}-{int(d):02d}"

def worldbank_gdp(get,y,old_gdp,log=print,only=None):
    """World Bank GEP forecasts for this year and next, by IMF code. A value is dropped if outside the bounds or more than
    GDP_X pp from the last IMF value for that code. None if nothing usable."""
    v={}
    for imf,wb in WB_CODE.items():
        if only and imf not in only: continue
        try:
            d=json.loads(get(WB.format(c=wb,a=y,b=y+1)))
            got={r['date']:r['value'] for r in (d[1] if len(d)>1 and d[1] else []) if r.get('value') is not None}
        except Exception as ex: log(f"world: World Bank {wb} failed ({type(ex).__name__})"); continue
        ref=(old_gdp.get('v') or {}).get(imf) if old_gdp.get('source','IMF')=='IMF' and old_gdp.get('year')==y else None
        pair=[]
        for k,yy in enumerate((y,y+1)):
            x=got.get(str(yy))
            if x is not None and not GDP_MIN<=x<=GDP_MAX: log(f"world: World Bank {wb} {yy} {x} outside bounds"); x=None
            if x is not None and ref and ref[k] is not None and abs(x-ref[k])>GDP_X: log(f"world: World Bank {wb} {yy} {x} vs IMF {ref[k]}: held back"); x=None
            pair.append(x)
        if any(p is not None for p in pair): v[imf]=pair
    return {'year':y,'source':'World Bank','v':v} if v else None

def oecd_gdp(get,y,old_gdp,codes,log=print):
    """OECD Economic Outlook real GDP growth (GDPV_ANNPCT) for this year and next, {IMF code: [y, y+1]}; bounds and the 2pp gap
    to the last IMF value apply as for the World Bank."""
    want={k:v for k,v in EO_CODE.items() if k in codes}
    if not want: return {}
    try: df=pd.read_csv(io.StringIO(get(OECD_EO.format(c='+'.join(want.values()),a=y,b=y+1))))
    except Exception as ex: log(f"world: OECD Economic Outlook failed ({type(ex).__name__})"); return {}
    out={}
    for imf,oc in want.items():
        ref=(old_gdp.get('v') or {}).get(imf) if old_gdp.get('source','IMF')=='IMF' and old_gdp.get('year')==y else None
        pair=[]
        for k,yy in enumerate((y,y+1)):
            r=df[(df.REF_AREA==oc)&(df.TIME_PERIOD.astype(str)==str(yy))]
            x=round(float(r.OBS_VALUE.iloc[0]),1) if len(r) and pd.notna(r.OBS_VALUE.iloc[0]) else None
            if x is not None and not GDP_MIN<=x<=GDP_MAX: log(f"world: OECD {oc} {yy} {x} outside bounds"); x=None
            if x is not None and ref and ref[k] is not None and abs(x-ref[k])>GDP_X: log(f"world: OECD {oc} {yy} {x} vs IMF {ref[k]}: held back"); x=None
            pair.append(x)
        if any(p is not None for p in pair): out[imf]=pair
    return out
def dgbas_gdp(get,y):
    """Taiwan: [this year, next year] from the latest DGBAS 'Outlook' press release."""
    import re, html as H
    lst=get(DGBAS_LIST); m=re.search(r'<a href="(News_Content\.aspx\?n=4438&(?:amp;)?s=\d+)"\s+title="[^"]*Outlook for',lst)
    if not m: raise ValueError('no outlook release listed')
    t=re.sub(r'<[^>]+>',' ',get(DGBAS_BASE+H.unescape(m.group(1))))
    f=re.search(r'predicted to grow by (-?[\d.]+)% and (-?[\d.]+)% in (\d{4}) and (\d{4})',t)
    if not f: raise ValueError('forecast sentence not found')
    v={int(f.group(3)):float(f.group(1)),int(f.group(4)):float(f.group(2))}
    return [v.get(y),v.get(y+1)]
def hk_gdp(get,y):
    """Hong Kong: [this year, None] from the Government Economist's latest forecast (a range is shown as its midpoint)."""
    import re
    t=re.sub(r'\s+',' ',re.sub(r'<[^>]+>',' ',get(HK_OGE)))
    f=re.search(r'real GDP growth forecast for (\d{4})(?: as a whole)? (?:is|was|has been) (?:revised (?:up|down) to|maintained at|kept (?:unchanged )?at|set at) (-?[\d.]+)%?(?: ?(?:–|-|to) ?(-?[\d.]+)%)?',t)
    if not f or int(f.group(1))!=y: return [None,None]
    a=float(f.group(2)); b=float(f.group(3)) if f.group(3) else a
    return [round((a+b)/2,2),None]
def official_gdp(get,y,old_gdp,codes,log=print):
    out={}
    for code,fn,name in (('TWN',dgbas_gdp,'Taiwan DGBAS'),('HKG',hk_gdp,'Hong Kong Government Economist')):
        if code not in codes: continue
        try: pair=fn(get,y)
        except Exception as ex: log(f"world: {name} forecast failed ({type(ex).__name__}: {str(ex)[:40]})"); continue
        ref=(old_gdp.get('v') or {}).get(code) if old_gdp.get('source','IMF')=='IMF' and old_gdp.get('year')==y else None
        for k in (0,1):
            x=pair[k]
            if x is not None and not GDP_MIN<=x<=GDP_MAX: log(f"world: {name} {y+k} {x} outside bounds"); pair[k]=None
            elif x is not None and ref and ref[k] is not None and abs(x-ref[k])>OFFICIAL_X: log(f"world: {name} {y+k} {x} vs IMF {ref[k]}: held back"); pair[k]=None
        if any(p is not None for p in pair): out[code]=(pair,name)
    return out
def fill_gdp(get,gdp,old_gdp,log=print):
    """Fill codes the main source left empty: OECD Economic Outlook (Germany, Finland, Korea), World Bank EMDE aggregate (EEM).
    The source of every filled code is kept in gdp['src']."""
    if not gdp.get('year'): return gdp
    y=gdp['year']; v=dict(gdp.get('v') or {}); src=dict(gdp.get('src') or {})
    gap=lambda c: not v.get(c) or all(x is None for x in v[c])
    eo=oecd_gdp(get,y,old_gdp,{c for c in EO_CODE if gap(c)},log)
    for c,p in eo.items(): v[c]=p; src[c]='OECD Economic Outlook'
    for c,(p,name) in official_gdp(get,y,old_gdp,{c for c in ('TWN','HKG') if gap(c)},log).items(): v[c]=p; src[c]=name
    if gap('OEMDC'):
        wb=worldbank_gdp(get,y,old_gdp,log,only={'OEMDC'})
        if wb and wb['v'].get('OEMDC'): v['OEMDC']=wb['v']['OEMDC']; src['OEMDC']='World Bank (EMDE aggregate)'
    elif gdp.get('source')=='World Bank' and v.get('OEMDC'): src['OEMDC']='World Bank (EMDE aggregate)'
    return {**gdp,'v':v,'src':src}

def fetch(old,now,log=print,get=None,hist=None,get_pe=None,getb=None):
    import requests
    down=set()   # hosts that timed out this run are skipped (FRED hung 700 s from GitHub runners on 10 Dec; no FRED calls remain)
    def _get(u):
        host=u.split('/')[2]
        if host in down: raise TimeoutError(host+' skipped after a timeout')
        h={'User-Agent':'Mozilla/5.0 (X11; Linux x86_64) stock-desk free public data','Accept':'application/json,text/csv,*/*'} if 'imf.org' in u else {'User-Agent':'stock-desk (free public data)','Accept':'text/csv,*/*'}
        try: return requests.get(u,timeout=12,headers=h).text
        except requests.RequestException: down.add(host); raise
    if getb is None:   # binary downloads (BoE zip); a test that injects get() gets bytes from it too
        getb=(lambda u: get(u).encode()) if get else (lambda u: requests.get(u,timeout=20,headers={'User-Agent':'stock-desk (free public data)'}).content)
    get=get or _get
    _unused=(lambda u: requests.get(u,timeout=25,headers={'User-Agent':'stock-desk (free public data)','Accept':'text/csv,*/*'}).text)
    if hist is None:
        import yfinance as yf
        def hist(tk):
            d=yf.download(tk,period='4y',auto_adjust=True,group_by='ticker',progress=False,threads=True)
            return {s:d[s]['Close'] for s in tk if s in d.columns.get_level_values(0) and len(d[s]['Close'].dropna())}
    today=dt.datetime.fromisoformat(now).date()
    H=hist([i[2] for i in INDEXES]+list(FXPAIR.values())+['^TNX'])
    ecb={}
    try:
        import re; ecb={c:float(v) for c,v in re.findall(r"currency='([A-Z]{3})' rate='([\d.]+)'",get(ECB_FX))}
    except Exception as ex: log(f"world: ECB FX failed ({type(ex).__name__})")
    fxw={}   # FX checks: Yahoo last vs ECB reference within FX_TOL
    for cur,p in FXPAIR.items():
        if p in H and cur in ecb:
            gap=abs(float(H[p].dropna().iloc[-1])/ecb[cur]-1)*100
            if gap>FX_TOL: fxw[cur]=f"Yahoo {p} {gap:.1f}% from ECB"
    gdp=old.get('gdp') or {}
    if not gdp.get('at') or 'src' not in gdp or (now and (dt.datetime.fromisoformat(now)-dt.datetime.fromisoformat(gdp['at'])).days>=(GDP_DAYS if gdp.get('source','IMF')=='IMF' else 1)):   # World Bank fallback: try IMF again daily
        y=today.year; codes={i[4] for i in INDEXES}
        try:
            V=json.loads(get(IMF))['values']['NGDP_RPCH']
            gdp={'at':now,'year':y,'source':'IMF','v':{c:[V.get(c,{}).get(str(y)),V.get(c,{}).get(str(y+1))] for c in codes}}
        except Exception as ex:
            log(f"world: IMF failed ({type(ex).__name__}); trying the World Bank")
            wb=worldbank_gdp(get,y,(old.get('gdp') or {}),log)
            if wb: gdp=wb; gdp['at']=now
            else: log("world: World Bank failed too; keeping the cached forecast")
        gdp=fill_gdp(get,gdp,(old.get('gdp') or {}),log)
    if get_pe is None:
        def get_pe(t):
            import yfinance as yf; return yf.Ticker(t).info.get('trailingPE')
    pe={}
    for i in INDEXES:
        if i[5]:
            try: pe[i[0]]=get_pe(i[2])
            except Exception: pass
    oldi={r['id']:r for r in (old.get('indexes') or {}).get('rows') or []}; rows=[]
    for id_,name,tk,cur,imf,etf in INDEXES:
        eurx=None if cur=='EUR' else H.get(FXPAIR[cur])
        r=index_row(H[tk],eurx,today) if tk in H else {'warn':'no price data'}
        if cur!='EUR' and cur in fxw:
            r={k:v for k,v in r.items() if not k.startswith(('eur_','fx_'))}; r['warn']='; '.join(x for x in (r.get('warn'),fxw[cur]) if x)
        if cur!='EUR' and eurx is None and 'warn' in r and r.get('m1') is not None: r={k:v for k,v in r.items() if not k.startswith(('eur_','fx_'))}
        g=(gdp.get('v') or {}).get(imf) or [None,None]
        base={'id':id_,'item':name,'ticker':tk,'currency':cur,'pe':round(pe[id_],1) if pe.get(id_) else None,'gdp_y':g[0],'gdp_y1':g[1]}
        if r.get('warn') and r.get('m1') is None or (r.get('warn') and 'move' in r['warn']) or (r.get('warn') and 'old' in r['warn']):
            o=oldi.get(id_); rows.append({**(o or base),**{k:base[k] for k in ('gdp_y','gdp_y1','pe')},'warn':r['warn'],'held':True}); continue
        rows.append({**base,**r,'at':now})
    # bonds
    def val(src):
        k,i=src
        if k=='bbk': return (*bbk(i,get),False)
        if k=='mof': return (*mof(i,get),False)
        if k=='ust': return (*ust(i,get,today.year),False)
        if k=='ecb': return (*ecb_irs(i,get),True)
        if k=='boe': return (*boe(i,get,today),False)
        if k=='oecd': return (*oecd(i,get,today),True)
        if k=='yahoo': s=H[i].dropna(); return float(s.iloc[-1]),str(s.index[-1].date()),False
        if k=='boecurve': return (*boe_curve(i,getb,today),False)
        if k=='chinabond': return (*chinabond(i,get),False)
    oldb={r['id']:r for r in (old.get('bonds') or {}).get('rows') or []}; brows=[]
    de10m=None
    try: de10m=ecb_irs('DE',get)
    except Exception: pass
    for c,cur,s2,s10,x in BONDS:
        r={'id':c,'item':c,'currency':cur}
        for tn,src in (('y2',s2),('y10',s10)):
            if not src: r[tn]=None; continue
            try: v,d,mo=val(src)
            except Exception as ex: v,d,mo=None,None,False; log(f"world: {c} {tn} failed ({type(ex).__name__})")
            ref=None; tol=X_TOL
            if tn=='y10' and x:
                try:
                    rv,rd,rm=val(x)
                    if rm==mo and (not mo or rd[:7]==str(d)[:7]): ref=rv   # compare like with like (same frequency, same month)
                    elif rm and not mo and (pd.Timestamp(today)-pd.Timestamp(rd)).days<=STALE_M: ref=rv; tol=X_TOL_DM   # daily vs latest monthly: loose
                except Exception: pass
            if tn=='y2' and c=='UK' and v is not None:   # no second UK 2-yr source: sanity band against the BoE 5-yr par yield
                try: ref,tol=boe(UK2_X,get,today)[0],UK2_TOL
                except Exception: pass
            why=bond_check(v,d,mo,today,ref,tol) if d else 'fetch failed'
            if why:
                o=(oldb.get(c) or {}); r[tn]=o.get(tn); r[tn+'_date']=o.get(tn+'_date'); r[tn+'_freq']=o.get(tn+'_freq'); r[tn+'_warn']=why
            else: r[tn]=round(v,3); r[tn+'_date']=str(d)[:10]; r[tn+'_freq']='monthly' if mo else 'daily'; r[tn+'_x']=bool(ref is not None)
        if c=='China' and r.get('y2') is not None and r.get('y10') is not None and not r.get('y2_warn') and not r.get('y10_warn') and not CN_SLOPE[0]<=r['y10']-r['y2']<=CN_SLOPE[1]:
            o=oldb.get(c) or {}   # no second free China source: an implausible curve slope holds both back
            for tn in ('y2','y10'): r[tn]=o.get(tn); r[tn+'_date']=o.get(tn+'_date'); r[tn+'_freq']=o.get(tn+'_freq'); r[tn+'_warn']=f"10y-2y slope outside {CN_SLOPE}"
        fx=0.0 if cur=='EUR' else (ret(1/H[FXPAIR[cur]],365) if FXPAIR.get(cur) in H and cur not in fxw else None)
        r['fx_y1']=fx; r['eur_rough']=round(r['y10']+fx,2) if r.get('y10') is not None and fx is not None else None
        brows.append(r)
    de={r['id']:r for r in brows}.get('Germany',{})
    for r in brows:
        for tn in ('y2','y10'):
            ref=de.get(tn)
            if tn=='y10' and r.get('y10_freq')=='monthly' and de10m: ref=de10m[0]   # monthly vs monthly Bund
            r[tn+'_spread']=round((r[tn]-ref)*100) if r.get(tn) is not None and ref is not None and r['id']!='Germany' else None
    return {'indexes':{'updated':now,'rows':rows},'bonds':{'updated':now,'rows':brows},'gdp':gdp,'fx_warn':fxw}

if __name__=='__main__':
    from common import log
    t0=time.time()
    try: old=json.load(open(OUT))
    except Exception: old={}
    now=dt.datetime.now(dt.timezone.utc)
    u=(old.get('indexes') or {}).get('updated')
    held=(not (old.get('gdp') or {}).get('v'))+any(r.get('held') for r in (old.get('indexes') or {}).get('rows') or [])+any(r.get(t+'_warn') for r in (old.get('bonds') or {}).get('rows') or [] for t in ('y2','y10'))
    age=(now-dt.datetime.fromisoformat(u)).total_seconds() if u else None
    if age is not None and age<(RETRY_H if held else CACHE_H)*3600 and os.environ.get('FORCE_WORLD')!='1':
        log(f"world: cached ({u})"); raise SystemExit
    try:
        W=fetch(old,now.isoformat(timespec='minutes'),log=log); json.dump(W,open(OUT,'w'),indent=0)
        held=[r['item'] for r in W['indexes']['rows'] if r.get('held')]+[f"{r['id']} {t}" for r in W['bonds']['rows'] for t in ('y2','y10') if r.get(t+'_warn')]
        log(f"world: {len(W['indexes']['rows'])} indexes, {len(W['bonds']['rows'])} bond rows, held back: {held or 'none'}, {time.time()-t0:.0f}s")
    except Exception as ex: log(f"world failed: {type(ex).__name__}: {ex}")
