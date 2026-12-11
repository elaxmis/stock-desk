"""Live probe of the free, no-key sources (Euribor, bond yields, GDP fill-ins, ex-dividend calendars, SEC EDGAR). Prints values only; no secrets. Run by .github/workflows/probe.yml."""
import datetime as dt, sys, requests
import euribor as EB, world as W
g=lambda u: requests.get(u,timeout=20,headers={'User-Agent':'stock-desk (free public data)','Accept':'text/csv,*/*'}).text
t=dt.date.today(); fails=0
for name,f in (('UK 10y BoE',lambda:W.boe('IUDMNPY',g,t)),('UK 10y OECD',lambda:W.oecd('GBR',g,t)),('India 10y OECD',lambda:W.oecd('IND',g,t)),('US 10y Treasury',lambda:W.ust('10 Yr',g,t.year))):
    try: print(name,f())
    except Exception as ex: fails+=1; print(name,'FAILED',type(ex).__name__)
import json
for name,u in (('IMF GDP',W.IMF),('World Bank GDP',W.WB.format(c='USA',a=t.year,b=t.year+1))):
    try: d=json.loads(g(u)); print(name,'ok',str(d)[:80] if 'World' in name else 'USA '+str(d['values']['NGDP_RPCH']['USA'].get(str(t.year))))
    except Exception as ex: print(name,'FAILED (report only)',type(ex).__name__)
gb=lambda u: requests.get(u,timeout=20,headers={'User-Agent':'stock-desk (free public data)'}).content
for name,f in (('UK 2y BoE spot curve',lambda:W.boe_curve(2.0,gb,t)),('China 2y ChinaBond',lambda:W.chinabond('2Yr',g)),('China 10y ChinaBond',lambda:W.chinabond('10Yr',g)),
               ('OECD EO GDP DEU/FIN/KOR',lambda:W.oecd_gdp(g,t.year,{},{'DEU','FIN','KOR'})),('World Bank EMDE GDP',lambda:(W.worldbank_gdp(g,t.year,{},only={'OEMDC'}) or {}).get('v')),
               ('Taiwan DGBAS GDP',lambda:W.dgbas_gdp(g,t.year)),('Hong Kong OGE GDP',lambda:W.hk_gdp(g,t.year))):
    try: print(name,f())   # report only: a failure here shows '–' on the page, it does not fail the probe
    except Exception as ex: print(name,'FAILED (report only)',type(ex).__name__)
import exdiv as XD, edgar_facts as E
for name,f in (('Nasdaq dividend calendar',lambda:len(XD.fetch_us(t,sleep=lambda s:None)[0])),('NSE dividends',lambda:len(XD.fetch_in(t))),
               ('SEC EDGAR companyfacts AAPL',lambda:len(requests.get(E.FACTS.format(320193),headers=E.SEC_UA,timeout=20).json()['facts']['us-gaap'])),
               ('SEC ticker map (www.sec.gov)',lambda:(lambda r:(r.status_code,len(r.content)))(requests.get(E.TICKERS,headers=E.SEC_UA,timeout=20)))):
    try: print(name,'ok',f())
    except Exception as ex: print(name,'FAILED (report only)',type(ex).__name__,str(ex)[:40])
def _nse(u):   # NSE shareholding / pledge (scorecard phase 4): reachable from a runner?
    s=requests.Session(); H=dict(XD.UA,Referer='https://www.nseindia.com/companies-listing/corporate-filings-shareholding-pattern'); s.get(XD.NSE_HOME,headers=H,timeout=15)
    r=s.get(u,headers=H,timeout=15); j=r.json(); d=j.get('data') if isinstance(j,dict) else j
    x=(d or [{}])[0] if isinstance(d,list) else d
    return r.status_code,len(r.content),{k:(str(v)[:24]) for k,v in (x or {}).items()}
for name,f in (('NSE shareholding TCS',lambda:_nse('https://www.nseindia.com/api/corporate-share-holdings-master?index=equities&symbol=TCS')),
               ('NSE pledge TCS',lambda:_nse('https://www.nseindia.com/api/corporate-pledgedata?index=equities&symbol=TCS')),
               ('SEC submissions AAPL',lambda:len(requests.get('https://data.sec.gov/submissions/CIK0000320193.json',headers=E.SEC_UA,timeout=20).json()['filings']['recent']['form'])),
               ('SEC full-text search',lambda:(lambda r:(r.status_code,r.json()['hits']['total']['value']))(requests.get('https://efts.sec.gov/LATEST/search-index?q=%22going%20concern%22&forms=10-K&dateRange=custom&startdt=2025-01-01&enddt=2025-12-31',headers=E.SEC_UA,timeout=20)))):
    try: print(name,'ok',f())
    except Exception as ex: print(name,'FAILED (report only)',type(ex).__name__,str(ex)[:60])
import macro_dates as MDT; MDT.probe()   # market-moving dates pages (report only)
T=EB.fetch({},dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes'))
print('Euribor',T['status'],T['cross_checked'],[(r['id'],r.get('rate'),r.get('date')) for r in T['rows']])
sys.exit(1 if fails or T['status']!='checked' else 0)
