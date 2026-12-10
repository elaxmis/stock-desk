"""Live probe of the free, no-key rate sources (Euribor, UK and India 10-year). Prints values only; no secrets. Run by .github/workflows/probe.yml."""
import datetime as dt, sys, requests
import euribor as EB, world as W
g=lambda u: requests.get(u,timeout=20,headers={'User-Agent':'stock-desk (free public data)','Accept':'text/csv,*/*'}).text
t=dt.date.today(); fails=0
for name,f in (('UK 10y BoE',lambda:W.boe('IUDMNPY',g,t)),('UK 10y OECD',lambda:W.oecd('GBR',g,t)),('India 10y OECD',lambda:W.oecd('IND',g,t))):
    try: print(name,f())
    except Exception as ex: fails+=1; print(name,'FAILED',type(ex).__name__)
T=EB.fetch({},dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes'))
print('Euribor',T['status'],T['cross_checked'],[(r['id'],r.get('rate'),r.get('date')) for r in T['rows']])
sys.exit(1 if fails or T['status']!='checked' else 0)
