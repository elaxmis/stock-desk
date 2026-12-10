import datetime as dt, json
import macro_dates as MD, macro_view as MV

C=MD.CFG()
NOW=dt.datetime(2026,12,10,12,0,tzinfo=MD.HEL)

def test_parsers():
    fed="<h4>2027 FOMC Meetings</h4><div>January</div><div>26-27</div><div>April/May</div><div>30-1*</div> Note: A two-day meeting is scheduled for January 25-26, 2028."
    assert MD.parse_fed(fed)=={'fomc':[('2027-01-27','14:00'),('2027-05-01','14:00')]}
    bls="<tr><td>December 2026</td><td>Jan. 13, 2027</td><td>08:30 AM</td></tr><tr><td>x</td><td>Feb. 11, 2027</td><td>08:30 AM</td></tr>"
    assert MD.parse_bls(bls,'cpi_us')=={'cpi_us':[('2027-01-13','08:30'),('2027-02-11','08:30')]}
    ics="BEGIN:VEVENT\r\nSUMMARY:Personal Income and Outlays\\, November 2026\r\nDTSTART:20261223T133000Z\r\nEND:VEVENT\r\nBEGIN:VEVENT\r\nSUMMARY:GDP\r\nDTSTART:20261223T133000Z\r\nEND:VEVENT"
    assert MD.parse_bea_ics(ics)=={'pce_us':[('2026-12-23','08:30')]}
    assert MD.parse_bea_json(json.dumps({'Personal Income and Outlays':{'release_dates':['2027-06-25T12:30:00+00:00']}}))=={'pce_us':[('2027-06-25','08:30')]}
    ecb="<dt>16/12/2026</dt><dd>Governing Council of the ECB: monetary policy meeting in Frankfurt (Day 1)</dd><dt>17/12/2026</dt><dd>Governing Council of the ECB: monetary policy meeting in Frankfurt (Day 2)</dd><dt>24/02/2027</dt><dd>Governing Council of the ECB: non-monetary policy meeting</dd>"
    assert MD.parse_ecb(ecb)=={'ecb':[('2026-12-17','14:15')]}
    assert MD.parse_ecb_hicp("06/01/2027 15:00 : Euro area seasonally adjusted HICP flash estimate 19/01/2027 12:00 Euro area seasonally adjusted HICP")=={'hicp_ea':[('2027-01-06','11:00')]}
    assert MD.parse_rbi("<td>December 2, 3 and 4, 2026</td><td>February 3, 4 and 5, 2027</td>")=={'rbi':[('2026-12-04','10:00'),('2027-02-05','10:00')]}

def rows(live): return {(r['k'],r['d']):r for r in MD.merge(C,live,NOW.date())}

def test_merge_cross_check_fallback_and_rules():
    R=rows({'ecb':{'dates':[('2026-12-17','14:15'),('2027-02-11','14:15')],'src':'ecb'}})
    assert R[('ecb','2026-12-17')]['chk']=='ok' and R[('ecb','2026-12-17')]['how']=='live'
    assert R[('ecb','2027-02-11')]['chk']=='warn' and '2027-02-04' in R[('ecb','2027-02-11')]['note']   # live differs from committed
    assert ('ecb','2027-02-04') not in R                                                              # replaced by the flagged live date
    assert R[('cpi_us','2027-01-13')]['how']=='committed' and 'not readable' in R[('cpi_us','2027-01-13')]['note']   # page unreadable: committed
    assert R[('cpi_in','2026-12-14')]['note']=='committed official calendar' and R[('cpi_in','2027-06-14')]['how']=='rule'
    assert R[('fomc_min','2026-12-30')]['how']=='rule'                                                 # 3 weeks after 9 Dec
    assert ('jobs_us','2026-12-04') not in R                                                           # past dates dropped

def test_sanity_weekend_duplicate_and_gap():
    R=rows({'jobs_us':{'dates':[('2027-01-08','08:30'),('2027-01-09','08:30'),('2027-01-08','08:30')],'src':'bls_jobs'}})
    assert R[('jobs_us','2027-01-09')]['chk']=='warn'                       # Saturday and 1 day from its neighbour
    assert R[('jobs_us','2027-01-08')]['chk']=='warn' and 'days from' in R[('jobs_us','2027-01-08')]['note']
    assert sum(1 for k in R if k==('jobs_us','2027-01-08'))==1

def test_window_helsinki_time_and_box():
    W=MD.window(MD.merge(C,{},NOW.date()),C,NOW)
    got={(r['k'],r['local']) for r in W}
    assert ('ecb','Thu 17 Dec 15:15') in got and ('pce_us','Wed 23 Dec 15:30') in got and ('cpi_us','Thu 10 Dec 15:30') in got
    assert ('fomc_min','Wed 30 Dec 21:00') in got and ('jobs_us','Fri 08 Jan 15:30') in got and ('hicp_ea','Wed 06 Jan 12:00') in got
    assert all(r['at']<=(NOW+dt.timedelta(30)).isoformat() for r in W) and not any(r['k']=='ecb' and r['d']=='2027-02-04' for r in W)
    late=MD.window(MD.merge(C,{},NOW.date()),C,NOW.replace(hour=16))
    assert not any(r['k']=='cpi_us' and r['d']=='2026-12-10' for r in late)   # time passed today: dropped
    h=MV.box({'fetched':'2026-12-10T12:00','verified':'2026-12-10','rows':MD.merge(C,{},NOW.date()),'sources':{'bls_cpi':{'ok':False}}},NOW)
    assert 'Market-moving dates' in h and 'US CPI' in h and 'committed schedule (official page not readable' in h

def test_fetch_keeps_last_good_copy():
    old={'sources':{'fed':{'ok':True,'at':'x','dates':{'fomc':[['2027-01-27','14:00']]}}}}
    def get(u):
        if 'federalreserve' in u: raise OSError('blocked')
        return ''
    S=MD.fetch(get,'2026-12-10T12:00',old)
    assert S['fed']['ok'] is False and S['fed']['dates']=={'fomc':[['2027-01-27','14:00']]} and S['bls_cpi']['ok'] is False
    assert MD.live_from(S)['fomc']['dates']==[('2027-01-27','14:00')]
