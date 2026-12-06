"""Bug 6: scheduled runs fired 7-11 hours late on 4 Dec 2026 and the old gate dropped every one of them."""
import pandas as pd
from gate import decide
U=lambda s: pd.Timestamp(s,tz='UTC')
FRI=(U('2026-12-04 14:30'),U('2026-12-04 21:00'))   # NYSE open/close in UTC (US winter time)

def test_on_time_premarket_and_intraday():
    assert decide(U('2026-12-04 13:31'),'schedule',FRI)[:2]==(True,'premarket')
    assert decide(U('2026-12-04 17:31'),'schedule',FRI)[:2]==(True,'intraday')

def test_late_triggers_from_4_dec_now_run():
    # actual trigger times from the run history (UTC): 21:06, 21:26, 23:39, 00:44 next UTC day (still Friday in New York)
    for t in ('2026-12-04 21:06','2026-12-04 21:26','2026-12-04 23:39','2026-12-05 00:44'):
        run,slot,_=decide(U(t),'schedule',FRI); assert run and slot=='intraday', t

def test_late_premarket_before_intraday_is_premarket():
    assert decide(U('2026-12-04 16:40'),'schedule',FRI)[:2]==(True,'premarket')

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
