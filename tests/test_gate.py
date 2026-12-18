"""30-minute market-hours gate: US active window runs every 30 min (us-HHMM), late triggers run us-close."""
import pandas as pd
from gate import decide
U=lambda s: pd.Timestamp(s,tz='UTC')
FRI=(U('2026-12-04 14:30'),U('2026-12-04 21:00'))   # NYSE open/close in UTC (US winter time)

def test_on_time_premarket_and_intraday():
    assert decide(U('2026-12-04 13:31'),'schedule',FRI)[:2]==(True,'us-1330')
    assert decide(U('2026-12-04 14:05'),'schedule',FRI)[:2]==(True,'us-1400')
    assert decide(U('2026-12-04 17:31'),'schedule',FRI)[:2]==(True,'us-1730')
    assert decide(U('2026-12-04 21:06'),'schedule',FRI)[:2]==(True,'us-2100')

def test_late_triggers_from_4_dec_now_run():
    # actual trigger times from the run history (UTC): 21:06, 21:26, 23:39, 00:44 next UTC day (still Friday in New York)
    for t in ('2026-12-04 21:06','2026-12-04 21:26','2026-12-04 23:39','2026-12-05 00:44'):
        run,slot,_=decide(U(t),'schedule',FRI); assert run and slot in ('us-2100','us-close'), (t,slot)

def test_each_half_hour_gets_distinct_slot():
    assert decide(U('2026-12-04 16:02'),'schedule',FRI)[:2]==(True,'us-1600')
    assert decide(U('2026-12-04 16:32'),'schedule',FRI)[:2]==(True,'us-1630')

def test_too_early_too_late_and_holidays():
    assert decide(U('2026-12-04 12:00'),'schedule',FRI)[0] is False
    assert decide(U('2026-12-05 03:30'),'schedule',FRI)[0] is False
    assert decide(U('2026-12-05 14:00'),'schedule',None)[0] is False

def test_manual_always_runs():
    assert decide(U('2026-12-06 10:00'),'workflow_dispatch',None)[0] is True

def test_new_york_date_used_for_calendar():
    # 00:44 UTC Saturday is 19:44 Friday in New York: the session must be looked up by New York date
    from gate import session_for
    s=session_for(U('2026-12-05 00:44'))
    assert s is not None and s[0].tz_convert('America/New_York').date().isoformat()=='2026-12-04'
