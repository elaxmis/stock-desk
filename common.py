import datetime as dt, json, os, zoneinfo
HEL=zoneinfo.ZoneInfo("Europe/Helsinki")
ROOT=os.path.dirname(os.path.abspath(__file__))
def now(): return dt.datetime.now(HEL).strftime("%Y-%m-%d %H:%M:%S %Z")
def log(msg):
    line=f"[{now()}] {msg}"; print(line,flush=True)
    open(os.path.join(ROOT,"run.log"),"a").write(line+"\n")

_NAMES=None
def name(t):
    global _NAMES
    if _NAMES is None:
        f=os.path.join(ROOT,"data","names.json"); _NAMES=json.load(open(f)) if os.path.exists(f) else {}
    import re
    n=_NAMES.get(t) or _NAMES.get(str(t).replace('-','.'))
    return re.sub(r'\s*\(The\)$','',n).strip() if n else None
def label(t):
    n=name(t); return f"{t} ({n})" if n and n!=t else str(t)
