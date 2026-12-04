import datetime as dt, json, os, zoneinfo
HEL=zoneinfo.ZoneInfo("Europe/Helsinki")
ROOT=os.path.dirname(os.path.abspath(__file__))
def now(): return dt.datetime.now(HEL).strftime("%Y-%m-%d %H:%M:%S %Z")
def log(msg):
    line=f"[{now()}] {msg}"; print(line,flush=True)
    open(os.path.join(ROOT,"run.log"),"a").write(line+"\n")
