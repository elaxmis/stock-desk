"""Decide whether this scheduled trigger should run, and as which slot.
30-minute cadence during active market hours (Mon-Fri, trading days only):
  US (NYSE): every 30 min from pre-market (open - 60 min, 15 min buffer) through close + 30 min -> slot 'us-HHMM' (UTC),
    plus a single 'us-close' catch-up slot from close + 30 min until close + 6 h (captures real close if a run was late).
  India (NSE): every 30 min from open - 15 min through close + 30 min -> slot 'in-HHMM' (UTC),
    plus a single 'in-close' catch-up slot from close + 30 min until close + 2 h (before any US window).
The (date, slot) marker restored from actions/cache by the workflow stops duplicates within the same 30-min bucket,
and concurrency (cancel-in-progress: false) prevents overlapping runs. A US slot refreshes both markets (market=ALL),
an India slot only India (market=IN), and a manual dispatch (workflow_dispatch) always runs both."""
import os
import pandas as pd

SLOT_MINUTES = 30

def _bucket(prefix, now):
    """30-minute UTC bucket slot id, e.g. 'us-1430' or 'in-0400'."""
    m = (now.minute // SLOT_MINUTES) * SLOT_MINUTES
    return f"{prefix}-{now.hour:02d}{m:02d}"

def slot_targets(open_, close):
    return {'premarket':open_-pd.Timedelta(minutes=60),'intraday':min(open_+pd.Timedelta(minutes=180),close-pd.Timedelta(minutes=30))}

def decide(now, event, session):
    """now: tz-aware UTC Timestamp. session: (market_open, market_close) UTC Timestamps for today's New York date, or None.
    Returns (run, slot, reason)."""
    if event!='schedule': return True,'manual-'+now.strftime('%H%M'),'manual dispatch'
    if session is None: return False,'none','not an NYSE trading day (New York date)'
    op,cl=session
    start=op-pd.Timedelta(minutes=75)          # pre-market (open - 60 min) with 15-min early buffer
    active_end=cl+pd.Timedelta(minutes=30)     # 30 min after NYSE close
    close_end=cl+pd.Timedelta(hours=6)         # late catch-up window for final close bar
    if start<=now<=active_end:
        slot=_bucket('us',now)
        return True,slot,f"US 30-min market slot ({slot}, {now.tz_convert('Europe/Helsinki'):%H:%M} Helsinki)"
    if active_end<now<=close_end:
        return True,'us-close',f"US after-close catch-up ({now.tz_convert('Europe/Helsinki'):%H:%M} Helsinki)"
    return False,'none','before the premarket window or more than 6 h after the close'

IN_SLOTS=(('in-open',60),('in-mid',240))
def in_slot_targets(open_,close):
    t={k:open_+pd.Timedelta(minutes=m) for k,m in IN_SLOTS}; t['in-close']=close+pd.Timedelta(minutes=20); return t

def decide_in(now,session):
    """India slot for a scheduled trigger. session: (open, close) UTC for today's NSE date (Asia/Kolkata), or None.
    Returns (run, slot, reason)."""
    if session is None: return False,'none','not an NSE trading day'
    op,cl=session
    start=op-pd.Timedelta(minutes=15)          # 03:30 UTC (09:00 IST, 15 min before NSE open)
    active_end=cl+pd.Timedelta(minutes=30)     # 10:30 UTC (16:00 IST, 30 min after NSE close)
    close_end=cl+pd.Timedelta(hours=2)         # 12:00 UTC (before any US window)
    if start<=now<=active_end:
        slot=_bucket('in',now)
        return True,slot,f"India 30-min market slot ({slot}, {now.tz_convert('Asia/Kolkata'):%H:%M} IST)"
    if active_end<now<=close_end:
        return True,'in-close','India slot after the close'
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
