"""Live probe of the free, no-key rate sources (Euribor, UK and India 10-year). Prints values only; no secrets. Run by .github/workflows/probe.yml."""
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
T=EB.fetch({},dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes'))
print('Euribor',T['status'],T['cross_checked'],[(r['id'],r.get('rate'),r.get('date')) for r in T['rows']])
sys.exit(1 if fails or T['status']!='checked' else 0)
