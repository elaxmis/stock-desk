"""India market (NSE) settings and the universe loader. Pure helpers, no network unless a function says so.
The universe is the official Nifty index constituent lists (niftyindices.com CSVs, NSE archive as fallback), cached in
data/in/ and refreshed weekly; a copy of each list is committed in india/ so a run never starts without a universe.
Nothing here places orders."""
import io, json, os
import pandas as pd

MARKET='IN'
BENCH='^NSEI'          # Nifty 50 index: the market light (RULES.md 10)
VIX='^INDIAVIX'
TZ='Asia/Kolkata'
CAL='XNSE'
CURRENCY='INR'
# index key -> (file name on niftyindices.com / NSE archives, label)
INDEX_FILES={'nifty50':('ind_nifty50list.csv','Nifty 50'),'niftynext50':('ind_niftynext50list.csv','Nifty Next 50'),
             'niftymidcap150':('ind_niftymidcap150list.csv','Nifty Midcap 150'),'niftysmallcap250':('ind_niftysmallcap250list.csv','Nifty Smallcap 250')}
DEFAULT_INDICES=('nifty50','niftynext50','niftymidcap150','niftysmallcap250')   # = the Nifty 500 set (owner's choice, 8 Dec 2026)
LARGEMID_INDICES=('nifty50','niftynext50','niftymidcap150')                      # the first 250-stock version, kept for the backtest comparison
SOURCES=('https://www.niftyindices.com/IndexConstituent/','https://nsearchives.nseindia.com/content/indices/')
REFRESH_DAYS=7
DEFAULTS=dict(enabled=True,watch_only=True,indices=list(DEFAULT_INDICES),min_price_inr=50.0,min_traded_value_inr=25e7,share_decimals=0,holdings=[])

def cfg(P):
    """India settings from portfolio.yml (key `india`), defaults filled in."""
    c=dict(DEFAULTS); c.update((P or {}).get('india') or {})
    bad=[k for k in c['indices'] if k not in INDEX_FILES]
    if bad: raise ValueError(f"unknown India index {bad}; use {list(INDEX_FILES)}")
    return c

def yahoo(sym):
    """NSE symbol -> Yahoo ticker (RELIANCE -> RELIANCE.NS; M&M -> M&M.NS)."""
    s=str(sym).strip().upper()
    return s if s.endswith('.NS') or s.startswith('^') else s+'.NS'

def nse(t):
    """Yahoo ticker -> NSE symbol for display (RELIANCE.NS -> RELIANCE)."""
    return str(t)[:-3] if str(t).endswith('.NS') else str(t)

def parse_list(text,key):
    """One constituent CSV (columns: Company Name, Industry, Symbol, Series, ISIN Code) -> Symbol, Name, Sector, Index."""
    df=pd.read_csv(io.StringIO(text)); df.columns=[str(c).strip() for c in df.columns]
    need={'Company Name','Industry','Symbol'}
    if not need<=set(df.columns): raise ValueError(f"{key}: unexpected columns {list(df.columns)}")
    df=df[df.Symbol.astype(str).str.strip().ne('')]
    return pd.DataFrame({'Symbol':df.Symbol.map(yahoo),'Name':df['Company Name'].astype(str).str.strip(),'Sector':df.Industry.astype(str).str.strip(),'Index':INDEX_FILES[key][1]})

EXPECTED={'nifty50':50,'niftynext50':50,'niftymidcap150':150,'niftysmallcap250':250}
def build(lists):
    """{index key: csv text} -> one row per ticker (Index joined with '/' when a stock is in two lists).
    Raises when a list is far from its official size (a broken download must not shrink the universe)."""
    parts=[]
    for k,txt in lists.items():
        d=parse_list(txt,k)
        if not 0.9*EXPECTED[k]<=len(d)<=1.1*EXPECTED[k]: raise ValueError(f"{k}: {len(d)} rows, expected about {EXPECTED[k]}")
        parts.append(d)
    u=pd.concat(parts,ignore_index=True)
    return u.groupby('Symbol',sort=True).agg({'Name':'first','Sector':'first','Index':lambda s:'/'.join(dict.fromkeys(s))}).reset_index()

def seed_dir(root): return os.path.join(root,'india')
def read_seed(root,keys):
    return {k:open(os.path.join(seed_dir(root),INDEX_FILES[k][0])).read() for k in keys}

def fetch_lists(keys,get=None):
    """Download the constituent CSVs (free, official). Returns {key: text}; raises if any list fails on every source."""
    import requests
    get=get or requests.get; out={}
    for k in keys:
        fn=INDEX_FILES[k][0]; err=None
        for base in SOURCES:
            try:
                r=get(base+fn,headers={'User-Agent':'Mozilla/5.0 (stock-desk research script)'},timeout=30)
                if r.status_code==200 and 'Symbol' in r.text[:300]: out[k]=r.text; break
                err=f"HTTP {r.status_code}"
            except Exception as ex: err=type(ex).__name__
        if k not in out: raise RuntimeError(f"{fn}: {err}")
    return out

def load_universe(root,keys,data_dir,today=None,get=None,force=False,log=print):
    """Universe for the run: cache (data/in/universe.csv, weekly) -> fresh download -> committed seed lists."""
    today=pd.Timestamp(today or pd.Timestamp.now().date())
    uf=os.path.join(data_dir,'universe.csv'); mf=os.path.join(data_dir,'universe_meta.json')
    try: meta=json.load(open(mf))
    except Exception: meta={}
    fresh=meta.get('indices')==list(keys) and meta.get('fetched') and (today-pd.Timestamp(meta['fetched'])).days<REFRESH_DAYS
    if os.path.exists(uf) and fresh and not force:
        log(f"india universe from cache ({meta['fetched']}, {meta.get('source')})"); return pd.read_csv(uf)
    try: u=build(fetch_lists(keys,get)); src='niftyindices.com / NSE archives'
    except Exception as ex:
        if os.path.exists(uf) and meta.get('indices')==list(keys): log(f"india universe refresh failed ({ex}); using cached list"); return pd.read_csv(uf)
        log(f"india universe download failed ({ex}); using the lists committed in india/"); u=build(read_seed(root,keys)); src='committed copy in india/'
    os.makedirs(data_dir,exist_ok=True); u.to_csv(uf,index=False)
    json.dump({'fetched':str(today.date()),'indices':list(keys),'source':src,'count':len(u)},open(mf,'w'))
    return u

def describe(keys,n=None):
    lab=' + '.join(INDEX_FILES[k][1] for k in keys)
    return lab+(f" ({n} stocks)" if n is not None else '')
