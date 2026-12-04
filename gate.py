"""Decide whether this scheduled trigger should run.
Slots: premarket = NYSE open - 60 min (15:30 Helsinki most of the year), intraday = open + 180 min (~19:30 Helsinki).
Cron fires at both DST variants plus a +30 min backup; the run happens only on NYSE trading days, inside the
slot window, and only if no run for (date, slot) has completed yet (marker restored from actions/cache by the workflow)."""
import os, sys, pandas as pd, pandas_market_calendars as mcal
now=pd.Timestamp.now(tz='UTC')
ev=os.environ.get('GITHUB_EVENT_NAME','manual')
out=open(os.environ.get('GITHUB_OUTPUT','/dev/stdout'),'a')
def emit(run,slot,reason):
    d=now.tz_convert('America/New_York').date()
    out.write(f"run={'true' if run else 'false'}\nslot={slot}\ndate={d}\n"); print(f"gate: run={run} slot={slot} reason={reason} now={now.tz_convert('Europe/Helsinki'):%Y-%m-%d %H:%M %Z}")
    sys.exit(0)
if ev!='schedule': emit(True,'manual-'+now.strftime('%H%M'),'manual dispatch')
sched=mcal.get_calendar('NYSE').schedule(start_date=now.date(),end_date=now.date())
if sched.empty: emit(False,'none','not an NYSE trading day')
op=sched.market_open.iloc[0]; cl=sched.market_close.iloc[0]
slots={'premarket':op-pd.Timedelta(minutes=60),'intraday':min(op+pd.Timedelta(minutes=180),cl-pd.Timedelta(minutes=30))}
for name,t in slots.items():
    if t-pd.Timedelta(minutes=15)<=now<=t+pd.Timedelta(minutes=100): emit(True,name,f"in {name} window (target {t.tz_convert('Europe/Helsinki'):%H:%M} Helsinki)")
emit(False,'none','outside slot windows (other DST variant or late trigger)')
