"""Decide whether this scheduled trigger should run, and as which slot.
Slots: premarket = NYSE open - 60 min (15:30 Helsinki most of the year), intraday = open + 180 min (~19:30 Helsinki).
GitHub's scheduler often starts cron runs late (on 4 Dec 2026 every trigger came 7-11 hours late) and can drop runs
at the top of the hour, so a late trigger still runs the latest slot that is due today (New York date):
  premarket window: from 15 min before its target until 15 min before the intraday target
  intraday window:  from 15 min before its target until 6 hours after the close (a late run then sees the real close)
The (date, slot) marker restored from actions/cache by the workflow stops duplicates.
India (RULES.md 10): NSE slots in-open (open + 60 min, ~10:15 IST), in-mid (open + 240 min, ~13:15 IST) and in-close
(close + 20 min, ~15:50 IST), on NSE trading days (India date). A US slot refreshes both markets (market=ALL), an India
slot only India (market=IN), a manual run both. The in-close window ends 2 h after the NSE close, before any US window."""
import os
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

IN_SLOTS=(('in-open',60),('in-mid',240))
def in_slot_targets(open_,close):
    t={k:open_+pd.Timedelta(minutes=m) for k,m in IN_SLOTS}; t['in-close']=close+pd.Timedelta(minutes=20); return t
def decide_in(now,session):
    """India slot for a scheduled trigger. session: (open, close) UTC for today's NSE date (Asia/Kolkata), or None.
    Returns (run, slot, reason)."""
    if session is None: return False,'none','not an NSE trading day'
    op,cl=session; t=in_slot_targets(op,cl); q=pd.Timedelta(minutes=15)
    if t['in-open']-q<=now<t['in-mid']-q: return True,'in-open','India slot after the open'
    if t['in-mid']-q<=now<t['in-close']-q: return True,'in-mid','India midday slot'
    if t['in-close']-q<=now<=cl+pd.Timedelta(hours=2): return True,'in-close','India slot after the close'
    return False,'none','outside the India windows'
def route(now,event,us_session,in_session):
    """(run, slot, market, date) for this trigger: manual = both markets; a due US slot = both (India gets its finished
    close too); otherwise a due India slot = India only. date = the New York date for US slots, the India date for India slots."""
    run,slot,reason=decide(now,event,us_session)
    if run: return True,slot,'ALL',str(now.tz_convert('America/New_York').date()),reason
    if event=='schedule':
        r2,s2,why2=decide_in(now,in_session)
        if r2: return True,s2,'IN',str(now.tz_convert('Asia/Kolkata').date()),why2
        reason=reason+'; '+why2
    return False,'none','none',str(now.tz_convert('America/New_York').date()),reason
def in_session_for(now):
    import pandas_market_calendars as mcal
    d=now.tz_convert('Asia/Kolkata').date()
    s=mcal.get_calendar('XNSE').schedule(start_date=d,end_date=d)
    return None if s.empty else (s.market_open.iloc[0],s.market_close.iloc[0])
def session_for(now):
    import pandas_market_calendars as mcal
    d=now.tz_convert('America/New_York').date()
    s=mcal.get_calendar('NYSE').schedule(start_date=d,end_date=d)
    return None if s.empty else (s.market_open.iloc[0],s.market_close.iloc[0])

if __name__=='__main__':
    now=pd.Timestamp.now(tz='UTC'); ev=os.environ.get('GITHUB_EVENT_NAME','manual')
    sch=ev=='schedule'
    run,slot,mkt,d,reason=route(now,ev,session_for(now) if sch else None,in_session_for(now) if sch else None)
    with open(os.environ.get('GITHUB_OUTPUT','/dev/stdout'),'a') as out:
        out.write(f"run={'true' if run else 'false'}\nslot={slot}\ndate={d}\nmarket={mkt}\n")
    print(f"gate: run={run} slot={slot} market={mkt} reason={reason} now={now.tz_convert('Europe/Helsinki'):%Y-%m-%d %H:%M %Z} event={ev}")
