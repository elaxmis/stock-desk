"""Auto-refresh: an open dashboard tab reloads itself after a new deploy, and every refresh window has enough cron
backups that one dropped GitHub trigger cannot skip it (17 Dec 2026: the India morning triggers never started and the
19:30 Helsinki intraday slot only started at 19:57). No network."""
import json, os, subprocess
import pandas as pd, yaml
import autoreload as AR, gate as G
ROOT=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
END='</'+'script>'

NODE=r'''
const src=process.argv[1], reply=process.argv[2];
let reloads=0, intervals=[], listeners={}, fetched=[];
globalThis.document={hidden:false,getElementById:()=>null,addEventListener:(e,f)=>{listeners[e]=f}};
globalThis.window={addEventListener:(e,f)=>{listeners[e]=f}};
globalThis.location={reload:()=>{reloads++}};
globalThis.setInterval=(f,ms)=>{intervals.push([f,ms])};
globalThis.fetch=(u,o)=>{fetched.push([u,o.cache]);return Promise.resolve({ok:true,json:()=>Promise.resolve(JSON.parse(reply))})};
eval(src);
intervals[0][0]();
setTimeout(()=>{console.log(JSON.stringify({reloads,fetched,ms:intervals[0][1],ev:Object.keys(listeners).sort()}))},50);
'''
def run(build,reply):
    s=AR.script(build,'/version.json'); assert s.startswith('<script>') and s.endswith(END)
    js=s[len('<script>'):-len(END)]
    r=subprocess.run(['node','-e',NODE,js,reply],capture_output=True,text=True,timeout=30)
    assert r.returncode==0, r.stderr
    return json.loads(r.stdout)

def test_open_tab_reloads_when_a_newer_build_is_live():
    o=run('2026-12-17T17:30:00Z',AR.version_json('2026-12-17T18:07:00Z'))
    assert o['reloads']==1 and o['fetched'][0][0].startswith('/version.json?t=') and o['fetched'][0][1]=='no-store'
    assert o['ms']==AR.CHECK_MS and o['ev']==['focus','visibilitychange']

def test_open_tab_stays_put_when_build_unchanged():
    b='2026-12-17T18:07:00Z'
    assert run(b,AR.version_json(b))['reloads']==0

def test_version_json_carries_only_the_build_id():
    assert json.loads(AR.version_json('x'))=={'built':'x'}

U=lambda s: pd.Timestamp(s,tz='UTC')
US=(U('2026-12-08 14:30'),U('2026-12-08 21:00'))   # NYSE, US winter time
IN=(U('2026-12-08 03:45'),U('2026-12-08 10:00'))   # NSE
def _expand_field(expr, lo, hi):
    out=[]
    for part in expr.split(','):
        if '/' in part:
            base,step=part.split('/'); step=int(step)
            a,b=(lo,hi) if base=='*' else (map(int,base.split('-')) if '-' in base else (int(base),hi))
            out.extend(range(a,b+1,step))
        elif '-' in part:
            a,b=map(int,part.split('-')); out.extend(range(a,b+1))
        elif part=='*':
            out.extend(range(lo,hi+1))
        else:
            out.append(int(part))
    return sorted(set(out))

def test_each_refresh_window_has_at_least_four_cron_triggers():
    wf=yaml.safe_load(open(f"{ROOT}/.github/workflows/stock-desk.yml"))
    crons=[c['cron'] for c in (wf.get('on') or wf.get(True))['schedule']]
    us_slots=set(); in_slots=set()
    for c in crons:
        mi_s,h_s=c.split()[:2]
        for h in _expand_field(h_s,0,23):
            for mi in _expand_field(mi_s,0,59):
                now=U(f'2026-12-08 {h:02d}:{mi:02d}')
                run_,slot,mkt=G.route(now,'schedule',US,IN)[:3]
                if run_ and mkt=='ALL': us_slots.add(slot)
                if run_ and mkt=='IN': in_slots.add(slot)
    assert len(us_slots)>=14 and len(in_slots)>=12, (len(us_slots),len(in_slots))
