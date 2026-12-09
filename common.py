import datetime as dt, html, json, os, urllib.parse, zoneinfo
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
    if not n: return None
    n=re.sub(r'\s*\(The\)$','',n).strip()
    m=re.match(r'^([A-Z][\w.&-]*) \(([A-Z][a-z.]+)\)$',n)   # 'Lilly (Eli)' -> 'Eli Lilly'
    return f"{m.group(2)} {m.group(1)}" if m else n
def gurl(t,market=None):
    """Clean Google search URL for a ticker's price and history (no tracking params). India (market='IN' or '.NS'): NSE:<SYMBOL> share price."""
    t=str(t); q=f"NSE:{t.removesuffix('.NS')} share price" if market=='IN' or t.endswith('.NS') else f"{t} stock price"
    return "https://www.google.com/search?q="+urllib.parse.quote_plus(q)
def tlink(t,text=None,market=None):
    """HTML link for a ticker (text defaults to the ticker), opening Google in a new tab."""
    return f'<a class=tk href="{html.escape(gurl(t,market))}" target=_blank rel=noopener>{html.escape(str(t if text is None else text))}</a>'
def to_end(cols,hdr,keys=('rule','repeats')):
    """Move the columns in keys (with their headers) to the end, in that order; every other column keeps its order."""
    idx=[i for i,c in enumerate(cols) if c not in keys]+[cols.index(k) for k in keys if k in cols]
    return [cols[i] for i in idx],[hdr[i] for i in idx]
def label(t):
    n=name(t); return f"{t} ({n})" if n and n!=t else str(t)

def replace_section(f,tag,md):
    """Replace the markdown section whose heading starts with tag (up to the next '## ' heading) in file f, or append it.
    Every other section is kept (the backtest scripts each own one section of results/backtest.md)."""
    old=open(f).read() if os.path.exists(f) else ''
    i=old.find(tag)
    if i<0: new=old.rstrip()+"\n\n"+md.strip()+"\n"
    else:
        j=old.find("\n## ",i+len(tag)); tail=old[j:] if j>=0 else ''
        new=old[:i].rstrip()+"\n\n"+md.strip()+"\n"+tail
    open(f,"w").write(new.lstrip())
