"""Decide whether this scheduled trigger should run, and as which slot.
Slots: premarket = NYSE open - 60 min (15:30 Helsinki most of the year), intraday = open + 180 min (~19:30 Helsinki).
GitHub's scheduler often starts cron runs late (on 4 Dec 2026 every trigger came 7-11 hours late) and can drop runs
at the top of the hour, so a late trigger still runs the latest slot that is due today (New York date):
  premarket window: from 15 min before its target until 15 min before the intraday target
  intraday window:  from 15 min before its target until 6 hours after the close (a late run then sees the real close)
The (date, slot) marker restored from actions/cache by the workflow stops duplicates."""
import os, sys
import pandas as pd

def slot_targets(open_, close):
    return {'premarket':open_-pd.Timedelta(minutes=60),'intraday':min(open_+pd.Timedelta(minutes=180),close-pd.Timedelta(minutes=30))}

def decide(now, event, session):
    """now: tz-aware UTC Timestamp. session: (market_open, market_close) UTC Timestamps for today's New York date, or None.
    Returns (run, slot, reason)."""
    if event!='schedule': return True,'manual-'+now.strftime('%H%M'),'manual dispatch'
    if session is None: return False,'none','not an NYSE trading day (New York date)'
    op,cl=session; t=slot_targets(op,cl)
    if t['premarket']-pd.Timedelta(minutes=15)<=now<t['intraday']-pd.Timedelta(minutes=15):
        late=now-t['premarket']; return True,'premarket',f"premarket slot (target {t['premarket'].tz_convert('Europe/Helsinki'):%H:%M} Helsinki, {int(late.total_seconds()//60)} min after target)"
    if t['intraday']-pd.Timedelta(minutes=15)<=now<=cl+pd.Timedelta(hours=6):
        late=now-t['intraday']; return True,'intraday',f"intraday slot (target {t['intraday'].tz_convert('Europe/Helsinki'):%H:%M} Helsinki, {int(late.total_seconds()//60)} min after target)"
    return False,'none','before the premarket window or more than 6 h after the close'

def session_for(now):
    import pandas_market_calendars as mcal
    d=now.tz_convert('America/New_York').date()
    s=mcal.get_calendar('NYSE').schedule(start_date=d,end_date=d)
    return None if s.empty else (s.market_open.iloc[0],s.market_close.iloc[0])

if __name__=='__main__':
    now=pd.Timestamp.now(tz='UTC'); ev=os.environ.get('GITHUB_EVENT_NAME','manual')
    run,slot,reason=decide(now,ev,session_for(now) if ev=='schedule' else None)
    d=now.tz_convert('America/New_York').date()
    with open(os.environ.get('GITHUB_OUTPUT','/dev/stdout'),'a') as out:
        out.write(f"run={'true' if run else 'false'}\nslot={slot}\ndate={d}\n")
    print(f"gate: run={run} slot={slot} reason={reason} now={now.tz_convert('Europe/Helsinki'):%Y-%m-%d %H:%M %Z} event={ev}")
