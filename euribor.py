"""Euribor (1w, 1m, 3m, 6m, 12m) for the Metals & FX tab. Display only: never used by the rules, the ranking or the alerts. RULES.md 12.2.
Primary: Bank of Finland (Suomen Pankki) daily Euribor XML (free, no key, history since 2008, published with a 24-hour delay).
Second source: euriborday.com daily CSV (free, no key). Checks: 0-10%, 1-day move under 0.3pp, at most 5 business days old,
and the same-date value from the second source within 0.02pp. A value that fails keeps its last good row (* and ⚠) or shows '–'."""
import datetime as dt, io, re
import pandas as pd
BOF="https://reports.suomenpankki.fi/WebForms/ReportViewerPage.aspx?report=/tilastot/markkina-_ja_hallinnolliset_korot/euribor_korot_xml_short_en&output=xml"
EDAY="https://www.euriborday.com/data/euribor.csv"
TENORS=[('1w','1 week','1 week (act/360)','euribor_1w'),('1m','1 month','1 month (act/360)','euribor_1m'),('3m','3 months','3 month (act/360)','euribor_3m'),
        ('6m','6 months','6 month (act/360)','euribor_6m'),('12m','12 months','12 month (act/360)','euribor_12m')]
LO,HI=0.0,10.0; MAX_D1=0.3; STALE_BD=5; X_TOL=0.02
UA={'User-Agent':'Mozilla/5.0 (stock-desk; free public data)'}

def parse_bof(xml):
    """Bank of Finland XML -> {tenor id: Series(date -> %)}."""
    out={t[0]:{} for t in TENORS}; name={t[2]:t[0] for t in TENORS}
    for d,body in re.findall(r'<period value="(\d{4}-\d{2}-\d{2})">(.*?)</period>',xml,re.S):
        for n,v in re.findall(r'<rate name="([^"]+)"><intr value="([^"]*)"',body):
            if n in name and v.strip(): out[name[n]][pd.Timestamp(d)]=float(v)
    return {k:pd.Series(v).sort_index() for k,v in out.items() if v}
def parse_eday(text):
    d=pd.read_csv(io.StringIO(text),parse_dates=['date']).set_index('date').sort_index()
    return {t[0]:pd.to_numeric(d[t[3]],errors='coerce').dropna() for t in TENORS if t[3] in d}
def changes(s):
    """Last value and its date; 1-day, 1-month, 1-year change in percentage points (vs the last fixing on or before 1 / 30 / 365 days ago)."""
    s=s.dropna(); t=s.index[-1]; v=float(s.iloc[-1])
    def back(days):
        b=s[s.index<=t-pd.Timedelta(days=days)]; return round(v-float(b.iloc[-1]),3) if len(b) else None
    return {'rate':v,'date':str(t.date()),'d1':round(v-float(s.iloc[-2]),3) if len(s)>1 else None,'m1':back(30),'y1':back(365)}
def check(r,ref,today):
    """None if the value may be published, else the reason."""
    v=r['rate']
    if not LO<=v<=HI: return f"{v:.3f}% outside {LO:g}-{HI:g}%"
    if r['d1'] is not None and abs(r['d1'])>MAX_D1: return f"1-day move {r['d1']:+.3f}pp over {MAX_D1:g}pp"
    n=int(pd.bdate_range(r['date'],today).size)-1
    if n>STALE_BD: return f"fixing from {r['date']} ({n} business days old)"
    if ref is not None:
        x=ref[ref.index==pd.Timestamp(r['date'])]
        if len(x) and abs(float(x.iloc[-1])-v)>X_TOL: return f"{v:.3f}% vs {float(x.iloc[-1]):.3f}% at euriborday.com"
    return None
def build(S,R,old,now,today):
    """S, R: primary and second-source series per tenor. old: last euribor table. Returns the table for markets.json."""
    oldr={r['id']:r for r in (old or {}).get('rows') or []}; rows=[]; bad={}; xc=0
    for i,lab,_,_ in TENORS:
        base={'id':i,'item':lab+(' (your mortgage)' if i=='3m' else ''),'mortgage':i=='3m'}
        s=(S or {}).get(i); ref=(R or {}).get(i)
        why=None; r=None
        if s is None or len(s)<2: why='no data from the Bank of Finland'
        else:
            r=changes(s); why=check(r,ref,today)
        if why:
            bad[i]=why; o=oldr.get(i)
            rows.append({**(o or base),'warn':why} if o and o.get('rate') is not None else {**base,'warn':why}); continue
        if ref is not None and (ref.index==pd.Timestamp(r['date'])).any(): xc+=1; r['x']=True
        rows.append({**base,**r,'at':now})
    good=len(rows)-len(bad)
    return {'updated':now if good else (old or {}).get('updated'),'rows':rows,'status':'warning' if bad else 'checked','warnings':bad,'cross_checked':xc,
            'source':'Bank of Finland (Suomen Pankki), 24-hour delay','check_source':'euriborday.com'}
def fetch(old,now,get_text=None,log=print):
    import requests
    get_text=get_text or (lambda u: requests.get(u,timeout=25,headers=UA).text)
    today=dt.datetime.fromisoformat(now).date(); S=R=None
    try: S=parse_bof(get_text(BOF))
    except Exception as ex: log(f"euribor: Bank of Finland failed ({type(ex).__name__})")
    try: R=parse_eday(get_text(EDAY))
    except Exception as ex: log(f"euribor: euriborday.com check source failed ({type(ex).__name__})")
    T=build(S,R,old,now,today)
    for i,w in T['warnings'].items(): log(f"euribor {i}: not published ({w})")
    return T
